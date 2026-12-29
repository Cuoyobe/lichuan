"""Desktop bridge for the two offline production tools, usable before opening a library."""
import os, threading, base64, io, json, zipfile, math, re, subprocess, tempfile
from pathlib import Path
from PIL import Image, ImageOps
import converter as cv
import diagnostics
from vault import uid, must, ext, now

def friendly(e):
    if isinstance(e,FileNotFoundError):return '文件找不到了，请检查原路径。'
    if isinstance(e,PermissionError):return '文件被占用或没有读写权限。'
    if isinstance(e,(KeyError,TypeError,IndexError)):return '文件信息或参数不完整。'
    if isinstance(e,OSError) and e.errno==28:return '所选磁盘剩余空间不足。'
    if isinstance(e,Image.UnidentifiedImageError):return '当前图片格式无法读取，请使用 PNG、JPEG、WebP、TIFF 等常用图片。'
    return str(e)[:480] or '操作未完成。'

def checked_dimensions(w,h):
    w=cv.integer(w,16,8192);h=cv.integer(h,16,8192)
    must(w*h<=24000000,'画布最多支持 2400 万像素，请减小尺寸。')
    return w,h

def clean_project(raw):
    must(isinstance(raw,dict),'封面工程无法识别。')
    w,h=checked_dimensions(raw['width'],raw['height'])
    def num(x,low,high):
        must(type(x) in (float,int) and math.isfinite(x) and low<=x<=high,'工程中的图层参数超出范围。')
        return x
    def color(s):
        must(isinstance(s,str) and re.fullmatch('#[a-fA-F0-9]{6}',s),'无效颜色。')
        return s
    def text(s,n=256):
        must(isinstance(s,str) and len(s)<=n,'工程中的文字长度超出范围。')
        return s
    items=raw['items'];must(isinstance(items,list) and len(items)<=10,'最多可以使用 10 个图层。')
    clean=dict(width=w,height=h,bg=color(raw['bg']),transparent=bool(raw.get('transparent')),items=[])
    ids=set()
    for x in items:
        type_=x['kind'];must(type_ in ('image','text','rect'))
        key=text(x['id'],64)
        must(re.fullmatch('[a-f0-9]{32}',key) and key not in ids)
        ids.add(key)
        item=dict(id=key,kind=type_,name=text(x['name'],512),hidden=bool(x.get('hidden')),locked=bool(x.get('locked')),
                  x=num(x['x'],-1000000,1000000),y=num(x['y'],-1000000,1000000),
                  w=num(x['w'],.01,1000000),h=num(x['h'],.01,1000000),rot=num(x['rot'],-3600,3600),
                  opacity=num(x['opacity'],0,1))
        if type_=='image':
            asset=text(x['asset'],64)
            must(re.fullmatch('[a-f0-9]{32}',asset))
            item.update(asset=asset,brightness=num(x.get('brightness',100),0,200),contrast=num(x.get('contrast',100),0,200),
                        saturation=num(x.get('saturation',100),0,250),flip=bool(x.get('flip')))
        elif type_=='text':
            align=x['align'];must(align in ('left','center','right'))
            item.update(text=text(x['text'],3000),color=color(x['color']),size=num(x['size'],1,4000),
                        font=text(x['font'],160),bold=bool(x.get('bold')),stroke=num(x.get('stroke',0),0,128),
                        outline=color(x.get('outline','#000000')),shadow=bool(x.get('shadow')),align=align,
                        spacing=num(x.get('spacing',0),-20,150),line=num(x.get('line',1.2),.7,3))
        else:item.update(color=color(x['color']),corner=num(x.get('corner',0),0,512))
        clean['items'].append(item)
    return clean

