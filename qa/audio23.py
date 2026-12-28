"""Exercise 2.3's user-facing audio options and extra input decoders."""
from formats import *
def suite():
    with tempfile.TemporaryDirectory(dir=R) as scratch:
        root=Path(scratch)
        def run(src,fmt,**options):
            res=convert(analyze(src),root,dict(fmt=fmt,**options),lambda *a:None,threading.Event())
            dst=Path(res['path'])
            info=analyze(dst)['info']
            print(src.name,'->',fmt,res['note'],flush=True)
            return dst,info
        tone=F/'轨道测试.wav'
        for fmt,depth in [('wav','16'),('wav','24'),('wav','f32'),('flac','16'),('flac','24')]:
            p,i=run(tone,fmt,rate='44100',channels='2',depth=depth)
            assert i['depth']==(32 if depth=='f32' else int(depth)) and i['sampleRate']=='44100' and i['channels']==2
        for k in [64,96,128,160,192,224,256,320]:
            p,i=run(tone,'mp3',rate='44100',channels='2',ab=str(k))
            assert i['bitrate']==k and i['sampleRate']=='44100' and i['channels']==2
        for fmt in ('m4a','aac'):
            p,i=run(tone,fmt,rate='48000',channels='2',ab='128')
            assert i['audio']=='aac' and i['sampleRate']=='48000' and i['channels']==2
        before=F/'四季 · 4K.m4v'
        copy,info=run(before,'mp4',codec='libx264')
        assert hashes(copy)==hashes(before)
        first,info=run(before,'mp4',ab='128',rate='44100',channels='2',codec='libx264')
        assert hashes(first)[0]==hashes(before)[0] and info['sampleRate']=='44100' and info['channels']==2
        for ext_,codec in [('w64','pcm_s16le'),('mp2','mp2'),('wv','wavpack'),('tta','tta'),('weba','libopus')]:
            path=root/('测试.'+ext_)
            ff('-i',tone,'-c:a',codec,*( ['-f','webm'] if ext_=='weba' else []),path)
            dst,i=run(path,'wav',rate='48000',depth='16')
            assert i['kind']=='audio' and i['sampleRate']=='48000'
        for ext_,codec in [('asf','wmv2'),('3g2','h263'),('ivf','libvpx-vp9'),('nut','ffv1')]:
            path=root/('video.'+ext_)
            ff('-f','lavfi','-i','testsrc2=s=352x288:r=15:d=0.4','-an','-c:v',codec,path)
            dst,i=run(path,'mp4',codec='libx264')
            assert i['kind']=='video' and i['codec']=='h264'
        for ext_ in ('tga','ppm','pcx','jp2','qoi','dds','dib','sgi','avif'):
            p=root/('Picture.'+ext_)
            with Image.open(F/'主图.jpg') as im:im.save(p)
            dst,i=run(p,'png')
            assert (i['width'],i['height'])==(800,500)
        print('All audio controls and extra inputs verified.')
if __name__=='__main__':suite()
