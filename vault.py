"""Local, relocatable single-user media library."""
import os, json, hashlib, re, shutil, sqlite3, zipfile, uuid, time, tempfile, datetime
from pathlib import Path
from urllib.parse import urlsplit, parse_qs, unquote
from PIL import Image, ImageOps
import framelog as fl
import catalog as cat
import article
import fileops
import media_groups as groups
import library_upgrade
import base64, io
from urllib.parse import quote

DB='LiChuan.sqlite3'
FORMAT='LiChuan_2.1'
V2_DB='立传.sqlite3'
V2_FORMAT='LiChuan_2'
MANIFEST='立传清单.json'
LEGACY_DB='帧库.sqlite3'
LEGACY_FORMAT='FrameShelf_1'
LEGACY_MANIFEST='帧库清单.json'
COVERS=('封面','横屏封面','竖屏封面')
ROLES=('视频','配图','界面素材',*COVERS)
VIDEO='mp4 mov m4v mkv avi webm mpg mpeg flv ts mts m2ts wmv mxf 3gp'.split()
PHOTO='jpg jpeg png webp gif bmp tif tiff heic heif avif jfif'.split()
CHUNK=4*1024*1024
HASH=re.compile(r'[a-f0-9]{64}')
UUID=re.compile(r'[a-f0-9]{32}')
def uid():return uuid.uuid4().hex
def now():return datetime.datetime.now().isoformat(timespec='seconds')
def enc(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def must(cond,msg='数据格式不正确，请检查文件是否完整。'):
    if not cond:raise ValueError(msg)
def ext(n):return Path(n).suffix[1:].lower()
def safe(s,n=75):
    s=re.sub(r'[\x00-\x1f<>:"/\\|?*]', '_', s).strip(' .')[:n].rstrip(' .') or '未命名'
    if s.split('.')[0].upper() in {'CON','PRN','AUX','NUL','CONIN$','CONOUT$'} or re.match('^(com|lpt)[0-9](\\.|$)',s,re.I): s='_'+s
    return s
def media_name(name):
    must(ext(name) in VIDEO+PHOTO,'不支持该文件类型，请选择视频或图片。')
    return safe(Path(name).stem,64)+'.'+ext(name)
def media_rel(sha,name):
    return '媒体/'+sha[:2]+'/'+sha[2:26]+'/'+media_name(name)
SUBFOLDERS={'视频':'Video','横屏封面':'Cover-H','竖屏封面':'Cover-V','封面':'Cover','配图':'Image','界面素材':'UI'}
def file_kind(asset):
    return SUBFOLDERS.get(asset.get('role')) or ('Video' if ext(asset['name']) in VIDEO else 'Image')

def stored_name(a,original=False):
    stamp=a['addedAt'][:10]
    code=file_kind(a)
    if a.get('renamed') and not original:
        return f"Media/{stamp}/{code}/{a['name']}"
    return f"Media/{stamp}/{code}/{code}-{stamp.replace('-','')}-{a['number']:03d}.{ext(a['name'])}"

def preview_rel(a):
    if 'number' not in a:return '预览/'+a['sha']+'.jpg'
    return 'Preview/'+str(Path(stored_name(a,True)).with_suffix('.jpg').as_posix()).split('/',1)[1]

def allocate(a,root,stamp,counters):
    a=dict(a,addedAt=stamp)
    key=(stamp[:10],file_kind(a))
    while True:
        n=counters.get(key,0)+1
        counters[key]=n
        a['number']=n
        a['rel']=stored_name(a)
        # A file left by an interrupted operation must never be overwritten.
        if a['rel'].casefold() not in counters.get('reserved',()) and not checked_path(root,a['rel']).exists() and not checked_path(root,preview_rel(a)).exists():break
    return a

def numbering(assets):
    counters={'reserved':set()}
    for a in assets:
        counters['reserved'].add(a['rel'].casefold())
        if 'number' in a:
            key=(a['addedAt'][:10],file_kind(a))
            counters[key]=max(a['number'],counters.get(key,0))
    return counters

def unique(base,stem):
    for n in range(1,100000):
        p=base/(stem if n==1 else f'{stem} ({n})')
        if not p.exists():return p
    raise ValueError('此位置的同名目录太多。')
def library_dir(parent):
    for i in range(1,100000):
        candidate=parent/('LiChuan_Library' if i==1 else f'LiChuan_Library_{i:02d}')
        if not candidate.exists():return candidate
    raise ValueError('此目录下的素材库太多。')
def checked_path(root,rel):
    full=(root/rel).resolve()
    must(full.is_relative_to(root) and full!=root,'素材路径超出库目录。')
    must(full==root/rel,'检测到素材路径重定向，请使用原始素材库目录。')
    return root/rel
def space(p,n):
    must(shutil.disk_usage(p).free>=n+2*1024**2,'目标盘剩余空间不足，请选择其他位置。')

class Progress:
    def __init__(self,emit,caption,total):
        self.total,self.x,self.emit,self.caption,self.last=total,0,emit,caption,0
        self.update(0)
    def update(self,n):
        self.x+=n
        if time.monotonic()-self.last>.15 or self.x==self.total:
            self.emit(self.caption,self.x,self.total)
            self.last=time.monotonic()

def transfer(f,out=None,progress=None):
    sha=hashlib.sha256()
    n=0
    while True:
        buf=f.read(CHUNK)
        if not buf:break
        sha.update(buf)
        if out:out.write(buf)
        n+=len(buf)
        if progress:progress.update(len(buf))
    return sha.hexdigest(),n

def thumb(root,item):
    if ext(item['name']) not in PHOTO:return
    try:
        target=checked_path(root,preview_rel(item))
        if target.is_file():return
        target.parent.mkdir(parents=True,exist_ok=True)
        with Image.open(checked_path(root,item['rel'])) as im:
            if im.width*im.height>88000000:return
            im.thumbnail((640,640),Image.Resampling.LANCZOS)
            im=ImageOps.exif_transpose(im)
            im.convert('RGB').save(target,format='JPEG',quality=86)
    except Exception:pass

def check_asset(a):
    must(isinstance(a,dict) and type(a.get('renamed',False)) is bool)
    if a.get('renamed'):
        must('number' in a and isinstance(a['name'],str) and '.' in a['name'])
        fileops.valid_stem(a['name'].rsplit('.',1)[0])
    must(a.get('role','') in ('',*ROLES))
    must(HASH.fullmatch(a['sha']) and isinstance(a['size'],int) and a['size']>0)
    must(a['name']==Path(a['name']).name and ext(a['name']) in PHOTO+VIDEO)
    if 'number' in a:
        must(type(a['number']) is int and 0<a['number']<10**12)
        must(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}',a['addedAt']))
        must(datetime.datetime.fromisoformat(a['addedAt']).isoformat(timespec='seconds')==a['addedAt'])
        must(a['rel']==stored_name(a),'素材路径与入库信息不符。')
    else:
        must('addedAt' not in a and a['rel']==media_rel(a['sha'],a['name']))
    must(type(a.get('planned',False)) is bool)
    if a.get('trashedAt'):must(datetime.datetime.fromisoformat(a['trashedAt']).isoformat(timespec='seconds')==a['trashedAt'])
    return a
def line(obj,k,limit=2000):
    x=obj.get(k,'')
    must(isinstance(x,str) and len(x)<=limit,'字段过长或格式错误，请检查 '+k)
    return x
def work_data(d,assets,config=None,resolved=None):
    files=[]
    seen_files=set()
    resolved=resolved or {}
    for x in d['files']:
        h=x['sha']
        must(h in assets and not assets[h].get('trashedAt'),'素材不在当前库中或已移入回收站，请先恢复后再选择。')
        n=x['name']
        role=x['role']
        must(role in ROLES and ext(n) in (VIDEO if role=='视频' else PHOTO) and n==Path(n).name,'素材角色或文件名错误。')
        must((role=='视频')==(ext(assets[h]['name']) in VIDEO),'文件内容与当前素材类别不匹配。')
        if assets[h].get('renamed'):n=assets[h]['name']
        if (h,role) not in seen_files:
            seen_files.add((h,role))
            files.append(dict(sha=h,name=n,role=role))
    when=cat.schedule(line(d,'when',40))
    accid=line(d,'accountId',32)
    if accid:must(UUID.fullmatch(accid))
    tasks=[]
    names=cat.display_map(config)
    for t in d['tasks']:
        p=line(t,'p')
        must(p in names,'请选择账号索引中的发布平台。')
        ident=t.get('uid') or uid()
        must(UUID.fullmatch(ident) and not any(u['uid']==ident for u in tasks))
        u={k:line(t,k,1000000 if k=='body' else 8000) for k in ['account','when','url','remote','title','body','cover','video','accountId','group']}
        if u['accountId']:must(UUID.fullmatch(u['accountId']))
        u['account']=u['account'].strip() or '主号'
        u['url']=u['url'].strip()
        u['remote']=u['remote'].strip()
        u['when']=cat.schedule(u['when'])
        u['ownTime']=bool(t.get('ownTime',u['when']!=when))
        u['ownAccount']=bool(t.get('ownAccount',not u['accountId'] or u['accountId']!=accid))
        u['coverMode']=t.get('coverMode','')
        must(u['coverMode'] in ('','all','wide','tall'))
        for k,roles in [('cover',COVERS),('video',('视频',))]:
            u[k]=resolved.get(u[k],u[k])
            if u[k] and not any(a['sha']==u[k] and a['role'] in roles for a in files):u[k]=''
        if t.get('markedAt') and t.get('done') and t['markedAt']==u['when']:
            u['markedAt']=u['when']
        tasks.append(dict(**u,p=p,uid=ident,done=bool(t.get('done'))))
    title=line(d,'title').strip()
    must(title,'请先给作品取个名字。')
    must(d['kind'] in ('视频','图文') and UUID.fullmatch(d['id']))
    theme=d.get('theme','jade')
    must(theme in article.THEMES)
    body=line(d,'body',1000000)
    doc=[]
    if d['kind']=='图文':
        refs={f['sha'] for f in files if f['role']!='视频'}
        doc=article.clean(d.get('doc',article.from_text(body)),refs,resolved)
        if 'doc' in d:body=article.plain(doc).strip('\n')
        must(len(enc(doc))<=12000000 and len(body)<=1000000,'文章过长，请分篇保存。')
    tags=cat.hashtags(line(d,'tags',64000))
    must(len(tags)<=64000,'标签内容过长。')
    return dict(id=d['id'],title=title,kind=d['kind'],body=body,tags=tags,notes=line(d,'notes',100000),
                when=when,accountId=accid,doc=doc,theme=theme,
                created=line(d,'created',35),updated=line(d,'updated',35),archived=bool(d.get('archived')),files=files,tasks=tasks)

def selected_covers(w,t=None,config=None):
    covers=[f for f in w['files'] if f['role'] in COVERS]
    if not t or not covers:return covers
    explicit=next((f for f in covers if t.get('cover')==f['sha']),None)
    if explicit:return [explicit]
    if w['kind']=='图文':return covers[:1]
    mode=t.get('coverMode') or next((p['cover'] for p in (config or {}).get('platforms',[]) if p['id']==t['p']),'all')
    if mode=='all':return covers
    role='横屏封面' if mode=='wide' else '竖屏封面'
    return [next((f for f in covers if f['role']==role),covers[0])]

def check_snap(s):
    for k in ('id','key'):must(HASH.fullmatch(s[k]))
    must(isinstance(s['account'],bool) and s['p'] in fl.PLATFORMS and isinstance(s['data'],dict))
    for k in ('at','p','name','group','source','link','series','published','remote','kind','approx','lang'):
        must(isinstance(s[k],str))
    must(s['key']==fl.sid(s['account'],s['group'],s['p'],s['remote']) and s['id']==fl.sid(s['key'],s['source'],s['at']))
    for k,v in s['data'].items():must(k in fl.METRICS+fl.ACC and isinstance(v,(float,int)) and fl.number(v)!=None)
    return s

SCHEMA="""
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assets (sha TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS works (id TEXT PRIMARY KEY,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snaps (id TEXT PRIMARY KEY,object TEXT NOT NULL,body TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS by_object ON snaps(object);
CREATE TABLE IF NOT EXISTS links (object TEXT PRIMARY KEY,work TEXT NOT NULL);
"""
def connect(path):
    db=sqlite3.connect(str(path),timeout=5,check_same_thread=False)
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('PRAGMA foreign_keys=ON')
    return db

def prepare(root):
    root.mkdir()
    for folder in ('Media','Preview'):(root/folder).mkdir()
    db=connect(root/DB)
    try:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT INTO meta VALUES('format',?)",(FORMAT,))
            library_upgrade.install_indexes(db)
    finally:db.close()

def create(parent):
    root=library_dir(Path(parent).resolve())
    prepare(root)
    return root

def allrows(db,table):
    return [json.loads(row[0]) for row in db.execute('SELECT body FROM '+table)]

def is_pending(w):
    return not w.get('archived') and (not w['tasks'] or any(not t.get('done') for t in w['tasks']))

def pending_assets(works):
    return {f['sha'] for w in works if is_pending(w) for f in w['files']}

def iter_chunks(keys,size):
    from itertools import islice
    it=iter(keys)
    while part:=list(islice(it,size)):yield part

def put_snaps(db,snaps):
    db.executemany('INSERT OR REPLACE INTO snaps VALUES(?,?,?)',((s['id'],s['key'],enc(s)) for s in snaps))
def match_links(works,summaries,manual,config=None):
    # Only use unambiguous, explicit post IDs. Titles never trigger a binding.
    bypost={}
    grouped={}
    mappings={a['id']:a['group'] for a in (config or {}).get('accounts',[])}
    for w in works:
        for t in w['tasks']:
            p=t['p']
            ids=set()
            if t['remote']:ids.add(t['remote'])
            elif t['url']:
                try:
                    u=urlsplit(t['url'])
                    path=unquote(u.path)
                    q=parse_qs(u.query)
                    strong={'objectId','feedId','object_id','modal_id','aweme_id','item_id','itemId','video_id','noteId','note_id','bvid','v','post_id','story_fbid','sn','vid','id'}
                    ids.update(v for k,l in q.items() if k in strong for v in l)
                    m=re.search(r'/(?:video|shorts|reels?|explore|status|posts|videos|p|live|embed|discovery/item|note|article|s|detail|pin|answer|zvideo|photo|feed|tv)/([\w-]+)',path)
                    if m:ids.add(m.group(1))
                    if u.hostname=='youtu.be':ids.add(path.strip('/'))
                    if p=='li':
                        a=re.search(r'(?:activity[-:]|ugcPost[-:])(\d+)',path)
                        if a:ids.add(a.group(1))
                except ValueError:pass
            for n in ids:
                if not n:continue
                group=mappings.get(t.get('accountId')) or t.get('group','')
                if group:grouped.setdefault((p,n,group),set()).add(w['id'])
                else:bypost.setdefault((p,n),set()).add(w['id'])
    counts={}
    for s in summaries:
        k=(s['p'],s['remote'])
        counts[k]=counts.get(k,0)+1
    for s in summaries:
        k=(s['p'],s['remote'])
        found=grouped.get((*k,s['group']),set())
        if not found and counts[k]==1:found=bypost.get(k,set())
        s['work']=manual.get(s['key'],next(iter(found)) if not s['account'] and len(found)==1 else '')
        s['auto']=s['key'] not in manual and bool(s['work'])
    return summaries

def meta(db,key,default=None):
    row=db.execute('SELECT value FROM meta WHERE key=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default

def store_meta(db,key,data):
    db.execute('INSERT OR REPLACE INTO meta VALUES(?,?)',(key,enc(data)))

def upgrade_legacy(root):
    """Take a short, consistent read-only SQLite snapshot. The previous app keeps its original DB."""
    v2=(root/V2_DB).is_file()
    old=checked_path(root,V2_DB if v2 else LEGACY_DB)
    src=sqlite3.connect(old.as_uri()+'?mode=ro',uri=True,timeout=5)
    try:
        src.execute('PRAGMA trusted_schema=OFF')
        library_upgrade.revision(src)
        must(src.execute("SELECT value FROM meta WHERE key='format'").fetchone()==((V2_FORMAT if v2 else LEGACY_FORMAT),),'无法识别旧版素材库。')
        dest=checked_path(root,'.upgrade-'+uid()+'.tmp')
        try:
            target=connect(dest)
            try:
                src.backup(target)
                assets={a['sha']:check_asset(a) for a in allrows(target,'assets')}
                oldworks=allrows(target,'works')
                config=cat.index_config(meta(target,'catalog')) if meta(target,'catalog') else None
                upgraded=[work_data(w,assets,config) for w in oldworks]
                with target:
                    target.execute("UPDATE meta SET value=? WHERE key='format'",(FORMAT,))
                    target.executemany('UPDATE works SET body=? WHERE id=?',((enc(w),w['id']) for w in upgraded))
                    store_meta(target,'tagBank',cat.tag_bank(meta(target,'tagBank'),upgraded))
                    store_meta(target,'converted',True)
            finally:target.close()
            dest.rename(root/DB)
        finally:dest.unlink(missing_ok=True)
    finally:src.close()

def check_locations(assets):
    for key in ('rel','preview'):
        paths={((a['rel'] if key=='rel' else preview_rel(a)).casefold()) for a in assets.values()}
        must(len(paths)==len(assets),'素材目录中发现重名记录，请检查原库。')

class Library:
    def __init__(self,path,emit=lambda *a:None):
        import msvcrt
        self.root=Path(path).resolve()
        self.emit=emit
        self.pending={}
        self.unresolved=False
        self.paste_dir=None
        self.report=None
        self.db=None
        must(self.root.is_dir() and any((self.root/n).is_file() for n in (DB,V2_DB,LEGACY_DB)),
             '请选中包含 LiChuan.sqlite3 的库目录，也支持立传 2.0 或帧库的旧目录。')
        self.lockfile=open(checked_path(self.root,'.frame-lock'),'a+b')
        self.lockfile.seek(0)
        try:msvcrt.locking(self.lockfile.fileno(),msvcrt.LK_NBLCK,1)
        except Exception:
            self.lockfile.close()
            raise ValueError('素材库正在其他窗口使用，请先关闭另一个窗口。')
        try:
            if not (self.root/DB).is_file():upgrade_legacy(self.root)
            self.db=connect(checked_path(self.root,DB))
            library_upgrade.revision(self.db)
            library_format=self.db.execute("SELECT value FROM meta WHERE key='format'").fetchone()
            must(library_format in ((FORMAT,),(fileops.CUSTOM_FORMAT,),(groups.FORMAT,)),'素材库版本不匹配。')
            self.assets={}
            for h,body in self.db.execute('SELECT sha,body FROM assets'):
                a=check_asset(json.loads(body))
                must(h==a['sha'],'素材索引不一致，请从备份恢复。')
                self.assets[h]=a
            check_locations(self.assets)
            groups.snapshot(self.db,self.assets,check=True)
            fileops.recover(self)
            fileops.recover_purge(self)
            self._summary=None
            self.custom_names=library_format==(fileops.CUSTOM_FORMAT,) or any(a.get('renamed') for a in self.assets.values())
            self.config=meta(self.db,'catalog')
            if self.config:self.config=cat.index_config(self.config)
            # Verify stored identifiers, references and restricted rich text before UI rendering.
            for wid,body in self.db.execute('SELECT id,body FROM works'):
                record=json.loads(body)
                must(wid==record['id'],'作品编号不匹配。')
                work_data(record,self.assets,self.config)
            for rowid,objectid,body in self.db.execute('SELECT id,object,body FROM snaps'):
                snap=check_snap(json.loads(body))
                must(snap['id']==rowid and snap['key']==objectid,'采集记录不一致。')
            # Only migrate after validating all records under the library lock.
            self.migration_backup=library_upgrade.upgrade(self.db,self.root)
        except:
            self.close()
            raise
    def discard_pending(self):
        self.pending.clear()
        if self.paste_dir:
            old=self.paste_dir
            self.paste_dir=None
            try:old.cleanup()
            except OSError:pass
    def close(self):
        self.discard_pending()
        try:
            if self.db:self.db.close()
        finally:
            self.lockfile.close()
            self.report=None
            self._summary=None
    def path(self,h):
        must(h in self.assets,'找不到此素材。')
        return checked_path(self.root,self.assets[h]['rel'])
    def rename(self,h,stem):
        return fileops.rename(self,h,stem)
    def group_update(self,data):
        return groups.update(self.db,self.assets,data,fileops.CUSTOM_FORMAT if self.custom_names else FORMAT)
    def media_update(self,op,keys):
        must(isinstance(keys,list) and keys and all(isinstance(h,str) and h in self.assets for h in keys),'请选择当前库内的素材。')
        keys=list(dict.fromkeys(keys))
        works=allrows(self.db,'works')
        used={f['sha'] for w in works for f in w['files']}
        planned=pending_assets(works)
        changed={}
        stamp=now()
        for h in keys:
            a=dict(self.assets[h])
            if op in ('restore','purge'):
                must(a.get('trashedAt'),'请先移入回收站。')
                a.pop('trashedAt')
            else:
                must(not a.get('trashedAt'),'该素材已在回收站中。')
            if op in ('trash','purge'):
                must(h not in used,'素材仍被作品引用，请先在关联作品中移除。已归档的作品也会保留引用。')
                a['trashedAt']=stamp
            elif op in ('plan','unplan'):
                must(h not in planned,'这份素材已有待发布的作品，请先调整该作品的发布安排。')
                a['planned']=op=='plan'
            elif op!='restore':raise ValueError('未知的素材操作。')
            changed[h]=a
        if op=='purge':fileops.purge(self,changed)
        else:self.update_assets(changed)
        return self.state()

    def update_assets(self,changed):
        with self.db:self.db.executemany('UPDATE assets SET body=? WHERE sha=?',[(enc(a),h) for h,a in changed.items()])
        self.assets.update(changed)

    def organize(self):
        old=[a for a in self.assets.values() if 'number' not in a]
        if not old:return self.state()
        total=sum(a['size'] for a in old)
        space(self.root,total)
        progress=Progress(self.emit,'正在整理旧库素材',total)
        counters=numbering(self.assets.values())
        stamp=now()
        changed={}
        copied=[]
        try:
            for a in old:
                item=allocate(a,self.root,stamp,counters)
                h=a['sha']
                dest=checked_path(self.root,item['rel'])
                dest.parent.mkdir(exist_ok=True,parents=True)
                with self.path(h).open('rb') as f,dest.open('xb') as out:
                    copied.append(dest)
                    must(transfer(f,out,progress)==(h,a['size']),'旧库原件校验不通过，整理已取消。')
                changed[h]=item
            self.update_assets(changed)
        except Exception:
            for dest in copied:dest.unlink(missing_ok=True)
            raise
        for a in changed.values():thumb(self.root,a)
        return self.state()
    def state(self):
        works=sorted(allrows(self.db,'works'),key=lambda w:w['updated'],reverse=True)
        assets=[]
        for a in self.assets.values():
            prev=preview_rel(a)
            assets.append(dict(a,preview=prev if checked_path(self.root,prev).is_file() else '',missing=not self.path(a['sha']).is_file()))
        if self._summary is None:self._summary=fl.summarize(allrows(self.db,'snaps'))
        summary=[dict(x) for x in self._summary]
        bank=cat.tag_bank(meta(self.db,'tagBank'),works)
        group_rows,group_links=groups.snapshot(self.db,self.assets)
        return dict(path=str(self.root),customNames=self.custom_names,base=self.root.as_uri(),works=works,assets=assets,
                    groups=group_rows,groupLinks=group_links,
                    config=self.config,suggested=None if self.config else cat.suggested(works,summary),
                    converted=meta(self.db,'converted',False),tagList=cat.tag_list(bank,works),
                    platforms=cat.display_map(self.config),standard=fl.PLATFORMS,
                    summary=match_links(works,summary,dict(self.db.execute('SELECT * FROM links')),self.config),
                    snapshots=sum(s['count'] for s in summary),free=shutil.disk_usage(self.root).free)
    def configure(self,data):
        clean=cat.index_config(data)
        used={t['p'] for w in allrows(self.db,'works') for t in w['tasks']}
        must(used<={p['id'] for p in clean['platforms']},'旧作品仍在使用这个平台。可将平台停用以保留历史记录。')
        with self.db:store_meta(self.db,'catalog',clean)
        self.config=clean
    def tags(self,op,raw):
        works=allrows(self.db,'works')
        bank=cat.tag_bank(meta(self.db,'tagBank'),works)
        items=cat.parse_tags(raw)
        must(items,'请先输入标签。')
        pins=cat.parse_tags(bank['pinned'])
        saved=cat.parse_tags(bank['saved'])
        keys={cat.tag_key(t) for t in items}
        contains=lambda t:cat.tag_key(t) in keys
        if op=='add':
            saved.extend(items)
        elif op=='pin':
            if any(contains(t) for t in pins):pins=[t for t in pins if not contains(t)]
            else:pins.extend(items)
        elif op=='remove':
            must(not any(contains(t) for w in works for t in cat.parse_tags(w['tags'])),'标签仍被作品引用，请先在作品中移除。')
            saved=[t for t in saved if not contains(t)]
            pins=[t for t in pins if not contains(t)]
        else:raise ValueError('未知标签操作。')
        bank=cat.tag_bank(dict(saved=saved,pinned=pins),works)
        with self.db:store_meta(self.db,'tagBank',bank)
        return cat.tag_list(bank,works)
    def picture(self,key):
        if key in self.pending:
            p,size,mtime=self.pending[key]
            must(p.is_file() and p.stat().st_size==size and p.stat().st_mtime_ns==mtime,'刚才选择的图片已变化，请重新选择。')
        else:p=self.path(key)
        must(ext(p.name) in PHOTO and p.is_file(),'找不到要复制的图片。')
        return p
    def paste_image(self,data):
        encoded=data.get('data','')
        must(len(encoded)<=72*1024**2,'剪贴板图片过大，请从本机文件插入。')
        try:
            raw=base64.b64decode(encoded,validate=True)
            with Image.open(io.BytesIO(raw)) as im:
                fmt=im.format
                must(im.width*im.height<=88000000)
                im.verify()
            extn={'PNG':'png','JPEG':'jpg','GIF':'gif','WEBP':'webp','BMP':'bmp','AVIF':'avif'}[fmt]
        except Exception as e:raise ValueError('剪贴板图片无法识别，请从本机文件插入。') from e
        if not self.paste_dir:self.paste_dir=tempfile.TemporaryDirectory(prefix='.paste-',dir=self.root,ignore_cleanup_errors=True)
        name='Clipboard-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.'+extn
        path=Path(self.paste_dir.name)/name
        path.write_bytes(raw)
        return self.select([path],'配图')[0]
    def rich_copy(self,data):
        if data.get('id'):
            w=self.get(data['id'])
            must(w['kind']=='图文','仅图文作品支持排版复制。')
            nodes=w['doc'];theme=w['theme']
        else:
            nodes=data['doc'];theme=data.get('theme','jade')
        keys=list(dict.fromkeys(article.picture_refs(nodes)))
        paths={k:self.picture(k) for k in keys}
        clean=article.clean(nodes,paths.keys())
        plain=article.plain(clean).strip('\n')
        must(plain.strip() or keys,'请先填写文章内容。')
        fragment=article.embedded(clean,paths,theme)
        return {'html':article.clipboard_html(fragment),'text':plain or '[图片]','images':len(list(article.picture_refs(clean)))}
    def select(self,paths,role):
        must(role in (*ROLES,'素材'))
        result=[]
        picked={}
        for path in paths:
            p=Path(path)
            actual=role
            if role=='素材':
                actual='视频' if ext(p.name) in VIDEO else ('封面' if re.search('封面|cover',p.stem,re.I) else '配图')
            must(p.is_file() and ext(p.name) in (VIDEO if actual=='视频' else PHOTO),'请选择对应格式的文件。')
            size=p.stat().st_size
            must(size>0,'不能导入空文件 '+p.name)
            tid=uid()
            picked[tid]=(p,size,p.stat().st_mtime_ns)
            result.append(dict(token=tid,name=p.name,role=actual,size=size,src=p.resolve().as_uri()))
        self.pending.update(picked)
        return result
    def save(self,d,standalone=False):
        must(self.config,'请先建立账号和平台索引。')
        must(isinstance(d.get('files'),list) and isinstance(d.get('tasks'),list),'素材或任务列表无效。')
        # Only files being imported (tokens) participate. Reusing a library file in
        # an editor must not silently change its existing organization.
        group_ids=d.get('groupIds',[])
        if group_ids!=[]:groups.valid_ids(group_ids,groups.group_map(self.db))
        old=self.db.execute('SELECT body FROM works WHERE id=?',(d.get('id',''),)).fetchone()
        if d.get('id'):must(old,'未找到原作品，请重新打开。')
        d['id']=d.get('id') or uid()
        d['updated']=now()
        d['created']=json.loads(old[0])['created'] if old else d['updated']
        tokens={x['token']:x['role'] for x in d['files'] if x.get('token')}
        must(tokens.keys()<=self.pending.keys(),'选择的文件已失效，请重新选择。')
        if standalone:must(tokens,'请至少选择一份素材。')
        progress=Progress(self.emit,'正在复制并校验素材',sum(self.pending[t][1] for t in tokens))
        resolved={}
        added={}
        staged={}
        touched={}
        flags={x['token']:bool(x.get('planned')) for x in d['files'] if x.get('token')}
        assigned=pending_assets(allrows(self.db,'works')) if standalone and any(flags.values()) else set()
        counters=numbering(self.assets.values())
        with tempfile.TemporaryDirectory(prefix='.import-',dir=self.root) as tmp:
            for token in tokens:
                p,size,mtime=self.pending[token]
                space(self.root,size)
                dest=Path(tmp)/token
                with p.open('rb') as f,dest.open('xb') as out:
                    h,n=transfer(f,out,progress)
                must(n==size and p.stat().st_mtime_ns==mtime,'文件已变化，请重新选择 '+p.name)
                must(tokens[token] in ROLES and (tokens[token]=='视频')==(ext(p.name) in VIDEO))
                known=touched.get(h) or self.assets.get(h) or added.get(h)
                if known:
                    a=dict(known)
                    must((ext(a['name']) in VIDEO)==(ext(p.name) in VIDEO),'同一份文件无法同时作为图片和视频。')
                else:
                    a=allocate(dict(sha=h,name=p.name,size=n,role=tokens[token]),self.root,d['updated'],counters)
                a.pop('trashedAt',None)
                if standalone and flags[token] and h not in assigned:a['planned']=True
                if h in self.assets and a!=self.assets[h]:touched[h]=a
                target=checked_path(self.root,a['rel'])
                if target in staged:
                    dest.unlink()
                elif target.exists():
                    with target.open('rb') as f:must(transfer(f)==(h,n),'库内有文件校验失败，请先检查素材库。')
                    dest.unlink()
                else:
                    staged[target]=dest
                resolved[token]=h
                if h not in self.assets:added[h]=a
            for x in d['files']:
                if x.get('token'):x['sha']=resolved[x['token']]
            if not standalone:
                previous={y['sha'] for y in json.loads(old[0])['files']} if old else set()
                active=is_pending(d)
                for x in d['files']:
                    h=x.get('sha')
                    item=touched.get(h) or self.assets.get(h)
                    if item and item.get('planned') and (h not in previous or active):
                        touched[h]=dict(item,planned=False)
            w=None if standalone else work_data(d,{**self.assets,**added,**touched},self.config,resolved)
            moved=[]
            try:
                with self.db:
                    self.db.executemany('INSERT INTO assets VALUES(?,?)',((h,enc(a)) for h,a in added.items()))
                    self.db.executemany('UPDATE assets SET body=? WHERE sha=?',[(enc(a),h) for h,a in touched.items()])
                    if group_ids and resolved:
                        groups.set_links(self.db,list(dict.fromkeys(resolved.values())),group_ids,[])
                    if w:
                        self.db.execute('INSERT OR REPLACE INTO works VALUES(?,?)',(w['id'],enc(w)))
                        store_meta(self.db,'tagBank',cat.tag_bank(meta(self.db,'tagBank'),[w]))
                    for target,dest in staged.items():
                        target.parent.mkdir(parents=True,exist_ok=True)
                        dest.rename(target)
                        moved.append((target,dest))
            except Exception:
                for target,dest in moved:
                    try:target.rename(dest)
                    except OSError:pass
                raise
            self.assets.update(added)
            self.assets.update(touched)
            self.discard_pending()
            for a in added.values():thumb(self.root,a)
            return dict(id=w['id'] if w else '',added=len(added),reused=len(tokens)-len(added),items=list(dict.fromkeys(resolved.values())))
    def get(self,wid):
        r=self.db.execute('SELECT body FROM works WHERE id=?',(wid,)).fetchone()
        must(r,'找不到该作品。')
        return json.loads(r[0])
    def change(self,wid,tid=None,desired=None):
        w=self.get(wid)
        must(desired is None or type(desired) is bool,'发布状态无效。')
        if tid is not None:
            t=next((t for t in w['tasks'] if t['uid']==tid),None)
            must(t,'此平台任务已不存在，请刷新。')
            if desired==t['done']:return dict(work=w,cleared=[])
            t['done']=not t['done'] if desired is None else desired
            if t['done'] and not t['when']:
                t['when']=t['markedAt']=now()[:16]
                t['ownTime']=True
            elif not t['done'] and t.pop('markedAt',None)==t['when']:
                t['when']='';t['ownTime']=bool(w['when'])
        else:
            if desired==w['archived']:return dict(work=w,cleared=[])
            w['archived']=not w['archived'] if desired is None else desired
        w['updated']=now()
        changed={}
        if is_pending(w):
            for f in w['files']:
                h=f['sha']
                if self.assets[h].get('planned'):changed[h]=dict(self.assets[h],planned=False)
        with self.db:
            self.db.execute('UPDATE works SET body=? WHERE id=?',(enc(w),wid))
            self.db.executemany('UPDATE assets SET body=? WHERE sha=?',[(enc(a),h) for h,a in changed.items()])
        self.assets.update(changed)
        return dict(work=w,cleared=list(changed))
    def preview_xlsx(self,paths):
        self.report=None
        docs=[]
        found={}
        for p in paths:
            try:tab,items,omit=fl.parse(p)
            except ValueError:raise
            except Exception as e:raise ValueError('无法读取 '+Path(p).name+'，请使用立记直接导出的 .xlsx 文件。') from e
            docs.append(dict(name=Path(p).name,tab=tab,skip=omit,count=len(items)))
            for r in items:
                if r['id'] not in found or r['flat']:found[r['id']]=r
        known=set()
        for ids in iter_chunks(found,400):
            clause=','.join('?' for _ in ids)
            known.update(x[0] for x in self.db.execute('SELECT id FROM snaps WHERE id IN ('+clause+')',ids))
        self.report=found
        return dict(docs=docs,new=len(found.keys()-known),repeat=sum(d['count'] for d in docs)-len(found.keys()-known),
                  works=len({r['key'] for r in found.values() if not r['account']}),accounts=len({r['key'] for r in found.values() if r['account']}),
                  platforms=list(dict.fromkeys(r['p'] for r in found.values())))
    def accept(self):
        must(self.report,'请先选择立记报表。')
        rows=[]
        for ids in iter_chunks(self.report,400):
            clause=','.join('?' for _ in ids)
            old={h for h,body in self.db.execute('SELECT id,body FROM snaps WHERE id IN ('+clause+')',ids) if json.loads(body).get('flat')}
            rows.extend(self.report[h] for h in ids if h not in old or self.report[h]['flat'])
        with self.db:put_snaps(self.db,rows)
        self._summary=None
        self.report=None
    def link(self,key,wid):
        if wid:self.get(wid)
        must(self.db.execute('SELECT 1 FROM snaps WHERE object=?',(key,)).fetchone())
        with self.db:self.db.execute('INSERT OR REPLACE INTO links VALUES(?,?)',(key,wid))
    def history(self,key):
        return sorted([json.loads(x[0]) for x in self.db.execute('SELECT body FROM snaps WHERE object=?',(key,))],key=lambda s:s['at'],reverse=True)
    def verify(self):
        issues=[]
        progress=Progress(self.emit,'正在校验库内文件',sum(a['size'] for a in self.assets.values()))
        if self.db.execute('PRAGMA integrity_check').fetchone()!=('ok',):issues.append('数据库完整性异常')
        try:groups.snapshot(self.db,self.assets,check=True)
        except (ValueError,sqlite3.DatabaseError):issues.append('素材分组或关联异常')
        for h,a in self.assets.items():
            try:
                with self.path(h).open('rb') as f:ok=transfer(f,None,progress)==(h,a['size'])
            except OSError:ok=False
            if not ok:issues.append(a['name']+'  ·  '+h[:10])
        for w in allrows(self.db,'works'):
            try:work_data(w,self.assets,self.config)
            except Exception:issues.append(w.get('title','作品')+'  ·  素材引用异常')
        return issues
    def pack(self,parent,wid,tid=''):
        w=self.get(wid)
        t=next((i for i in w['tasks'] if i['uid']==tid),None)
        names=cat.display_map(self.config)
        label=(names[t['p']]+' '+t['account']+' - ' if t else '')+w['title']
        root=unique(Path(parent),safe(label,55))
        files=w['files']
        if t:
            preferred=t.get('video') or next((f['sha'] for f in files if f['role']=='视频'),'')
            covers=selected_covers(w,t,self.config)
            files=[f for f in files if f['role'] in ('配图','界面素材') or (f['role']=='视频' and f['sha']==preferred) or f in covers]
        total=sum(self.assets[f['sha']]['size'] for f in files)
        space(parent,total)
        progress=Progress(self.emit,'正在整理作品文件',total)
        with tempfile.TemporaryDirectory(prefix='.export-',dir=parent) as tmp:
            base=Path(tmp)/'files'
            base.mkdir()
            urls={}
            for i,f in enumerate(files,1):
                out=base/f['role']/(f'{i:02d} - '+media_name(f['name']))
                out.parent.mkdir(exist_ok=True)
                urls[f['sha']]=quote(out.relative_to(base).as_posix(),safe='/')
                with self.path(f['sha']).open('rb') as source,out.open('xb') as dest:
                    must(transfer(source,dest,progress)[0]==f['sha'],'素材损坏，整理已取消。')
            def write_copy(target,t):
                title=t.get('title') or w['title']
                text=t.get('body') or w['body']
                if w['kind']=='视频' and w.get('tags'):text=text.rstrip()+'\n\n'+w['tags']
                target.write_text(title+'\n\n'+text,encoding='utf-8-sig')
            write_copy(base/'发布文案.txt',t or {})
            if w.get('tags'):(base/'标签.txt').write_text(w['tags'],encoding='utf-8-sig')
            if w['kind']=='图文':
                # Prefer relative media for portable, lossless viewing even when the clipboard requires conversion.
                doc=article.clean(w.get('doc',[]),urls.keys())
                layout=article.render(doc,urls,w.get('theme','jade'))
                (base/'公众号正文.html').write_text(article.page_html(w['title'],layout),encoding='utf-8')
            if not t and w['tasks']:
                for j,u in enumerate(w['tasks'],1):
                    p=base/'各平台文案'
                    p.mkdir(exist_ok=True)
                    write_copy(p/(str(j)+' '+safe(names[u['p']]+' '+u['account'])+'.txt'),u)
            base.rename(root)
        return str(root)
    def export(self,dest):
        dest=Path(dest).resolve()
        must(dest.suffix.lower()=='.zip' and not dest.is_relative_to(self.root),'请将备份 ZIP 保存到素材库文件夹以外。')
        entries={t:allrows(self.db,t) for t in ['works','assets','snaps']}
        catalog=cat.index_config(self.config)
        tagbank=cat.tag_bank(meta(self.db,'tagBank'),entries['works'])
        version=fileops.CUSTOM_FORMAT if any(a.get('renamed') for a in entries['assets']) else FORMAT
        group_rows,group_links=groups.snapshot(self.db,self.assets,check=True)
        if group_rows:
            entries.update(groups=group_rows,groupLinks=group_links)
            version=groups.FORMAT
        raw=enc(dict(format=version,exported=now(),links=dict(self.db.execute('SELECT * FROM links')),
                     catalog=catalog,tagBank=tagbank,**entries)).encode('utf-8')
        must(len(raw)<=384*1024**2,'索引过大，请直接复制完整的素材库目录。')
        total=sum(a['size'] for a in entries['assets'])
        space(dest.parent,total+len(raw)+len(entries['assets'])*1500)
        progress=Progress(self.emit,'正在导出并校验素材',total)
        part=dest.with_name('.lichuan-'+uid()+'.tmp')
        try:
            with zipfile.ZipFile(part,'x',allowZip64=True) as z:
                z.writestr(MANIFEST,raw,compress_type=zipfile.ZIP_DEFLATED)
                z.writestr('索引校验.txt',hashlib.sha256(raw).hexdigest())
                for a in entries['assets']:
                    h=a['sha']
                    must(self.path(h).is_file(),'缺少库内原件，已停止导出。请先找回 '+a['name'])
                    with self.path(h).open('rb') as source,z.open(a['rel'],'w',force_zip64=True) as out:
                        must(transfer(source,out,progress)==(h,a['size']),'原件内容有变化，已停止导出。请检查 '+a['name'])
            os.replace(part,dest)
        finally:part.unlink(missing_ok=True)
        return str(dest)

def restore(zip_path,parent,emit=lambda *a:None):
    parent=Path(parent).resolve()
    root=library_dir(parent)
    with zipfile.ZipFile(zip_path) as z:
        must(all(not i.is_dir() and i.filename==i.orig_filename and not i.flag_bits&1 and i.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED) for i in z.infolist()),'备份内的文件名或压缩格式无效。')
        infos={i.filename:i for i in z.infolist()}
        legacy=LEGACY_MANIFEST in infos
        manifest=LEGACY_MANIFEST if legacy else MANIFEST
        must(len(infos)==len(z.infolist()) and manifest in infos and '索引校验.txt' in infos,'请选择立传或旧版帧库导出的完整 ZIP 备份。')
        must(infos[manifest].file_size<=384*1024**2 and infos['索引校验.txt'].file_size==64)
        raw=z.read(manifest)
        must(hashlib.sha256(raw).hexdigest()==z.read('索引校验.txt').decode('ascii'),'索引校验失败，备份可能损坏。')
        d=json.loads(raw)
        must(d['format'] in ((LEGACY_FORMAT,) if legacy else (V2_FORMAT,FORMAT,fileops.CUSTOM_FORMAT,groups.FORMAT)),'此备份与当前版本不兼容。')
        assets={a['sha']:check_asset(a) for a in d['assets']}
        if d['format']==groups.FORMAT:
            must(d.get('groups') and 'groupLinks' in d,'备份缺少分组或关联数据。')
            groups.validate_backup(d['groups'],d['groupLinks'],assets)
        else:
            must('groups' not in d and 'groupLinks' not in d,'备份分组版本不一致。')
        must(len(assets)==len(d['assets'])==len({a['rel'].casefold() for a in assets.values()}))
        must(set(infos)=={manifest,'索引校验.txt',*(a['rel'] for a in assets.values())},'备份包含多余或缺失的文件。请使用原始备份。')
        check_locations(assets)
        must(all(infos[a['rel']].file_size==a['size'] for a in assets.values()),'备份内的文件大小与索引不符。')
        total=sum(a['size'] for a in assets.values())
        space(parent,total+len(raw)*2)
        config=None if legacy else cat.index_config(d['catalog'])
        works=[work_data(w,assets,config) for w in d['works']]
        bank=cat.tag_bank(d.get('tagBank'),works)
        snaps=[check_snap(s) for s in d['snaps']]
        wids={w['id'] for w in works}
        keys={s['key'] for s in snaps}
        must(len(wids)==len(works) and len({s['id'] for s in snaps})==len(snaps),'备份中存在重复记录。')
        must(all(k in keys and (not v or v in wids) for k,v in d['links'].items()))
        progress=Progress(emit,'正在恢复素材并核对文件',total)
        with tempfile.TemporaryDirectory(prefix='.restore-',dir=parent) as tmp:
            base=Path(tmp)/'data'
            prepare(base)
            stamp=now()
            counters=numbering(assets.values())
            for h,a in assets.items():
                source_rel=a['rel']
                if 'number' not in a:
                    a=assets[h]=allocate(a,base,stamp,counters)
                dest=checked_path(base,a['rel'])
                must(infos[source_rel].file_size==a['size'])
                dest.parent.mkdir(parents=True,exist_ok=True)
                with z.open(source_rel) as f,dest.open('xb') as out:
                    must(transfer(f,out,progress)==(h,a['size']),'备份中的文件校验失败 '+a['name'])
                thumb(base,a)
            db=connect(base/DB)
            try:
                with db:
                    db.executemany('INSERT INTO assets VALUES(?,?)',((h,enc(a)) for h,a in assets.items()))
                    db.executemany('INSERT INTO works VALUES(?,?)',((w['id'],enc(w)) for w in works))
                    put_snaps(db,snaps)
                    if any(a.get('renamed') for a in assets.values()):
                        db.execute("UPDATE meta SET value=? WHERE key='format'",(fileops.CUSTOM_FORMAT,))
                    if d['format']==groups.FORMAT:groups.restore(db,d['groups'],d['groupLinks'])
                    store_meta(db,'converted',legacy)
                    store_meta(db,'tagBank',bank)
                    if config:store_meta(db,'catalog',config)
                    db.executemany('INSERT INTO links VALUES(?,?)',d['links'].items())
            finally:db.close()
            base.rename(root)
    return root