def prep_art(path):
    must(path.is_file() and ext(path.name) in cv.IMAGE_EXT,'请选择图片文件。')
    with cv.image_source(path) as inp:
        must(inp.width*inp.height<=88000000,'图片像素过多，请先缩小。')
        reduced=max(inp.size)>4096
        if cv.frame_count(inp)!=1:raise ValueError('封面仅支持静态单张图片，请使用 PNG、JPG 或 WebP。')
        keepOriginal=ext(path.name) not in ('heic','heif') and inp.format in ('JPEG','PNG','WEBP') and cv.frame_count(inp)==1 and inp.getexif().get(274,1)==1 and max(inp.size)<=4096 and path.stat().st_size<=18*1024**2
        raw=None
        if keepOriginal:
            w,h=inp.size;raw=path.read_bytes()
        else:
            inp.thumbnail((4096,4096),Image.Resampling.LANCZOS)
            im=ImageOps.exif_transpose(inp)
            w,h=im.size
            buf=io.BytesIO()
            im.convert('RGBA' if cv.transparent(im) else 'RGB').save(buf,format='PNG',compress_level=3)
            raw=buf.getvalue()
    return raw,reduced

def art_info(key,data):
    must(isinstance(data,bytes) and len(data)<=68*1024**2,'图片资源过大。')
    with Image.open(io.BytesIO(data)) as im:
        must(im.format in ('JPEG','PNG','WEBP') and max(im.size)<=4096 and getattr(im,'n_frames',1)==1,'无效的图层图片。')
        w,h=im.size;kind=im.format.lower()
        im.verify()
    return dict(id=key,width=w,height=h,src='data:image/'+kind+';base64,'+base64.b64encode(data).decode('ascii'))

def project_assets(layout):
    return list(dict.fromkeys(x['asset'] for x in layout['items'] if x['kind']=='image'))

def replace_checked(path,writer):
    partial=path.with_name('.LiChuan-'+uid()+'.tmp')
    try:
        writer(partial)
        must(partial.is_file() and partial.stat().st_size,'生成的文件为空。')
        os.replace(partial,path)
    finally:partial.unlink(missing_ok=True)

