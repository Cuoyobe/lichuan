"""Windows regression checks against disposable local libraries; no real user data."""
import ctypes, hashlib, logging, os, sqlite3, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import converter, diagnostics, fileops, lichuan, studio, vault as v
from PIL import Image

class Isolation(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.base=Path(self.t.name)
        self.lib=v.Library(v.create(self.base))
        self.root=self.lib.root
        cfg=self.lib.state()['suggested']
        cfg['accounts'][0]['name']='样本账号'
        self.lib.configure(cfg)
        self.originals=[]
        for i in range(3):
            p=self.base/('外部样本%d.PNG'%i)
            Image.new('RGB',(32,24),(i+11,i+43,17)).save(p)
            self.originals.append(p)
        selected=self.lib.select(self.originals,'配图')
        self.h,self.k,self.m=self.lib.save(dict(files=selected,tasks=[]),True)['items']
    def tearDown(self):
        self.lib.close()
        self.t.cleanup()
    def work(self,name='测试',when=''):
        return self.lib.save(dict(kind='图文',title=name,files=[dict(sha=self.h,name='初始.png',role='配图')],
            tasks=[dict(p='mp',when=when),dict(p='dy')],doc=[dict(tag='img',ref=self.h)]))['id']
    def test_rename_preserves_references(self):
        ids=[self.work(str(i)) for i in range(3)]
        self.lib.change(ids[-1])
        original=self.lib.path(self.h)
        before=self.originals[0].read_bytes()
        a=self.lib.rename(self.h,'片头 02 #海岸 🌊')
        self.assertEqual(a['name'],'片头 02 #海岸 🌊.png')
        self.assertFalse(original.exists())
        self.assertEqual(self.lib.path(self.h).read_bytes(),before)
        self.assertEqual(self.originals[0].read_bytes(),before)
        for i,ident in enumerate(ids):
            w=self.lib.get(ident)
            self.assertEqual(w['title'],str(i))
            self.assertEqual(w['files'][0]['name'],a['name'])
            self.assertEqual(w['doc'][0]['ref'],self.h)
        packed=Path(self.lib.pack(self.base,ids[0]))
        self.assertTrue(any(a['name'] in p.name for p in packed.rglob('*.png')))
        self.lib.export(self.base/'库.zip')
        recovered=v.Library(v.restore(self.base/'库.zip',self.base))
        try:
            self.assertEqual(self.lib.state()['assets'],recovered.state()['assets'])
            self.assertEqual(self.lib.state()['works'],recovered.state()['works'])
            self.assertFalse(recovered.verify())
        finally:recovered.close()
        self.lib.close()
        self.lib=v.Library(self.root)
        self.assertFalse(self.lib.verify())
    def test_names_and_conflicts(self):
        l=self.lib
        prev=l.path(self.h)
        for n in ['','..',' ','x.',' L','bad/name','x\\y','a*b','AUX','nul.old','COM¹','LPT8','bad:','a\x01','a\u202eb','a'*121]:
            with self.subTest(n=n),self.assertRaises(ValueError):l.rename(self.h,n)
        l.rename(self.k,'夏季')
        with self.assertRaises(ValueError):l.rename(self.h,'夏季')
        new=prev.with_name('已存在.png')
        new.write_bytes(b'keep')
        with self.assertRaises(ValueError):l.rename(self.h,'已存在')
        self.assertEqual(new.read_bytes(),b'keep')
        self.assertEqual(l.path(self.h),prev)
        l.rename(self.h,'MYpic')
        l.rename(self.h,'mypic')
        self.assertIn('mypic.png',os.listdir(prev.parent))
        l.rename(self.h,'mypic')
        l.rename(self.h,'花.样')
        self.assertEqual(l.path(self.h).name,'花.样.png')
        self.assertFalse(l.verify())
    def test_file_is_busy_or_changed(self):
        path=self.lib.path(self.h)
        api=ctypes.WinDLL('kernel32',use_last_error=True)
        api.CreateFileW.restype=ctypes.c_void_p
        handle=api.CreateFileW(str(path),-2147483648,1,None,3,128,None)
        self.assertNotEqual(handle,ctypes.c_void_p(-1).value)
        try:
            with self.assertRaises(OSError):self.lib.rename(self.h,'锁定')
        finally:api.CloseHandle(ctypes.c_void_p(handle))
        self.assertEqual(path,self.lib.path(self.h))
        self.assertIsNone(v.meta(self.lib.db,'fileMove'))
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.lib.rename(self.h,'拒绝变更')
        output=self.base/'上次.zip'
        output.write_bytes(b'OK')
        with self.assertRaises(ValueError):self.lib.export(output)
        self.assertEqual(output.read_bytes(),b'OK')
    def test_abort_and_recover(self):
        wid=self.work()
        old=self.lib.path(self.h)
        self.lib.db.execute("CREATE TEMP TRIGGER no_commit BEFORE UPDATE ON works BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(sqlite3.DatabaseError):self.lib.rename(self.h,'变更失败')
        self.assertTrue(old.exists())
        self.assertFalse(old.with_name('变更失败.png').exists())
        self.assertEqual(self.lib.get(wid)['files'][0]['name'],'初始.png')
        # Reproduce the persisted state between a successful move and the SQLite commit.
        target=old.with_name('断电.png')
        with self.lib.db:
            v.store_meta(self.lib.db,'fileMove',dict(sha=self.h,rel=target.relative_to(self.root).as_posix(),name=target.name))
        old.rename(target)
        self.lib.close()
        self.lib=v.Library(self.root)
        self.assertFalse(target.exists())
        self.assertTrue(old.exists())
        self.assertFalse(self.lib.verify())
    def test_interrupted_recycle_cleanup(self):
        l=self.lib
        l.media_update('trash',[self.h,self.k])
        with self.assertRaises(ValueError):l.rename(self.h,'回收站')
        old=l.path(self.h)
        second=l.path(self.k)
        original=second.read_bytes()
        second.write_bytes(b'not our image')
        with self.assertRaises(ValueError):l.media_update('purge',[self.h,self.k])
        self.assertTrue(old.is_file())
        self.assertEqual(second.read_bytes(),b'not our image')
        second.write_bytes(original)
        token=v.uid()
        directory=self.root/('.purge-'+token)
        directory.mkdir()
        with l.db:v.store_meta(l.db,'pendingPurge',dict(id=token,keys=[self.h,self.k]))
        old.rename(directory/(self.h+'.media'))
        l.close()
        self.lib=v.Library(self.root)
        self.assertTrue(old.is_file())
        self.assertFalse(directory.exists())
        self.lib.media_update('purge',[self.h,self.k])
        self.assertFalse(old.exists())
        self.assertTrue(self.originals[0].is_file())
    def test_status_retry_and_schedule(self):
        for when in ['','2026-01-01T09:10']:
            wid=self.work(when=when)
            tid=self.lib.get(wid)['tasks'][0]['uid']
            for desired in [True,True,False,False]:
                r=self.lib.change(wid,tid,desired)
                self.assertEqual(r['work']['tasks'][0]['done'],desired)
                self.assertFalse(r['work']['tasks'][1]['done'])
            self.assertEqual(self.lib.get(wid)['tasks'][0]['when'],when)
            with self.assertRaises(ValueError):self.lib.change(wid,'unknown',True)
    def test_single_writer(self):
        with self.assertRaises(ValueError):v.Library(self.root)
        self.assertFalse(self.lib.verify())
    def test_broken_backup(self):
        backup=self.base/'ok.zip'
        self.lib.export(backup)
        with zipfile.ZipFile(backup) as src, zipfile.ZipFile(self.base/'坏.zip','w') as out:
            for info in src.infolist():out.writestr(info,src.read(info))
            out.writestr('额外文件.txt','unsupported')
        with self.assertRaises(ValueError):v.restore(self.base/'坏.zip',self.base)
        self.assertEqual(list(self.base.glob('LiChuan_Library*')),[self.root])
        self.assertFalse(self.lib.verify())
    def test_dup_and_discard(self):
        with self.assertRaises(ValueError):self.lib.select([self.originals[0],self.base/'找不到.jpg'],'配图')
        self.assertFalse(self.lib.pending)
        for _ in range(200):
            self.lib.select(self.originals,'配图')
            self.lib.discard_pending()
        self.assertFalse(self.lib.pending)
        st=studio.Studio(lambda m:None)
        for i in range(10000):st.remember('one',self.base/str(i))
        self.assertEqual(len(st.results),1)
        st.dispatch('toolForget',dict(keys=['one'],results=[]),None,None)
        self.assertFalse(st.results or st.last_result)
    def test_queue_and_rename(self):
        desktop=lichuan.Desktop(self.base/'用户')
        desktop.v=self.lib
        key=desktop.studio.add_files([self.lib.path(self.h)])['good'][0]['id']
        with patch.object(studio.Studio,'running',True):
            with self.assertRaises(ValueError):desktop.process('rename',dict(sha=self.h,stem='忙'),None)
        data=desktop.process('rename',dict(sha=self.h,stem='更新'),None)
        self.assertIn(key,data['inputs'])
        self.assertEqual(desktop.studio.inputs[key]['path'],self.lib.path(self.h))
        self.assertTrue(self.lib.path(self.h).exists())
        self.lib.media_update('trash',[self.h])
        with self.assertRaises(ValueError):desktop.process('mediaUpdate',dict(mode='purge',keys=[self.h]),None)
    def test_timeout(self):
        import io
        class Process:
            stdout=io.BytesIO()
            stopped=False
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def poll(self):return None
            def wait(self):return 0
            def kill(self):self.stopped=True
        dummy=Process()
        with patch.object(converter.subprocess,'Popen',return_value=dummy),patch.object(converter,'STALL_TIMEOUT',-1):
            with self.assertRaises(TimeoutError):
                converter.execute(dict(path=self.originals[0],info={'duration':0}),[],self.base/'result.mov',lambda *a:None,threading.Event())
        self.assertTrue(dummy.stopped)

class Stress(unittest.TestCase):
    def test_task_delta(self):
        with tempfile.TemporaryDirectory() as tmp:
            lib=v.Library(v.create(tmp))
            try:
                cfg=lib.state()['suggested'];cfg['accounts'][0]['name']='回归测试';lib.configure(cfg)
                ids=[]
                for i in range(1200):
                    wid=v.uid()
                    ids.append((wid,v.enc(v.work_data(dict(id=wid,title=str(i),kind='图文',files=[],tasks=[dict(p='dy'),dict(p='yt')]),{},cfg))))
                with lib.db:lib.db.executemany('INSERT INTO works VALUES (?,?)',ids)
                initial=lib.state()
                self.assertEqual(len(initial['works']),1200)
                begin=time.monotonic()
                for wid,_ in ids[:100]:
                    t=lib.get(wid)['tasks'][0]
                    change=lib.change(wid,t['uid'],True)
                    self.assertLess(len(v.enc(change)),len(v.enc(initial['works'][0]))+400)
                print('1200 works / 2400 tasks, 100 status updates %.2fs'%(time.monotonic()-begin))
                self.assertEqual(sum(w['tasks'][0]['done'] for w in lib.state()['works']),100)
            finally:lib.close()

if __name__=='__main__':unittest.main(verbosity=2)
