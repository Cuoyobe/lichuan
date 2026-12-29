"""SQLite schema revisions and consistent, database-only recovery points.

The product format (including the 2.6 virtual groups) stays separate from
user_version so an index migration does not invalidate older library formats.
"""
from datetime import datetime
import os
from pathlib import Path
import shutil
import sqlite3
import time
import uuid

CURRENT = 1
BACKUPS = 'UpdateBackups'
HEADROOM = 8 * 1024**2


def revision(db):
    number, = db.execute('PRAGMA user_version').fetchone()
    if not 0 <= number <= CURRENT:
        raise ValueError('素材库需要其他版本的立传，请使用匹配的版本打开。')
    return number


def check_db(db):
    if db.in_transaction:
        raise ValueError('数据库正在写入，请稍后再试。')
    if (db.execute('PRAGMA quick_check(1)').fetchone() != ('ok',) or
            db.execute('PRAGMA foreign_key_check').fetchone() is not None):
        raise ValueError('数据库完整性检查未通过，已停止更新。请先从完整备份恢复。')


def size(db):
    pages = db.execute('PRAGMA page_count').fetchone()[0]
    page_size = db.execute('PRAGMA page_size').fetchone()[0]
    return pages * page_size


def compatible(lib, policy, *, integrity=False):
    if lib is None:
        return None
    if lib.unresolved or lib.db.in_transaction:
        raise ValueError('素材库还有未完成的操作，请重新打开后再更新。')
    fmt, = lib.db.execute("SELECT value FROM meta WHERE key='format'").fetchone()
    rev = revision(lib.db)
    if fmt not in policy['formats'] or not policy['readFrom'] <= rev <= policy['readTo']:
        raise ValueError('新版本无法直接读取当前素材库，请先导出完整备份并核对发行说明。')
    if integrity:
        import media_groups
        check_db(lib.db)
        media_groups.snapshot(lib.db, lib.assets, check=True)
    return dict(format=fmt, revision=rev, target=policy['target'], bytes=size(lib.db))


def snapshot(db, root, reason):
    """Take an atomic SQLite backup while the library's single-writer lock is held."""
    check_db(db)
    root = Path(root).resolve()
    dest = root / BACKUPS
    if dest.resolve() != dest or dest.is_symlink():
        raise ValueError('更新备份目录发生重定向，请检查素材库权限。')
    if shutil.disk_usage(root).free < size(db) + HEADROOM:
        raise ValueError('素材库所在磁盘空间不足，无法备份数据库，更新已停止。')
    dest.mkdir(exist_ok=True)
    suffix = datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:10]
    tmp = dest / (suffix + '.tmp')
    saved = dest / ('before-' + reason + '-' + suffix + '.sqlite3')
    if saved.parent != dest:
        raise ValueError('无效的数据库备份位置。')
    deadline = time.monotonic() + 180

    def timeout(*_):
        if time.monotonic() > deadline:
            raise ValueError('备份数据库超时，请检查磁盘或文件占用后重试。')

    try:
        with tmp.open('xb'):
            pass
        copy = sqlite3.connect(str(tmp), timeout=5)
        try:
            copy.execute('PRAGMA trusted_schema=OFF')
            db.backup(copy, pages=512, progress=timeout)
            check_db(copy)
            if revision(copy) != revision(db) or size(copy) != size(db):
                raise ValueError('数据库备份校验失败。')
        finally:
            copy.close()
        os.rename(tmp, saved)
        return saved
    finally:
        tmp.unlink(missing_ok=True)


def install_indexes(db):
    # Restore the snapshot lookup index for legacy DBs. A reverse link index
    # also lets us check mappings by work without scanning the links table.
    db.execute('CREATE INDEX IF NOT EXISTS by_object ON snaps(object)')
    db.execute('CREATE INDEX IF NOT EXISTS by_linked_work ON links(work)')
    db.execute('PRAGMA user_version=1')


def upgrade(db, root):
    if revision(db) == CURRENT:
        return None
    # Never run migration SQL from release data. The new client owns each step.
    recovery = snapshot(db, root, 'schema-1')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if revision(db) != 0:
            raise ValueError('数据库版本已经变化，请重新打开素材库。')
        install_indexes(db)
        if (revision(db) != CURRENT or db.execute('PRAGMA quick_check(1)').fetchone() != ('ok',)
                or db.execute('PRAGMA foreign_key_check').fetchone() is not None):
            raise ValueError('迁移后数据库检查未通过，已撤销变更。')
    return recovery
