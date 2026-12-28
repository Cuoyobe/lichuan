from formats import *
import studio
from zipfile import ZipFile
from PIL import ImageChops
def negative(f):
    try:f()
    except (ValueError,Cancelled,FileNotFoundError):return
    raise AssertionError('expected refusal')
def test():
    count=0
    with tempfile.TemporaryDirectory(dir=R) as work:
        folder=Path(work)
        def go(p,fmt,**opts):
            nonlocal count
            result=convert(analyze(p),folder,dict(fmt=fmt,**opts),lambda *args:None,threading.Event())
            count+=1
            print(count,Path(p).name,result['name'],result['note'],flush=True)
            return Path(result['path'])
        hevc=folder/'Test 10-bit.m4v'
        ff('-i',F/'竖屏测试.mov','-map','0:v','-map','0:a','-map','0:a','-c:v','libx265','-pix_fmt','yuv420p10le','-preset','ultrafast','-x265-params','log-level=error:pools=2','-tag:v','hvc1','-c:a','aac','-f','mp4',hevc)
        out=go(hevc,'mp4')
        assert hashes(out)==hashes(hevc) and analyze(out)['info']['audioCount']==2
        negative(lambda:go(hevc,'webm',quality='copy'))
        assert not list(folder.glob('*.webm'))
        rotated=folder/'旋转标记.mov'
        ff('-display_rotation:v:0','90','-i',F/'竖屏测试.mov','-map','0','-c','copy',rotated)
        assert analyze(rotated)['info']['width']==640
        rot=go(rotated,'mp4');assert analyze(rot)['info']['width']==640
        rt=go(rotated,'mp4',size='720',quality='high');assert analyze(rt)['info']['width']==1280
        sub=folder/'test.srt';sub.write_text('1\n00:00:00,000 --> 00:00:00,770\n测试字幕\n',encoding='utf8')
        video=folder/'带字幕视频.mkv'
        ff('-i',F/'竖屏测试.mov','-i',sub,'-map','0','-map','1','-c','copy','-c:s','srt',video)
        subbed=go(video,'mp4')
        assert analyze(subbed)['info']['subCount']==1 and hashes(video)[0]==hashes(subbed)[0]
        vp=go(video,'webm',quality='small',preset='ultrafast');assert analyze(vp)['info']['subCount']==1
        loss=go(F/'轨道测试.wav','mp3',quality='best',rate=44100,channels=2,ab=192)
        assert analyze(loss)['info']['sampleRate']=='44100' and analyze(loss)['info']['channels']==2
        op=go(F/'竖屏测试.mov','opus',rate='48000',ab='96',channels='2');assert analyze(op)['info']['codec']=='opus'
        negative(lambda:go(hevc,'mp4',quality='copy',size='480'))
        negative(lambda:go(hevc,'mp4',quality='high',size='custom',width=347,height=1200))
        negative(lambda:go(F/'主图.jpg','mp3'))
        negative(lambda:go(F/'轨道测试.wav','alac',quality='copy'))
        plain=folder/'同名测试.jpg'
        shutil.copy(F/'主图.jpg',plain);before=plain.read_bytes()
        copy=go(plain,'jpg');assert plain.read_bytes()==copy.read_bytes()==before and copy!=plain
        original=analyze(copy)
        copy.write_bytes(b'changed')
        negative(lambda:convert(original,folder,{'fmt':'png'},lambda *a:None,threading.Event()))
        stop=threading.Event();stop.set()
        negative(lambda:convert(analyze(plain),folder,{'fmt':'png'},lambda *a:None,stop))
        assert not list(folder.glob('.LiChuan*'))
        rotin=folder/'EXIF-6.jpeg'
        ex=Image.Exif();ex[274]=6
        with Image.open(plain) as src:src.save(rotin,exif=ex)
        oriented=go(rotin,'png')
        with Image.open(oriented) as im:assert im.size==(500,800)
        webp=go(F/'透明图层.png','webp',imageQ=82,size='custom',width=1024,height=1024)
        with Image.open(webp) as im:assert im.size==(1024,1024) and im.getpixel((220,0))[3]==0
        big=folder/'测试长边.png'
        Image.new('RGBA',(5900,455),(40,100,60,220)).save(big)
        art=studio.Studio(lambda x:None)
        data=art.add_art([big],['长边图片'])
        assert not data['bad'] and data['good'][0]['reduced'] and data['good'][0]['width']==4096
        if (F/'实况静帧.heic').is_file():
            heic=go(F/'实况静帧.heic','png')
            with Image.open(heic) as im:assert im.size==(1596,1108) and im.getpixel((50,50))[0]>245
            artinfo=art.add_art([F/'实况静帧.heic'],['HEIF']);assert len(artinfo['good'])==1
        invalid=dict(width=1234,height=1234,bg='#ffffff',transparent=False,items=[{}]*11)
        negative(lambda:studio.clean_project(invalid))
        broken=folder/'bad.lccover'
        with ZipFile(broken,'w') as z:z.writestr('cover.json',json.dumps({'version':1,'layout':invalid}))
        negative(lambda:art.read_project(broken))
        negative(lambda:studio.checked_dimensions(8192,8192))
        old=folder/'old.lccover';old.write_bytes(b'original')
        negative(lambda:art.write_project(old,{'layout':invalid}))
        assert old.read_bytes()==b'original'
        negative(lambda:studio.checked_dimensions(22.5,55))
        print('Passed advanced cases',count,flush=True)
if __name__=='__main__':test()
