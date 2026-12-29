"""Group persistence, corruption handling, and import rollback in disposable libraries."""
import hashlib
import json
import sqlite3
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import fileops
import media_groups
import vault as v


class GroupTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = v.create(self.base)
        self.lib = v.Library(self.root)
        self.addCleanup(lambda: self.lib.close())
        config = self.lib.state()['suggested']
        config['accounts'][0]['name'] = '临时账号'
        self.lib.configure(config)
        self.photos = []
        for i in range(4):
            f = self.base / f'照片{i}.png'
            Image.new('RGB', (24, 24), (22, i * 42, 22)).save(f)
            self.photos.append(f)
        self.first, self.second, self.third = self.ingest(self.photos[:3])['items']
        self.files_before = self.files()

    def files(self):
        return {(str(p.relative_to(self.root)), p.stat().st_mtime_ns, p.read_bytes())
                for folder in ('Media', 'Preview') for p in (self.root/folder).rglob('*') if p.is_file()}

    def ingest(self, paths, groups=None):
        return self.lib.save(dict(files=self.lib.select(paths, '素材'), tasks=[], groupIds=groups or []), True)

    def group(self, name='城市漫游', parent='', color=0):
        return self.lib.group_update(dict(mode='create', name=name, parent=parent, color=color))['id']

    def assign(self, keys, add=None, remove=None):
        return self.lib.group_update(dict(mode='assign', keys=keys, add=add or [], remove=remove or []))

    def snap(self):
        return media_groups.snapshot(self.lib.db, self.lib.assets, check=True)

    def fmt(self):
        return self.lib.db.execute("SELECT value FROM meta WHERE key='format'").fetchone()[0]

    def reopen(self):
        self.lib.close()
        self.lib = v.Library(self.root)

    def test_open_preserves_pre_group_format(self):
        self.reopen()
        self.assertEqual(self.fmt(), v.FORMAT)
        self.assertEqual(self.snap(), ([], {}))
        backup = self.lib.export(self.base / 'old.zip')
        with zipfile.ZipFile(backup) as z:
            raw = json.loads(z.read(v.MANIFEST))
            self.assertNotIn('groups', raw)
            self.assertEqual(raw['format'], v.FORMAT)
        self.lib.rename(self.first, '改名')
        self.assertEqual(self.fmt(), fileops.CUSTOM_FORMAT)
        other = self.group()
        self.assertEqual(self.fmt(), media_groups.FORMAT)
        self.lib.group_update(dict(mode='delete', id=other, confirm=[other]))
        self.assertEqual(self.fmt(), fileops.CUSTOM_FORMAT)
        self.reopen()
        self.assertFalse(self.lib.verify())

    def test_multi_membership_and_idempotent_changes(self):
        project = self.group()
        sub = self.group('花絮', project, 3)
        common = self.group('常用')
        self.assign([self.first, self.second], [sub])
        self.assign([self.first], [project, common])
        self.assign([self.first], [project, common])
        self.assign([self.first, self.third], [], [sub])
        self.assign([self.first, self.third], [], [sub])
        self.reopen()
        self.assertEqual(self.snap()[1], {self.first: sorted([project, common]), self.second: [sub]})
        self.assertEqual(self.files_before, self.files())
        self.assertFalse(self.lib.verify())

    def test_create_edit_order_and_invalid_parents(self):
        first, second = self.group(), self.group('新品')
        child = self.group('预告', first)
        sibling = self.group('现场', first)
        self.lib.group_update(dict(mode='move', id=sibling, delta=-1))
        self.lib.group_update(dict(mode='move', id=second, delta=-1))
        self.assign([self.third], [sibling])
        self.reopen()
        self.assertEqual([g['id'] for g in self.snap()[0]], [second, first, sibling, child])
        for i, parent in [(first, second), (child, child), (child, sibling), (first, '坏编号')]:
            with self.assertRaises(ValueError):
                self.lib.group_update(dict(mode='edit', id=i, name='改名', parent=parent))
        self.lib.group_update(dict(mode='edit', id=sibling, name='精彩现场', parent=second, color=5))
        row = next(g for g in self.snap()[0] if g['id'] == sibling)
        self.assertEqual((row['name'], row['color'], row['parent']), ('精彩现场', 5, second))
        self.assertEqual(self.snap()[1][self.third], [sibling])
        self.assertEqual(self.files_before, self.files())

    def test_untrusted_values(self):
        for bad in [False, 13, None, {}, [], '', '  ', '\u200b', '上\n下', '\x00', 'a\u202e', 'a\ud800', '长'*49,
                    '全部分组', '未分组', '全部素材']:
            with self.assertRaises(ValueError):
                self.group(bad)
        project = self.group('  Café  ')
        self.assertEqual(self.snap()[0][0]['name'], 'Café')
        for same in ['café', 'Cafe\u0301', 'Ｃａｆé']:
            with self.assertRaises(ValueError):
                self.group(same)
        self.group('Café', project)
        self.group('<参考> "A" & B 🌿')
        for bad in (-1, True, '2', 6, None):
            with self.assertRaises(ValueError):
                self.group('无效色', color=bad)
        for ids in [[project, project], [False], ['0'*32], [{}]]:
            with self.assertRaises(ValueError):
                self.assign([self.first], ids)
        with self.assertRaises(ValueError):
            self.assign([self.first, '0'*64], [project])
        with self.assertRaises(ValueError):
            self.assign([self.first], [project], [project])
        self.assertFalse(self.snap()[1])
        self.assertEqual(self.files_before, self.files())

    def test_delete_parent_preserves_files_and_work(self):
        project, common = self.group(), self.group('常用')
        sub = self.group('花絮', project)
        self.assign([self.first], [project, common])
        self.assign([self.second], [sub])
        wid = self.lib.save(dict(kind='图文', title='图文', tasks=[dict(p='mp')],
                                 files=[dict(sha=self.second, role='配图', name='照片1.png')]))['id']
        before = self.lib.get(wid)
        with self.assertRaises(ValueError):
            self.lib.group_update(dict(mode='delete', id=project, confirm=[project]))
        self.assertEqual(len(self.snap()[0]), 3)
        self.lib.group_update(dict(mode='delete', id=project, confirm=[project, sub]))
        self.reopen()
        self.assertEqual(self.snap()[1], {self.first: [common]})
        self.assertEqual(self.lib.get(wid), before)
        self.assertEqual(self.files_before, self.files())
        self.assertFalse(self.lib.verify())

    def test_archive_purge_restore_and_reimport(self):
        target = self.group()
        self.assign([self.first, self.second], [target])
        self.lib.media_update('trash', [self.first, self.second])
        with self.assertRaises(ValueError):
            self.assign([self.third, self.first], [target])
        self.assertNotIn(self.third, self.snap()[1])
        self.lib.media_update('restore', [self.first])
        self.lib.media_update('purge', [self.second])
        self.reopen()
        self.assertEqual(self.snap()[1], {self.first: [target]})
        self.ingest([self.photos[1]])
        self.assertNotIn(self.second, self.snap()[1])
        self.assertTrue(self.photos[1].exists())
        self.assertFalse(self.lib.verify())

    def test_import_new_duplicate_and_recycle_recovery(self):
        project, common = self.group(), self.group('复用')
        self.assign([self.first], [project])
        self.lib.media_update('trash', [self.first])
        receipt = self.ingest([self.photos[0], self.photos[3], self.photos[3]], [common])
        self.assertEqual((receipt['added'], receipt['reused']), (1, 2))
        self.assertEqual(len(self.lib.assets), 4)
        self.assertNotIn('trashedAt', self.lib.assets[self.first])
        self.assertEqual(self.snap()[1][self.first], sorted([project, common]))
        self.assertEqual(self.snap()[1][receipt['items'][1]], [common])
        self.assertFalse(self.lib.verify())

    def test_rename_backup_roundtrip(self):
        project = self.group()
        sub = self.group('封面', project)
        self.group('空组')
        self.assign([self.first, self.second], [sub, project])
        self.lib.rename(self.first, '海边黄昏')
        self.lib.media_update('trash', [self.second])
        self.assertEqual(self.fmt(), media_groups.FORMAT)
        expected = self.snap()
        backup = self.lib.export(self.base/'grouped.zip')
        with zipfile.ZipFile(backup) as z:
            self.assertEqual(len(z.namelist()), len(self.lib.assets)+2)
            self.assertEqual(json.loads(z.read(v.MANIFEST))['format'], media_groups.FORMAT)
        self.reopen()
        self.assertEqual(self.snap(), expected)
        restored = v.Library(v.restore(backup, self.base))
        try:
            self.assertEqual(media_groups.snapshot(restored.db, restored.assets, check=True), expected)
            self.assertTrue(restored.custom_names)
            self.assertEqual(restored.assets[self.first]['name'], '海边黄昏.png')
            self.assertIn('trashedAt', restored.assets[self.second])
            self.assertFalse(restored.verify())
        finally:
            restored.close()

    def test_editor_only_groups_new_imports(self):
        old, destination = self.group(), self.group('本次拍摄')
        self.assign([self.first], [old])
        from_library = dict(sha=self.first, name='照片0.png', role='配图')
        fresh = self.lib.select([self.photos[-1]], '封面')
        result = self.lib.save(dict(kind='图文', title='双来源', tasks=[],
                                    files=[from_library, *fresh], groupIds=[destination]))
        entered = result['items'][0]
        self.assertEqual(self.snap()[1], {self.first: [old], entered: [destination]})
        work = self.lib.get(result['id'])
        self.assertNotIn('groupIds', work)
        self.assertEqual(len(work['files']), 2)
        self.assertFalse(self.lib.verify())

    def test_group_links_roll_back_with_work(self):
        project = self.group()
        with self.lib.db:
            self.lib.db.execute("""CREATE TEMP TRIGGER bad BEFORE INSERT ON works
                 BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.DatabaseError):
            self.lib.save(dict(kind='图文', title='写入失败', tasks=[],
                               files=self.lib.select([self.photos[-1]], '封面'), groupIds=[project]))
        self.assertEqual(self.snap()[1], {})
        self.assertEqual(self.files_before, self.files())
        self.reopen()
        self.assertFalse(self.lib.state()['works'])
        self.assertEqual(len(self.lib.assets), 3)

    def test_corrupt_manifests_are_refused_before_restore(self):
        project = self.group()
        self.group('子组', project)
        self.assign([self.first], [project])
        source = self.lib.export(self.base / 'ok.zip')
        with zipfile.ZipFile(source) as z:
            entries = {k: z.read(k) for k in z.namelist()}
        destination = self.base / '恢复'
        destination.mkdir()
        for n, mutate in enumerate([
                lambda d: d.pop('groups'), lambda d: d.pop('groupLinks'),
                lambda d: d.update(groups=[]), lambda d: d.update(format=v.FORMAT),
                lambda d: d['groups'][0].update(parent=d['groups'][1]['id']),
                lambda d: d['groups'].append(d['groups'][1]),
                lambda d: d['groups'][0].update(color='x'),
                lambda d: d['groupLinks'].update({'0'*64: [project]}),
                lambda d: d['groupLinks'].update({self.first: [project, project]}),
                lambda d: d['groupLinks'].update({self.first: ['0'*32]}),
                lambda d: d['groupLinks'].update({self.first: []})]):
            data = json.loads(entries[v.MANIFEST])
            mutate(data)
            manifest = v.enc(data).encode()
            with zipfile.ZipFile(self.base / f'bad{n}.zip', 'x') as z:
                for name, body in entries.items():
                    if name == v.MANIFEST:
                        body = manifest
                    elif name == '索引校验.txt':
                        body = hashlib.sha256(manifest).hexdigest().encode()
                    z.writestr(name, body)
            with self.assertRaises(ValueError):
                v.restore(self.base / f'bad{n}.zip', destination)
            self.assertEqual(list(destination.iterdir()), [])
        self.assertEqual(self.files_before, self.files())

    def test_first_create_rollback(self):
        with self.lib.db:
            self.lib.db.execute("""CREATE TEMP TRIGGER bad BEFORE UPDATE ON meta
                  WHEN NEW.key='format' BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.DatabaseError):
            self.group()
        self.assertEqual(self.fmt(), v.FORMAT)
        self.assertEqual(self.snap(), ([], {}))
        self.assertIsNone(self.lib.db.execute("SELECT 1 FROM sqlite_master WHERE name='media_groups'").fetchone())
        self.reopen()
        self.group()
        self.assertEqual(len(self.snap()[0]), 1)

    def test_rollback_links_and_import(self):
        old, new = self.group(), self.group('临时')
        self.assign([self.first], [old])
        before = self.snap()
        with self.lib.db:
            self.lib.db.execute("""CREATE TEMP TRIGGER bad BEFORE INSERT ON media_members
                 BEGIN SELECT RAISE(ABORT,'test'); END""")
        with self.assertRaises(sqlite3.DatabaseError):
            self.assign([self.first], [new], [old])
        with self.assertRaises(sqlite3.DatabaseError):
            self.ingest([self.photos[3]], [new])
        self.assertEqual(len(self.lib.assets), 3)
        self.reopen()
        self.assertEqual(self.snap(), before)
        self.assertEqual(self.files_before, self.files())
        self.assertEqual(len(self.lib.assets), 3)
        with self.assertRaises(ValueError):
            self.ingest([self.photos[3]], ['0'*32])
        self.assertFalse(self.lib.verify())

    def test_large_batches_do_not_read_media(self):
        groups = [self.group('栏目'+str(i)) for i in range(20)]
        # Exercise the relational layer, not 10,000 media imports. No file is needed.
        keys = [f'{i:064x}' for i in range(10000)]
        with self.lib.db:
            self.lib.db.executemany('INSERT INTO assets VALUES(?,?)', ((h, '{}') for h in keys))
        self.lib.assets.update({k: {} for k in keys})
        start = time.perf_counter()
        with patch.object(self.lib, 'path', side_effect=AssertionError('unexpected media access')):
            self.assign(keys, groups[:5])
            self.assign(keys[:5000], [], groups[:2])
            self.assign(keys[5000:], [groups[-1]])
            _, links = self.snap()
        self.assertEqual(len(links), 10000)
        self.assertEqual(sum(map(len, links.values())), 45000)
        self.assertEqual(len(links[keys[32]]), 3)
        self.assertEqual(len(links[keys[-1]]), 6)
        self.assertEqual(self.files_before, self.files())
        print(f'10,000 assets / 45,000 memberships, {time.perf_counter()-start:.2f}s')


if __name__ == '__main__':
    unittest.main(verbosity=2)
