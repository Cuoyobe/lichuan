from converter import *
from PIL import ImageDraw
import traceback, wave
R=Path(__file__).resolve().parent
F=R/'inputs'

def ff(*args):
    cmd=[str(FFMPEG),'-nostdin','-v','error','-hide_banner','-y',*map(str,args)]
    return subprocess.check_output(cmd,creationflags=HIDDEN)
def hashes(p):return ff('-i',p,'-map','0:v?','-map','0:a?','-c','copy','-f','streamhash','-hash','sha256','-').splitlines()
def generate():
    if not (F/'四季 · 4K.m4v').exists():
        ff('-f','lavfi','-i','testsrc2=size=3840x2160:rate=24:duration=1','-f','lavfi','-i','sine=frequency=500:duration=1:sample_rate=48000','-c:v','libx264','-preset','ultrafast','-threads','3','-pix_fmt','yuv420p','-crf','18','-c:a','aac','-f','mp4',F/'四季 · 4K.m4v')
    if not (F/'竖屏测试.mov').exists():
        ff('-f','lavfi','-i','testsrc2=size=360x640:rate=24:duration=1','-f','lavfi','-i','sine=frequency=200:duration=1','-c:v','libx264','-preset','fast','-threads','2','-pix_fmt','yuv420p','-crf','18','-c:a','pcm_s16le',F/'竖屏测试.mov')
    ff('-f','lavfi','-i','sine=frequency=323:duration=1.6:sample_rate=48000','-c:a','pcm_s24le',F/'轨道测试.wav')
    ff('-i',F/'轨道测试.wav','-c:a','libmp3lame',F/'轨道测试.mp3')
    ff('-i',F/'轨道测试.wav','-c:a','aac',F/'轨道测试.m4a')
    img=Image.new('RGBA',(800,500),(15,33,44,0)); d=ImageDraw.Draw(img)
    d.rectangle([55,44,670,280],fill=(252,207,67,214));d.ellipse([370,70,750,450],fill=(46,166,139,255));img.save(F/'透明图层.png')
    (F/'坏文件.mp4').write_bytes(b'invalid')
    m=Image.new('RGB',(800,500),'#e7c8a8')
    ImageDraw.Draw(m).ellipse([100,80,400,380],fill='#183b41')
    m.save(F/'主图.jpg')
    print('samples ready')
def tests():
    generate()
    checks=0
    allissues=[]
    with tempfile.TemporaryDirectory(dir=R) as tmp:
        folder=Path(tmp)
        def test(name,fmt,**opts):
            nonlocal checks
            o={'fmt':fmt,**opts}
            item=analyze(F/name)
            result=convert(item,folder,o,lambda *args:None,threading.Event())
            path=Path(result['path'])
            print(name,fmt,' > ',result['note'],path.name,flush=True)
            assert path.is_file() and path.parent==folder
            checks+=1
            return path
        src=F/'四季 · 4K.m4v'
        dst=test(src.name,'mp4')
        a,b=hashes(src),hashes(dst)
        assert len([x for x in a if not x.startswith(b"#")])==2 and a==b,(a,b)
        print('MATCHING 4K encoded video and audio checksums',a[-2:])
        assert test(src.name,'mp4',quality='copy').name.endswith(' (2).mp4')
        small=test(src.name,'mp4',size='720',quality='best',crf=20,codec='libx264',fps=30,ab=160,preset='fast')
        smallinfo=analyze(small)['info']
        assert smallinfo['height']==720 and smallinfo['fps']=='30/1'
        test(src.name,'flac')
        custom=test('竖屏测试.mov','mp4',size='custom',width=800,height=480,quality='high',vb=1300,sound='mute')
        assert analyze(custom)['info']['audioCount']==0
        for f in ['mp4','mov','m4v','webm','mkv']:
            test('竖屏测试.mov',f)
        portrait=test('竖屏测试.mov','mkv',size='720',codec='libx265',preset='ultrafast',quality='medium')
        assert analyze(portrait)['info']['width']==720
        for f in OUTPUTS['audio']:
            try:
                out=test('轨道测试.wav',f)
                if f in ['flac','alac']:
                    pcm=lambda path:ff('-i',path,'-f','s24le','-')
                    assert pcm(out)==pcm(F/'轨道测试.wav')
            except Exception:traceback.print_exc();allissues.append(f)
        test('轨道测试.mp3','wav',channels='2',rate='44100')
        test('轨道测试.m4a','aac')
        for f in OUTPUTS['image']:
            img=test('透明图层.png',f)
            with Image.open(img) as im:
                if f in ('png','webp','tiff'):
                    assert im.convert('RGBA').tobytes()==Image.open(F/'透明图层.png').tobytes()
                else:assert im.getpixel((0,0))[:3]==(255,255,255)
        test('主图.jpg','png',size='custom',width=1280,height=720)
        assert not list(folder.glob('.LiChuan-convert-*'))
        assert not allissues,allissues
        print('Passed',checks,'conversions')
if __name__=='__main__':tests()
