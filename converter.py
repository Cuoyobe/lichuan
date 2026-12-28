"""Local file conversion. Only typed settings become command line arguments."""
import os, sys, time, subprocess, tempfile, json, threading, math, re, shutil, io, base64
from contextlib import contextmanager
from collections import deque, Counter
from pathlib import Path
from PIL import Image, ImageOps
from vault import VIDEO,PHOTO,ext,must,safe,uid

TOOLS=(Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent)/'tools'
FFMPEG=TOOLS/'ffmpeg.exe'
FFPROBE=TOOLS/'ffprobe.exe'
AUDIO=('wav mp3 aac m4a m4b flac ogg oga opus wma aif aiff alac ape ac3 dts amr caf au mka '
       'aifc eac3 ra mp2 mp1 mpa mpc weba wv w64 tta tak dsf dff mlp thd dtsma spx snd adts').split()
VIDEO_EXT=VIDEO+('vob m2v f4v mpe m2t ogv 3g2 3gp2 3gpp asf divx dv dif ivf rm rmvb m1v mjpeg mjpg '
                 'mod tod mpv ogm nut mpeg4 gxf h264 h265 hevc 264 265 av1 y4m qt amv bik dav').split()
IMAGE_EXT=PHOTO+('jpe ico apng dib tga icb vda vst pcx ppm pgm pbm pnm jp2 j2k j2c jpc jpf jpx '
                 'icns dds qoi sgi rgb rgba bw xbm xpm psd ras cur').split()
INPUTS=sorted(set(AUDIO+VIDEO_EXT+IMAGE_EXT))
OUTPUTS={'video':('mp4','mov','mkv','webm','m4v'),'image':('png','jpg','webp','tiff','bmp'),'audio':('wav','flac','alac','mp3','m4a','aac','opus','ogg')}
SIZES={'4k':(3840,2160),'2k':(2560,1440),'1080':(1920,1080),'720':(1280,720),'480':(854,480)}
HIDDEN=getattr(subprocess,'CREATE_NO_WINDOW',0)

class Cancelled(Exception):pass
class CodecError(ValueError):pass

def ensure_engine():
    must(FFMPEG.is_file() and FFPROBE.is_file(),'缺少转换引擎。请完整解压立传，并将 tools 文件夹与程序放在一起。')

def integer(x,low,high):
    try:
        if isinstance(x,bool) or (isinstance(x,float) and not x.is_integer()):raise ValueError()
        n=int(x)
        if not low<=n<=high:raise ValueError()
        return n
    except (ValueError,OverflowError,TypeError):
        raise ValueError(f'请输入 {low} 至 {high} 的整数。')

def read_metadata(path):
    ensure_engine()
    args=[str(FFPROBE),'-hide_banner','-v','error','-protocol_whitelist','file,pipe',
          '-show_entries','format=duration,format_name:stream=index,codec_type,codec_name,width,height,avg_frame_rate,sample_rate,channels,bits_per_raw_sample,bits_per_sample,pix_fmt,color_transfer,duration,sample_fmt,nb_frames,bit_rate:stream_side_data=rotation:stream_disposition=attached_pic',
          '-of','json',str(path)]
    try:
        res=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=40,creationflags=HIDDEN)
    except subprocess.TimeoutExpired:raise ValueError('读取媒体信息超时。请检查文件或磁盘。')
    if res.returncode:raise ValueError('无法识别媒体，文件可能不完整、受保护或不受支持。')
    try:return json.loads(res.stdout)
    except Exception:raise ValueError('暂时无法读取媒体参数。')

@contextmanager
def image_source(path):
    """Pillow reads the usual still formats. FFmpeg also decodes a HEIF primary image."""
    p=Path(path)
    if ext(p.name) not in ('heic','heif'):
        with Image.open(p) as im:yield im
        return
    streams=read_metadata(p).get('streams',[])
    tracks=[s for s in streams if s.get('codec_type')=='video']
    must(tracks and all(str(s.get('nb_frames',1))=='1' for s in tracks),'仅支持静态 HEIF 照片。')
    must(sum(int(s.get('width') or 0)*int(s.get('height') or 0) for s in tracks)<=88000000,'HEIF 照片过大，请先缩小。')
    cmd=[str(FFMPEG),'-hide_banner','-nostdin','-loglevel','error','-protocol_whitelist','file,pipe','-i',str(p),
         '-frames:v','1','-an','-sn','-f','image2pipe','-vcodec','png','pipe:1']
    try:
        proc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=60,creationflags=HIDDEN)
    except subprocess.TimeoutExpired:raise ValueError('HEIF 照片读取超时。')
    must(proc.returncode==0 and proc.stdout,'无法解析这张 HEIF 照片的主图。')
    with Image.open(io.BytesIO(proc.stdout)) as im:yield im