class Studio:
    def __init__(self,emit):
        self.emit=emit
        self.inputs={};self.destinations={};self.results={}
        self.last_result={};self.art={};self.worker=None;self.stop=threading.Event()
    @property
    def running(self):
        return bool(self.worker and self.worker.is_alive())
    def add_files(self,paths):
        good=[];bad=[]
        must(len(paths)+len(self.inputs)<=2000,'转换列表最多容纳 2000 个文件，请分批添加。')
        seen=set()
        cached={(v['path'],v['stamp']):k for k,v in self.inputs.items()}
        for i,p in enumerate(paths):
            p=Path(p)
            if p in seen:continue
            seen.add(p)
            try:
                p=p.resolve()
                st=p.stat();key=cached.get((p,(st.st_size,st.st_mtime_ns)))
                if not key:
                    item=cv.analyze(p);key=item['info']['id'];self.inputs[key]=item;cached[(p,item['stamp'])]=key
                good.append(self.inputs[key]['info'])
            except Exception as e:bad.append(dict(name=p.name,error=friendly(e)))
            if len(paths)>2:self.emit(dict(studio='scan',count=i+1,total=len(paths)))
        return dict(good=good,bad=bad)
    def remember(self,key,path):
        # One path per active queue row, plus the last cover export.
        old=self.last_result.get(key)
        if old:self.results.pop(old,None)
        result=uid()
        self.results[result]=path;self.last_result[key]=result
        return result
    def run(self,d):
        must(not self.running,'当前有一批文件正在转换。')
        dest=self.destinations.get(d.get('folder'))
        must(dest and dest.is_dir(),'请重新选择输出目录。')
        items=d['items']
        must(items and all(x['key'] in self.inputs for x in items),'请重新添加要转换的文件。')
        must(len(items)<=2000 and len({x['key'] for x in items})==len(items),'队列包含重复任务。')
        self.stop.clear()
        batch=d['job']
        def send(**kw):self.emit(dict(studio='convert',job=batch,**kw))
        def process_queue():
            ok=0;failed=0
            try:
                for x in items:
                    if self.stop.is_set():break
                    key=x['key'];source=self.inputs[key]
                    def progress(f,note):send(key=key,status='running',ratio=f,note=note)
                    progress(0,'准备中')
                    try:
                        data=cv.convert(source,dest,x['options'],progress,self.stop)
                    except cv.Cancelled:break
                    except Exception as e:
                        diagnostics.failure('convert',e)
                        failed+=1;send(key=key,status='error',ratio=0,note=friendly(e));continue
                    result=self.remember(key,Path(data['path']));ok+=1
                    send(key=key,status='done',ratio=1,result=result,**data)
            finally:send(status='end',ok=ok,failed=failed,canceled=len(items)-ok-failed)
        self.worker=threading.Thread(target=process_queue,daemon=True)
        self.worker.start()
        return True
    def add_art(self,paths,names):
        good=[];bad=[]
        used=0
        for i,p in enumerate(paths):
            try:
                raw,reduced=prep_art(Path(p))
                must(used+len(raw)<=192*1024**2,'本批图层图片过大，请缩小图片后添加。')
                k=uid();pic=art_info(k,raw)
                used+=len(raw)
                self.art[k]=raw
                good.append(dict(**pic,name=names[i],reduced=reduced))
            except Exception as e:bad.append(dict(name=names[i],error=friendly(e)))
        return dict(good=good,bad=bad)
    def write_project(self,p,d):
        must(p.suffix.lower()=='.lccover','请以 .lccover 保存封面工程。')
        layout=clean_project(d['layout'])
        must(sum(len(self.art[k]) for k in project_assets(layout))<=192*1024**2,'封面工程图片超过 192 MB，请缩小图片后保存。')
        def write(tmp):
            with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_STORED) as z:
                z.writestr('cover.json',json.dumps(dict(version=1,layout=layout),ensure_ascii=False).encode('utf8'))
                for k in project_assets(layout):z.writestr('art/'+k,self.art[k])
        replace_checked(p,write)
        return str(p)
    def read_project(self,p):
        with zipfile.ZipFile(p) as z:
            must(len(z.infolist())<=11 and z.getinfo('cover.json').file_size<=1000000,'封面工程不完整。')
            must(len(z.namelist())==len(set(z.namelist())) and sum(i.file_size for i in z.infolist())<=193*1024**2,'工程文件重复或图片数据过大。')
            doc=json.loads(z.read('cover.json'));must(doc.get('version')==1,'不支持该版本的封面工程。')
            layout=clean_project(doc['layout'])
            must(set(z.namelist())=={'cover.json',*('art/'+k for k in project_assets(layout))},'工程的图片与图层引用不符。')
            loaded={};links={};pics=[]
            for key in project_assets(layout):
                fn='art/'+key
                must(z.getinfo(fn).file_size<=68*1024**2,'图层资源过大。')
                raw=z.read(fn);k=uid()
                pics.append(art_info(k,raw));links[key]=k;loaded[k]=raw
            for x in layout['items']:
                if x['kind']=='image':x['asset']=links[x['asset']]
            self.art.update(loaded)
            return dict(layout=layout,pictures=pics,name=p.stem)
    def export(self,d,p=None,lib=None):
        fmt=d['fmt']
        must(fmt in cv.OUTPUTS['image'],'请选择支持的图片格式。')
        if p:must(ext(p.name)==fmt,'请使用与所选格式一致的扩展名。')
        raw=d['png']
        must(len(raw)<146*1024**2,'画布数据过大，请适当降低分辨率。')
        w,h=checked_dimensions(d['width'],d['height'])
        with Image.open(io.BytesIO(base64.b64decode(raw,validate=True))) as img:
            must(img.format=='PNG' and img.size==(w,h),'画布尺寸校验失败。')
            img.load()
            def write(tmp):
                cv.encode_image(img,tmp,fmt,'auto',d.get('quality'))
                with Image.open(tmp) as result:
                    must(result.size==(w,h));result.verify()
            if p:
                replace_checked(p,write)
                key=self.remember('cover',p)
                return dict(path=str(p),result=key,size=p.stat().st_size)
            must(lib and lib.config,'请先打开已设置的素材库。')
            role=d.get('role')
            must(role in ('横屏封面','竖屏封面','封面','配图'))
            with tempfile.TemporaryDirectory(prefix='.cover-',dir=lib.root) as td:
                target=Path(td)/('Cover-'+now().replace(':','').replace('T','-')+'.'+fmt)
                write(target)
                selected=lib.select([target],role)
                try:
                    data=lib.save(dict(files=selected,tasks=[],groupIds=d.get('groupIds',[])),standalone=True)
                finally:
                    for f in selected:lib.pending.pop(f['token'],None)
                return dict(state=lib.state(),key=data['items'][0],added=data['added'])
    def dispatch(self,op,d,files,lib):
        if op=='toolInfo':return dict(engine=bool(cv.FFMPEG.is_file() and cv.FFPROBE.is_file()))
        if op=='toolForget':
            if not self.running:
                for key in d['keys']:
                    self.inputs.pop(key,None)
                    self.results.pop(self.last_result.pop(key,None),None)
                for key in d['results']:self.results.pop(key,None)
            return True
        if op=='toolFolder':
            folder=Path(files[0]).resolve()
            must(folder.is_dir(),'找不到输出目录。')
            if lib:
                must(not any(folder.is_relative_to(lib.root/s) for s in ('Media','Preview','媒体','预览')),'请把转换结果放在素材库的受管目录之外。')
            key=uid();self.destinations={key:folder}
            return dict(id=key,path=str(folder))
        if op=='toolStart':return self.run(d)
        if op=='toolStop':self.stop.set();return True
        if op=='toolTake':
            must(lib and lib.config,'请先打开已设置的素材库。')
            paths=[self.results.get(key) for key in dict.fromkeys(d.get('results',[]))]
            must(paths and all(p and p.is_file() and ext(p.name) in cv.OUTPUTS['video']+cv.OUTPUTS['image'] for p in paths),'视频或图片已移动，请重新选择。')
            return lib.select(paths,'素材')
        if op=='toolShow':
            if d.get('result'):
                path=self.results.get(d['result'])
                must(path and path.is_file(),'结果已移动或被删除。')
                subprocess.Popen([os.path.join(os.environ['SystemRoot'],'explorer.exe'),'/select,',str(path)])
            else:
                path=self.destinations.get(d.get('folder'))
                must(path and path.is_dir(),'输出目录已移动或被删除。')
                os.startfile(str(path))
            return True
        if op=='toolFree':
            refs=set(d['refs'])
            self.art={k:v for k,v in self.art.items() if k in refs}
            return True
        if op in ('toolAdd','toolImage'):
            names=[]
            if d.get('assets'):
                must(lib,'请先打开素材库。')
                keys=d['assets']
                must(all(k in lib.assets and not lib.assets[k].get('trashedAt') for k in keys),'素材已失效。')
                files=[lib.path(k) for k in keys];names=[lib.assets[k]['name'] for k in keys]
            elif d.get('result'):
                path=self.results.get(d['result'])
                must(path and path.is_file(),'结果已移动或被删除。')
                files=[path]
            must(files,'拖入的文件未被识别，请改用「添加文件」。')
            if op=='toolAdd':return self.add_files(files)
            room=cv.integer(d.get('room',10),1,10)
            must(len(files)<=room,f'还可添加 {room} 个图层，请减少选择数量。')
            return self.add_art(files,names or [Path(p).name for p in files])
        if op=='toolOpen':return self.read_project(Path(files[0]))
        if op in ('toolProject','toolExport'):
            p=Path(files[0]).resolve()
            if lib:must(not p.is_relative_to(lib.root),'请将封面或工程保存到素材库目录外，或选择「存入素材库」。')
            if op=='toolProject':return self.write_project(p,d)
            return self.export(d,p)
        if op=='toolStore':return self.export(d,lib=lib)
        raise ValueError('未知的创作工具。')
