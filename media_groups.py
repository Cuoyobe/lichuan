"""Two levels of virtual media groups. Files are only referenced by their library SHA."""
import re
import unicodedata
import uuid

FORMAT = 'LiChuan_2.6'
MAX_GROUPS = 4096
MAX_MEMBERSHIPS = 2_000_000
ID = re.compile(r'[0-9a-f]{32}')
RESERVED = {'未分组', '全部素材', '全部分组'}
INVALID = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]')
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS media_groups (
       id TEXT PRIMARY KEY NOT NULL,
       parent TEXT REFERENCES media_groups(id) ON DELETE CASCADE,
       name TEXT NOT NULL, color INTEGER NOT NULL, pos INTEGER NOT NULL UNIQUE
    )""",
    """CREATE TABLE IF NOT EXISTS media_members (
       sha TEXT NOT NULL REFERENCES assets(sha) ON DELETE CASCADE,
       gid TEXT NOT NULL REFERENCES media_groups(id) ON DELETE CASCADE,
       PRIMARY KEY(sha,gid)
    ) WITHOUT ROWID""",
    "CREATE INDEX IF NOT EXISTS members_by_group ON media_members(gid)",
)


def require(ok, message='素材分组索引无效，请检查素材库或备份。'):
    if not ok:
        raise ValueError(message)


def name_of(raw):
    require(isinstance(raw, str) and len(raw) <= 256 and not INVALID.search(raw),
            '分组名称不能含有换行或控制字符。')
    value = unicodedata.normalize('NFC', raw.strip())
    require(value and any(unicodedata.category(c) not in ('Cf', 'Zs') for c in value),
            '请填写分组名称。')
    require(len(value) <= 48, '分组名称最多 48 个字符。')
    require(value not in RESERVED, '这个名称已用于系统分类，请换一个。')
    return value


def validate_groups(rows):
    """Validate the entire hierarchy, including parent edits and backup imports."""
    require(isinstance(rows, list) and len(rows) <= MAX_GROUPS, '分组数量过多或格式不正确。')
    by_id, names = {}, set()
    for row in rows:
        require(isinstance(row, dict) and set(row) == {'id', 'name', 'parent', 'color'})
        key, parent, name, color = (row[k] for k in ('id', 'parent', 'name', 'color'))
        require(isinstance(key, str) and ID.fullmatch(key) and key not in by_id)
        require(isinstance(parent, str) and type(color) is int and 0 <= color < 6)
        require(name_of(name) == name)
        same = (parent, unicodedata.normalize('NFKC', name).casefold())
        require(same not in names, '同一层已有同名分组，请换一个名称。')
        names.add(same)
        by_id[key] = row
    for key, row in by_id.items():
        parent = row['parent']
        if parent:
            require(parent in by_id and parent != key and not by_id[parent]['parent'],
                    '只支持两层分组，请选择有效的上级分组。')
    return by_id


def valid_ids(ids, groups):
    require(isinstance(ids, list) and len(ids) <= len(groups) and
            all(isinstance(i, str) and i in groups for i in ids) and len(ids) == len(set(ids)),
            '分组不存在或重复，请重新选择。')
    return ids


def validate_backup(rows, links, assets):
    groups = validate_groups(rows)
    require(isinstance(links, dict) and len(links) <= len(assets))
    total = 0
    for sha, ids in links.items():
        require(sha in assets and valid_ids(ids, groups))
        total += len(ids)
        require(total <= MAX_MEMBERSHIPS, '分组关联数量过多。')
    return groups


def install(db):
    # Do not use executescript here: it would first commit the enclosing transaction.
    if not db.in_transaction:
        db.execute('BEGIN')
    for sql in SCHEMA:
        db.execute(sql)


def restore(db, rows, links):
    """Load validated rows inside the restore transaction, parents before children."""
    if not rows:
        return
    install(db)
    db.executemany('INSERT INTO media_groups(id,parent,name,color,pos) VALUES(?,?,?,?,?)',
                   ((g['id'], g['parent'] or None, g['name'], g['color'], index)
                    for index, g in sorted(enumerate(rows), key=lambda pair: bool(pair[1]['parent']))))
    db.executemany('INSERT INTO media_members(sha,gid) VALUES(?,?)',
                   ((sha, gid) for sha, ids in links.items() for gid in ids))
    db.execute("UPDATE meta SET value=? WHERE key='format'", (FORMAT,))


def definitions(db):
    return [dict(id=i, parent=p if p is not None else '', name=n, color=c)
            for i, p, n, c in db.execute('SELECT id,parent,name,color FROM media_groups ORDER BY pos')]


def snapshot(db, assets, *, check=False):
    enabled = db.execute("SELECT value FROM meta WHERE key='format'").fetchone() == (FORMAT,)
    if not enabled:
        if check and db.execute("SELECT 1 FROM sqlite_master WHERE name='media_groups'").fetchone():
            require(not db.execute('SELECT 1 FROM media_groups LIMIT 1').fetchone())
        return [], {}
    rows = definitions(db)
    require(bool(rows))
    links = {}
    for sha, gid in db.execute('SELECT sha,gid FROM media_members ORDER BY sha,gid'):
        links.setdefault(sha, []).append(gid)
    if check:
        validate_backup(rows, links, assets)
        require(not db.execute('PRAGMA foreign_key_check(media_members)').fetchone())
        require(not db.execute('PRAGMA foreign_key_check(media_groups)').fetchone())
    return rows, links


def group_map(db):
    if db.execute("SELECT value FROM meta WHERE key='format'").fetchone() != (FORMAT,):
        return {}
    return validate_groups(definitions(db))


def set_links(db, keys, add, remove):
    """Only requested pairs change. Repeating an add or a removal is harmless."""
    require(not set(add).intersection(remove), '不能同时加入和移出同一个组。')
    require(len(keys) * (len(add) + len(remove)) <= MAX_MEMBERSHIPS, '一次调整的分组太多，请分批操作。')
    if remove:
        db.executemany('DELETE FROM media_members WHERE sha=? AND gid=?',
                       ((sha, gid) for sha in keys for gid in remove))
    if add:
        db.executemany('INSERT OR IGNORE INTO media_members(sha,gid) VALUES(?,?)',
                       ((sha, gid) for sha in keys for gid in add))
        require(db.execute('SELECT COUNT(*) FROM media_members').fetchone()[0] <= MAX_MEMBERSHIPS,
                '分组关联数量过多。')


def update(db, assets, data, base_format):
    """Return small deltas to avoid reloading previews or scanning media files."""
    require(isinstance(data, dict))
    op = data.get('mode')
    groups = group_map(db)
    if op == 'assign':
        keys = data.get('keys')
        require(isinstance(keys, list) and 0 < len(keys) <= len(assets) and
                all(isinstance(k, str) and k in assets and not assets[k].get('trashedAt') for k in keys),
                '请选择当前库中未被删除的素材。')
        keys = list(dict.fromkeys(keys))
        add = valid_ids(data.get('add', []), groups)
        remove = valid_ids(data.get('remove', []), groups)
        require(add or remove, '请选择要变更的分组。')
        with db:
            set_links(db, keys, add, remove)
        return dict(keys=keys, add=add, remove=remove)

    gid = data.get('id')
    if op == 'create':
        gid = uuid.uuid4().hex
    else:
        require(isinstance(gid, str) and gid in groups, '找不到这个分组。')
    removed = []
    with db:
        if op in ('create', 'edit'):
            row = dict(id=gid, name=name_of(data.get('name')), parent=data.get('parent', ''),
                       color=data.get('color', 0))
            groups[gid] = row
            validate_groups(list(groups.values()))
            if op == 'create':
                install(db)
                db.execute("""INSERT INTO media_groups(id,parent,name,color,pos)
                              VALUES(?,?,?,?,(SELECT coalesce(max(pos),-1)+1 FROM media_groups))""",
                           (gid, row['parent'] or None, row['name'], row['color']))
                db.execute("UPDATE meta SET value=? WHERE key='format'", (FORMAT,))
            else:
                db.execute('UPDATE media_groups SET parent=?,name=?,color=? WHERE id=?',
                           (row['parent'] or None, row['name'], row['color'], gid))
        elif op == 'move':
            delta = data.get('delta')
            require(type(delta) is int and delta in (-1, 1))
            siblings = [i for i, g in groups.items() if g['parent'] == groups[gid]['parent']]
            dest = siblings.index(gid) + delta
            require(0 <= dest < len(siblings), '已经移到边界。')
            other = siblings[dest]
            pos = dict(db.execute('SELECT id,pos FROM media_groups WHERE id IN (?,?)', (gid, other)))
            db.executemany('UPDATE media_groups SET pos=? WHERE id=?',
                           ((-1, gid), (pos[gid], other), (pos[other], gid)))
        elif op == 'delete':
            removed = [gid] + [i for i, g in groups.items() if g['parent'] == gid]
            require(set(valid_ids(data.get('confirm', []), groups)) == set(removed),
                    '分组内容已改变，请重新确认。')
            db.execute('DELETE FROM media_groups WHERE id=?', (gid,))
            if len(removed) == len(groups):
                db.execute("UPDATE meta SET value=? WHERE key='format'", (base_format,))
        else:
            raise ValueError('未知的分组操作。')
        rows = definitions(db)
        require(len(rows) == len(groups) - len(removed))
    return dict(groups=rows, id=gid, removed=removed)