def frame_count(im):
    # PSD's initial image is the merged preview. Pillow reports individual layers as frames.
    return 1 if im.format=='PSD' else int(getattr(im,'n_frames',1))

def thumbnail_uri(im):
    im.thumbnail((128,128),Image.Resampling.LANCZOS)
    thumb=ImageOps.exif_transpose(im).convert('RGBA')
    out=io.BytesIO();thumb.save(out,'PNG')
    return 'data:image/png;base64,'+base64.b64encode(out.getvalue()).decode('ascii')

def analyze(path):
    p=Path(path).resolve()
    must(p.is_file() and ext(p.name) in INPUTS,'请选择本机的视频、音频或图片文件。')
    st=p.stat()
    must(st.st_size>0,'不能转换空文件。')
    item=dict(name=p.name,folder=str(p.parent),size=st.st_size,extension=ext(p.name),id=uid(),width=0,height=0,duration=0)
    if ext(p.name) in IMAGE_EXT:
        with image_source(p) as im:
            w,h=im.size
            must(w*h<=88000000,'图片过大，请选择 8800 万像素以内的图片。')
            if im.getexif().get(274) in (5,6,7,8):w,h=h,w
            item.update(kind='image',width=w,height=h,codec='HEIF' if ext(p.name) in ('heic','heif') else im.format,alpha=im.mode in ('RGBA','LA','PA') or 'transparency' in im.info,
                        frames=frame_count(im),mode=im.mode,src=thumbnail_uri(im))
        streams=[]
    else:
        data=read_metadata(p)
        streams=data.get('streams',[])
        video=[s for s in streams if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic')]
        aud=[s for s in streams if s.get('codec_type')=='audio']
        subs=[s for s in streams if s.get('codec_type')=='subtitle']
        v=video[0] if video else {}
        a=aud[0] if aud else {}
        must(video or aud,'找不到可转换的视频或音轨。')
        w,h=int(v.get('width',0)),int(v.get('height',0))
        rotation=next((s['rotation'] for s in v.get('side_data_list',[]) if 'rotation' in s),0)
        if int(rotation)%180==90:w,h=h,w
        def sec(n):
            try:
                val=float(n)
                return val if math.isfinite(val) and val>0 else 0
            except (TypeError,ValueError):return 0
        duration=sec(data.get('format',{}).get('duration')) or max((sec(x.get('duration')) for x in streams),default=0)
        item.update(kind='video' if video else 'audio',width=w,height=h,duration=round(duration,4),
                    codec=(v or a).get('codec_name','unknown'),videoCount=len(video),audioCount=len(aud),subCount=len(subs),
                    audio=a.get('codec_name',''),channels=a.get('channels',0),sampleRate=a.get('sample_rate',''),
                    bitrate=round(int(a.get('bit_rate') or 0)/1000),depth=int(a.get('bits_per_raw_sample') or a.get('bits_per_sample') or 0),
                    fps=v.get('avg_frame_rate',''),pix=v.get('pix_fmt',''),hdr=v.get('color_transfer','') in ('smpte2084','arib-std-b67'))
    return dict(info=item,path=p,stamp=(st.st_size,st.st_mtime_ns),streams=streams)

def dimensions(w,h,o,even=False):
    which=o.get('size','native')
    if which=='native':return w,h
    if which=='custom':
        x=integer(o.get('width'),16,8192);y=integer(o.get('height'),16,8192)
        if even:must(not (x%2 or y%2),'视频的自定义宽高需要是偶数。')
    else:
        must(which in SIZES,'未知的分辨率。')
        tw,th=SIZES[which]
        if h>w:tw,th=th,tw
        s=min(tw/w,th/h)
        x=max(1,round(w*s));y=max(1,round(h*s))
        if even:x=max(2,2*round(w*s/2));y=max(2,2*round(h*s/2))
    must(x*y<=34000000,'输出分辨率超过 3400 万像素。')
    return x,y

def transparent(im):
    return im.mode in ('RGBA','LA','PA') or 'transparency' in im.info
def flatten(im):
    if transparent(im):
        rgba=im.convert('RGBA')
        bg=Image.new('RGB',im.size,'white');bg.paste(rgba,mask=rgba.getchannel('A'))
        return bg
    return im.convert('RGB')

def encode_image(im,dst,fmt,quality='auto',q=None):
    must(fmt in OUTPUTS['image'])
    opts={}
    if im.info.get('icc_profile') and im.mode in ('RGB','RGBA','L') and fmt!='bmp':
        opts['icc_profile']=im.info['icc_profile']
    if fmt=='jpg':
        im=flatten(im)
        opts.update(quality=integer(q or {'auto':97,'best':98,'high':93,'medium':85,'small':74}.get(quality,97),1,100),
                    optimize=True,subsampling=0 if quality in ('auto','best','high') else 2)
    elif fmt=='webp':
        loss=quality in ('auto','lossless') and not q
        if im.mode not in ('RGB','RGBA'):im=im.convert('RGBA' if transparent(im) else 'RGB')
        opts.update(lossless=loss,quality=integer(q or {'best':97,'high':91,'medium':82,'small':72}.get(quality,93),1,100),method=4,exact=True)
    elif fmt=='bmp':
        im=flatten(im)
    elif fmt=='png':
        if im.mode not in ('1','L','LA','P','RGB','RGBA','I;16','I;16B','I'):im=im.convert('RGBA' if transparent(im) else 'RGB')
        opts.update(compress_level=6)
    elif fmt=='tiff':
        opts.update(compression='tiff_deflate')
    im.save(dst,format={'jpg':'JPEG','png':'PNG','bmp':'BMP','tiff':'TIFF','webp':'WEBP'}[fmt],**opts)

def convert_image(entry,dst,o,report,stop):
    i=entry['info'];fmt=o['fmt'];q=o.get('imageQ') or None;qual=o['quality']
    src=entry['path']
    same={'jpeg':'jpg','jpg':'jpg','tiff':'tiff'}.get(i['codec'].lower(),i['codec'].lower())==fmt
    if same and o.get('size','native')=='native' and qual=='auto' and not q:
        shutil.copyfile(src,dst);return '原文件复制 · 内容不变'
    must(i['frames']==1,'源文件有多帧或多页，已跳过以免只导出第一帧。')
    report(.12,'正在读取图片')
    with image_source(src) as inp:
        im=ImageOps.exif_transpose(inp)
        w,h=dimensions(*im.size,o)
        if stop.is_set():raise Cancelled()
        resized=im.size!=(w,h)
        if resized:
            if im.mode in ('P','1'):im=im.convert('RGBA' if transparent(im) else 'RGB')
            if o.get('size')=='custom':
                if im.mode not in ('RGB','RGBA'):im=im.convert('RGBA' if transparent(im) else 'RGB')
                im=ImageOps.pad(im,(w,h),Image.Resampling.LANCZOS,color=(0,0,0,0) if im.mode=='RGBA' and fmt not in ('jpg','bmp') else 'white')
            else:im=im.resize((w,h),Image.Resampling.LANCZOS)
        report(.58,'正在编码图片')
        lost_alpha=transparent(im) and fmt in ('jpg','bmp')
        encode_image(im,dst,fmt,qual,q)
    with Image.open(dst) as result:
        must(result.size==(w,h),'导出尺寸校验失败。')
        result.verify()
    lossy=fmt=='jpg' or (fmt=='webp' and (qual not in ('auto','lossless') or q))
    return ('HEIF 主图 · ' if i['codec']=='HEIF' else '')+('有损编码' if lossy else '无损格式')+(' · 已调整尺寸' if resized else '')+(' · 透明区域填白' if lost_alpha else '')+f' · {w} × {h}'

def sound_options(o,codec,count=None):
    args=['-c:a',codec]
    if codec=='copy':return args
    hz=o.get('rate')
    if hz:args+=['-ar',str(integer(hz,8000,192000))]
    ch=o.get('channels') or count
    if ch:args+=['-ac',str(integer(ch,1,8))]
    if codec=='libvorbis':
        # A single-channel source may not support high fixed Vorbis bitrates.
        args+=['-q:a',str({'auto':8,'best':10,'high':7,'medium':5,'small':3}.get(o['quality'],8))]
    elif codec in ('aac','libmp3lame','libopus'):
        rate=integer(o.get('ab') or {'auto':256,'best':320,'high':256,'medium':192,'small':128}.get(o['quality'],256),32,320)
        args+=['-b:a',f'{rate}k']
    if codec=='flac':
        args+=['-compression_level','7']
        if o.get('depth'):
            args+=['-sample_fmt','s16' if o['depth']=='16' else 's32','-bits_per_raw_sample',o['depth']]
    return args

def video_options(i,o,codec):
    fmt=o['fmt'];quality=o['quality'];params=['-c:v',codec]
    if codec=='copy':return params
    preset=o.get('preset') or 'fast'
    must(preset in ('ultrafast','veryfast','fast','medium','slow','slower'),'无效的编码速度。')
    crf=o.get('crf')
    if crf=='' or crf is None:
        crf={'auto':16,'best':14,'high':18,'medium':23,'small':28}[quality]+(7 if codec=='libvpx-vp9' else 0)
    crf=integer(crf,0,51)
    if codec=='libvpx-vp9':
        speed={'ultrafast':5,'veryfast':4,'fast':3,'medium':2,'slow':1,'slower':0}[preset]
        params+=['-row-mt','1','-cpu-used',str(speed)]
        if not o.get('vb'):params+=['-b:v','0']
    else:params+=['-preset',preset]
    if o.get('vb'):params+=['-b:v',str(integer(o['vb'],100,500000))+'k']
    else:params+=['-crf',str(crf)]
    if codec=='libx265':
        params+=['-x265-params','log-level=error:pools=4']
        if fmt in ('mp4','mov','m4v'):params+=['-tag:v','hvc1']
    ten=('10' in i['pix'] or '12' in i['pix'] or i['hdr'])
    even=not(i['width']%2 or i['height']%2) or o.get('size','native')!='native'
    pix=('yuv420p' if even else 'yuv444p')+('10le' if ten else '')
    params+=['-pix_fmt',pix]
    w,h=dimensions(i['width'],i['height'],o,True)
    if o.get('size','native')!='native':
        vf=f'scale={w}:{h}:flags=lanczos'
        if o.get('size')=='custom':vf+=f':force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black'
        params+=['-vf',vf+',setsar=1']
    fps=str(o.get('fps') or '')
    if fps:
        must(re.fullmatch(r'[0-9]{1,3}(?:\.\d{1,3})?',fps) and 1<=float(fps)<=240,'帧率范围为 1 至 240。')
        params+=['-r',fps]
    return params

def adjusted_audio(o):
    return any(o.get(k) for k in ('ab','rate','channels','depth'))

def audio_plan(entry,o):
    i=entry['info'];fmt=o['fmt'];mode=o['quality']
    must(i.get('audioCount'),'没有可提取的音轨。')
    a=next(x for x in entry['streams'] if x.get('codec_type')=='audio')
    bits=int(a.get('bits_per_raw_sample') or a.get('bits_per_sample') or 0)
    sample=a.get('sample_fmt','')
    pcm='pcm_f32le' if sample.startswith(('flt','dbl')) else 'pcm_s32le' if bits>24 else 'pcm_s24le' if bits>16 else 'pcm_s16le'
    depth=o.get('depth')
    if fmt=='wav' and depth:pcm={'16':'pcm_s16le','24':'pcm_s24le','f32':'pcm_f32le'}[depth]
    enc={'flac':'flac','wav':pcm,'alac':'alac','mp3':'libmp3lame','m4a':'aac','aac':'aac','opus':'libopus','ogg':'libvorbis'}[fmt]
    mux={'aac':'adts','alac':'ipod','m4a':'ipod','ogg':'ogg','opus':'opus'}.get(fmt,fmt)
    expect={'mp3':'mp3','m4a':'aac','aac':'aac','opus':'opus','ogg':'vorbis','flac':'flac','alac':'alac'}
    base=['-map','0:a:0','-vn','-sn','-dn']
    if mode in ('copy','auto') and not adjusted_audio(o) and (a['codec_name']==expect.get(fmt) or (fmt=='wav' and a['codec_name'].startswith('pcm_'))):
        yield base+['-c:a','copy','-f',mux],'原音轨直拷'
    if mode=='copy':return
    c=2 if not o.get('channels') and i.get('channels',0)>2 and fmt=='mp3' else None
    text='无损编码' if fmt in ('flac','alac','wav') else '有损编码'
    if fmt in ('alac','flac') and (bits>24 or sample.startswith(('flt','dbl'))):text='无损格式 · 样本精度可能变化'
    if fmt=='wav' and sample.startswith('dbl') and not depth:text='无损格式 · 64 位转 32 位浮点'
    if depth or o.get('channels') or o.get('rate') or c:text=fmt.upper()
    yield base+sound_options(o,enc,c)+['-f',mux],text+(' · 第一条音轨' if i.get('audioCount',0)>1 else '')

def video_plan(entry,o):
    i=entry['info'];fmt=o['fmt'];mode=o['quality']
    must(i['kind']=='video','该文件没有视频轨。')
    mux={'m4v':'mp4','mp4':'mp4','mov':'mov','mkv':'matroska','webm':'webm'}[fmt]
    container=(['-movflags','+faststart'] if fmt in ('mp4','m4v','mov') else [])+['-f',mux]
    mute=o.get('sound')=='mute';audio=i['audioCount'] and not mute
    requested={'libx264':'h264','libx265':'hevc','libvpx-vp9':'vp9','auto':None}.get(o.get('codec','auto'))
    canCopy=(mode in ('auto','copy') and o.get('size','native')=='native' and not o.get('fps')
             and (not requested or (i['videoCount']==1 and i['codec']==requested))
             and o.get('crf') in (None,'') and not o.get('vb') and o.get('preset','fast')=='fast')
    trySound=not adjusted_audio(o) and o.get('sound','auto')=='auto'
    if canCopy and trySound:
        yield ['-map','0','-c','copy']+container,'无损换封装 · 全部流直拷'
    if mode=='copy':return
    must(i['videoCount']==1,'多视频轨文件仅支持完整换封装，请选择能容纳原始轨道的容器。')
    default='libvpx-vp9' if fmt=='webm' else ('libx265' if i['hdr'] or '10' in i['pix'] else 'libx264')
    encoder=o.get('codec','auto')
    if encoder=='auto':encoder=default
    must(encoder in (('libvpx-vp9',) if fmt=='webm' else ('libx264','libx265')),'当前编码器不适用于所选格式。')
    ac='libopus' if fmt=='webm' else 'aac'
    vindex=next(x['index'] for x in entry['streams'] if x.get('codec_type')=='video' and not x.get('disposition',{}).get('attached_pic'))
    selection=['-map',f'0:{vindex}']+(['-map','0:a?'] if audio else ['-an'])
    # Keep text subtitles when possible. Explicit copy mode never drops a track.
    subtitle=['-map','0:s?','-c:s',{'mp4':'mov_text','mov':'mov_text','m4v':'mov_text','webm':'webvtt'}.get(fmt,'copy')] if i.get('subCount') else []
    for v in (['copy',encoder] if canCopy else [encoder]):
        if v=='copy' and fmt=='webm' and i['codec'] not in ('vp8','vp9','av1'):continue
        for a in (['copy',ac] if trySound else [ac]) if audio else [None]:
            if a=='copy' and fmt=='webm' and i['audio'] not in ('opus','vorbis'):continue
            extra=sound_options(o,a) if a else []
            label='视频直拷' if v=='copy' else {'libx264':'H.264','libx265':'H.265','libvpx-vp9':'VP9'}[v]+' 重编码'
            if a:label+=' · '+('原音轨' if a=='copy' else ('Opus' if a=='libopus' else 'AAC')+' 重编码')
            elif mute:label+=' · 静音'
            if subtitle:label+=' · 字幕随容器转换'
            yield selection+video_options(i,o,v)+extra+subtitle+container,label

STALL_TIMEOUT=600
def execute(entry,args,dst,report,stop):
    path=entry['path'];dur=entry['info']['duration']
    cmd=[str(FFMPEG),'-hide_banner','-nostdin','-loglevel','error','-nostats','-stats_period','0.3','-progress','pipe:1',
         '-n','-xerror','-protocol_whitelist','file,pipe','-i',str(path),'-map_metadata','0','-max_muxing_queue_size','4096',*args,str(dst)]
    errors=deque(maxlen=8)
    last_progress=time.monotonic()
    previous={}
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,creationflags=HIDDEN) as proc:
        def reader():
            nonlocal last_progress
            for raw in iter(lambda:proc.stdout.readline(65536),b''):
                part=raw.decode('utf-8','replace').strip()
                key,_,value=part.partition('=')
                if key in ('frame','out_time_us','total_size') and value!=previous.get(key):
                    previous[key]=value
                    last_progress=time.monotonic()
                if part.startswith('out_time_us=') and dur:
                    try:report(min(.985,max(0,int(part.split('=',1)[1])*1e-6/dur)))
                    except ValueError:pass
                elif part and not re.match(r'^\w+=',part):errors.append(part[:300])
        thread=threading.Thread(target=reader,daemon=True)
        thread.start()
        try:
            while proc.poll() is None:
                if time.monotonic()-last_progress>STALL_TIMEOUT:
                    proc.kill()
                    raise TimeoutError('转换长时间没有进展，已停止当前文件，请检查源文件和输出磁盘。')
                if stop.wait(.09):
                    if proc.poll() is None:proc.kill()
                    break
        finally:
            proc.wait();thread.join(4)
        if stop.is_set():raise Cancelled()
        if proc.returncode:
            detail=' '.join(errors)
            if any(t in detail.lower() for t in ('no space left','disk full','not enough space')):raise ValueError('输出磁盘空间不足。')
            if 'Permission denied' in detail:raise ValueError('文件正被占用或无写入权限。')
            raise CodecError(detail or '格式不兼容，或源文件不完整。')

def encode_av(entry,dst,o,report,stop):
    s=entry['info']
    audio=o['fmt'] in OUTPUTS['audio']
    plans=audio_plan(entry,o) if audio else video_plan(entry,o)
    last='编码与目标格式不兼容。'
    for args,title in plans:
        if stop.is_set():raise Cancelled()
        if dst.exists():dst.unlink()
        report(0,title)
        try:execute(entry,args,dst,lambda f:report(f,title),stop)
        except CodecError as ex:last=str(ex);continue
        if stop.is_set():raise Cancelled()
        result=analyze(dst);out=result['info']
        if not audio:
            w,h=dimensions(s['width'],s['height'],o,True)
            must(out['kind']=='video' and (out['width'],out['height'])==(w,h),'成片尺寸未通过校验。')
            must(o.get('sound')=='mute' or out['audioCount']==s['audioCount'],'输出音轨数与源文件不一致。')
            must(out['subCount']>=s['subCount'],'输出文件缺少字幕流。')
            if '-c' in args and 'copy' in args:
                tracks=lambda e:Counter((x.get('codec_type'),x.get('codec_name')) for x in e['streams'])
                if tracks(result)!=tracks(entry):
                    last='封装后存在丢失或变化的流。';continue
            elif len(entry['streams'])>s['videoCount']+s['audioCount']+s['subCount']:
                title+=' · 可能省略辅助轨道'
            tag={'h264':'H.264','hevc':'H.265','vp9':'VP9'}.get(out['codec'],out['codec'].upper())
            if tag not in title:title+=' · '+tag
            title+=f' · {w} × {h}'
        else:
            must(out['kind']=='audio','音频输出校验失败。')
            if o.get('depth'):
                expect=32 if o['depth']=='f32' else int(o['depth'])
                must(out['depth']==expect and (expect!=32 or out['codec']=='pcm_f32le'),'输出位深校验失败。')
            detail=[]
            if o['fmt'] in ('wav','flac') and out['depth']:
                detail.append('32 bit 浮点' if out['codec']=='pcm_f32le' else str(out['depth'])+' bit')
            elif out.get('bitrate'):detail.append(str(out['bitrate'])+' kbps')
            if out['sampleRate']:detail.append(f"{int(out['sampleRate'])/1000:g} kHz")
            if out['channels'] in (1,2):detail.append('单声道' if out['channels']==1 else '立体声')
            if detail:title+=' · '+' · '.join(detail)
        if out.get('audioCount'):
            if o.get('rate') and out.get('audio')!='opus':must(int(out['sampleRate'])==int(o['rate']),'输出采样率校验失败。')
            if o.get('channels'):must(out['channels']==int(o['channels']),'输出声道数校验失败。')
        expected=s['duration']
        if audio and (s['kind']=='video' or s.get('audioCount',0)>1):
            selected=next(t for t in entry['streams'] if t.get('codec_type')=='audio')
            try:expected=float(selected.get('duration') or 0)
            except (TypeError,ValueError):expected=0
        if expected>2 and out['duration']:
            must(out['duration']>=expected*.97-0.4,'检测到输出时长异常，未保存不完整的文件。')
        return title
    if o['quality']=='copy':raise ValueError('无法完整直拷，请换用兼容容器或选择「智能保真」。')
    raise ValueError('转换失败，请核对源文件和编码设置。 '+last[:260])

def finish_file(src,folder,base,extension):
    # Same-volume rename is atomic on Windows and refuses to replace an existing destination.
    for n in range(1,100000):
        dst=folder/(base+('' if n==1 else f' ({n})')+'.'+extension)
        if dst.exists():continue
        try:src.rename(dst)
        except FileExistsError:continue
        return dst
    raise ValueError('同名文件太多，请更换输出目录。')

def convert(entry,folder,options,report,stop):
    s=entry['info'];src=entry['path'];o=dict(options)
    o.setdefault('quality','auto')
    must(o['quality'] in ('auto','copy','high','best','small','medium','lossless'),'请选择有效的质量预设。')
    fmt=o['fmt']
    must(fmt in OUTPUTS[s['kind']] or (s['kind']=='video' and fmt in OUTPUTS['audio']),'输入与输出类型不兼容。')
    if o.get('depth'):
        o['depth']=str(o['depth'])
        must((fmt=='wav' and o['depth'] in ('16','24','f32')) or (fmt=='flac' and o['depth'] in ('16','24')),'所选格式不支持该位深。')
    if o.get('ab') and fmt in ('flac','alac','wav'):raise ValueError('无损格式请调整位深与采样率。')
    if o.get('codec'):must(o['codec'] in ('auto','libx264','libx265','libvpx-vp9'),'未知的视频编码。')
    if s['kind']!='image':must(o['quality']!='lossless')
    else:must(o['quality']!='copy')
    if o['quality']=='copy':must(o.get('size','native')=='native' and not adjusted_audio(o) and not o.get('fps') and not o.get('vb') and o.get('sound','auto')=='auto' and o.get('codec','auto')=='auto' and o.get('crf') in ('',None),'直拷时不能修改编码或分辨率。')
    st=src.stat()
    must((st.st_size,st.st_mtime_ns)==entry['stamp'],'文件已变化，请从列表移除后重新添加。')
    if stop.is_set():raise Cancelled()
    suffix='m4a' if fmt=='alac' else fmt
    # Keep all partial files outside the final filename and remove them on error or cancellation.
    with tempfile.TemporaryDirectory(prefix='.LiChuan-convert-',dir=folder) as tmp:
        result=Path(tmp)/('out.'+suffix)
        fn=convert_image if s['kind']=='image' else encode_av
        note=fn(entry,result,o,report,stop)
        if stop.is_set():raise Cancelled()
        st=src.stat()
        must((st.st_size,st.st_mtime_ns)==entry['stamp'],'转换期间源文件已变化，请重新添加。')
        must(result.is_file() and result.stat().st_size>0,'未生成有效的输出文件。')
        target=finish_file(result,folder,safe(src.stem,116),suffix)
    return dict(name=target.name,path=str(target),size=target.stat().st_size,note=note)
