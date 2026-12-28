"""Structured, offline article documents, inline CSS and Windows HTML clipboard."""
import base64, html, io, re
from pathlib import Path
from PIL import Image, ImageOps
from catalog import check, homepage

THEMES={'jade':'#087760','blue':'#245cb1','amber':'#ae511b','ink':'#283240'}
BLOCK={'p','div','section','h1','h2','h3','h4','h5','h6','li','ul','ol','blockquote','pre','figure','figcaption','table','thead','tbody','tfoot','tr','td','th','hr'}
TAGS=BLOCK|{'span','strong','b','em','i','u','s','a','br','img','small','sup','sub','code','mark'}
CSS=set('color background-color font-size font-weight font-style font-family text-align line-height text-decoration letter-spacing text-indent white-space vertical-align word-break word-spacing border border-top border-bottom border-left border-right border-color border-width border-style border-radius margin margin-left margin-right margin-bottom margin-top padding padding-left padding-right padding-top padding-bottom max-width width min-width height display list-style-type opacity'.split())
CSS.update('border-'+side+'-'+attr for side in ['top','bottom','left','right'] for attr in ['width','color','style'])
CSS.update('border-'+px+'-'+py+'-radius' for px in ['top','bottom'] for py in ['left','right'])
VALUE=re.compile(r"""[a-zA-Z0-9\u3400-\u9fff_\-.,#%() '"\t/]+""")
MAX_PASTE=96*1024**2
def clean_styles(styles):
    check(isinstance(styles,dict),'段落格式错误。')
    out={}
    for k,v in styles.items():
        if k not in CSS or not isinstance(v,str):continue
        v=v.strip()
        if not v or len(v)>220 or not VALUE.fullmatch(v):continue
        if re.search(r'url|expression|behavior|javascript|@import|var\(|image-set|file:|//|\\',v,re.I):continue
        if k=='display' and v not in ['block','inline','inline-block','table','table-cell','list-item']:continue
        if k in ('width','height','max-width','min-width') and v.endswith('px'):
            try:
                if float(v[:-2])>900:continue
            except ValueError:continue
        out[k]=v
    return out

def clean(nodes,refs,resolve=None,depth=0):
    check(isinstance(nodes,list) and depth<55,'文章嵌套层级过多，请简化部分排版后再试。')
    result=[]
    for n in nodes:
        if isinstance(n,str):result.append(n.replace('\0',''));continue
        tag=n.get('tag')
        check(tag in TAGS,'不支持的排版元素。')
        entry=dict(tag=tag)
        style=clean_styles(n.get('style',{}))
        if style:entry['style']=style
        if tag=='img':
            ref=n['ref']
            if resolve:ref=resolve.get(ref,ref)
            check(ref in refs,'正文使用了一张未入库的图片。请重新插入该图片。')
            entry['ref']=ref
            alt=n.get('alt','')
            if alt and isinstance(alt,str):entry['alt']=alt[:240]
        elif tag not in ('br','hr'):
            if tag=='a' and n.get('href'):entry['href']=homepage(n['href'])
            entry['children']=clean(n.get('children',[]),refs,resolve,depth+1)
        result.append(entry)
    return result

def plain(nodes):
    out=[]
    for n in nodes:
        if isinstance(n,str):out.append(n)
        elif n['tag']=='br':out.append('\n')
        elif n['tag']=='img':continue
        else:
            inner=plain(n.get('children',[]))
            out.append(inner)
            if n['tag'] in BLOCK:out.append('\n')
    return ''.join(out)

def from_text(body):
    return [{'tag':'p','children':[t] if t else [{'tag':'br'}]} for t in body.splitlines()] if body else []

def styles(theme):
    c=THEMES.get(theme,THEMES['jade'])
    h={'font-size':'20px','color':c,'line-height':'1.55','font-weight':'700','margin':'24px 0 14px'}
    return {
        'p':{'margin':'0 0 16px','line-height':'1.85'},
        'div':{'line-height':'1.85'},
        'h1':{**h,'font-size':'23px'},
        'h2':{**h,'padding-left':'12px','border-left':'4px solid '+c},
        'h3':{**h,'font-size':'17px'},
        'blockquote':{'margin':'16px 0','padding':'14px 18px','background-color':'#f4f7f6','color':'#405a55','border-left':'3px solid '+c},
        'img':{'max-width':'100%','height':'auto','display':'block','margin':'14px auto'},
        'hr':{'border':'none','border-top':'1px solid '+c,'margin':'24px 0'},
        'figure':{'margin':'18px 0'},'figcaption':{'font-size':'13px','text-align':'center','color':'#757e7f'},
        'ol':{'padding-left':'24px'},'ul':{'padding-left':'24px'},
        'li':{'margin':'6px 0'},
        'a':{'color':c,'text-decoration':'underline'},
        'table':{'width':'100%'},'th':{'padding':'6px','background-color':'#f1f5f4'},
        'td':{'border':'1px solid #d9e4df','padding':'6px'},
        'pre':{'white-space':'pre-wrap','background-color':'#f1f4f4','padding':'12px','font-size':'14px'},
    }

def render(nodes,urls,theme='jade'):
    base=styles(theme)
    def single(n):
        if isinstance(n,str):return html.escape(n,quote=False)
        tag=n['tag']
        attr=''
        style={**base.get(tag,{}),**n.get('style',{})}
        if tag=='img':
            attr+=' src="'+html.escape(urls[n['ref']],quote=True)+'" alt="'+html.escape(n.get('alt',''),quote=True)+'"'
            style['max-width']='100%';style['height']='auto'
        if tag=='a' and n.get('href'):attr+=' href="'+html.escape(n['href'],quote=True)+'"'
        if style:
            value=';'.join(k+':'+v for k,v in style.items())
            attr+=' style="'+html.escape(value,quote=True)+'"'
        if tag in ('img','br','hr'):return '<'+tag+attr+'>'
        return '<'+tag+attr+'>'+''.join(single(ch) for ch in n.get('children',[]))+'</'+tag+'>'
    return '<section style="font-family:Microsoft YaHei,Arial,sans-serif;font-size:16px;line-height:1.85;color:#293a3b;letter-spacing:0.5px;word-break:break-word;text-align:left">'+''.join(single(n) for n in nodes)+'</section>'

def image_bytes(path):
    with Image.open(path) as im:
        check(im.width*im.height<=88_000_000,'图片分辨率过大，建议缩小后再复制文章。')
        if im.format in ['GIF','JPEG','PNG'] and path.stat().st_size<5*1024**2 and (im.format=='GIF' or max(im.size)<=2400):
            fmt={'JPEG':'jpeg','PNG':'png','GIF':'gif'}[im.format]
            return fmt,path.read_bytes()
        im.thumbnail((1920,2560),Image.Resampling.LANCZOS)
        im=ImageOps.exif_transpose(im)
        out=io.BytesIO()
        if im.mode in ('RGBA','LA','P') or 'transparency' in im.info:
            im.convert('RGBA').save(out,format='PNG')
            return 'png',out.getvalue()
        im.convert('RGB').save(out,format='JPEG',quality=92)
        return 'jpeg',out.getvalue()

def picture_refs(nodes):
    for n in nodes:
        if isinstance(n,str):continue
        if n['tag']=='img':yield n['ref']
        else:yield from picture_refs(n.get('children',[]))

def embedded(nodes,paths,theme='jade',limit=MAX_PASTE):
    urls={}
    size=0
    for ref in picture_refs(nodes):
        if ref not in urls:
            p=paths[ref]
            try:mime,data=image_bytes(p)
            except (OSError,ValueError) as e:raise ValueError('无法读取正文图片「'+p.name+'」，请换用可预览的图片。') from e
            urls[ref]='data:image/'+mime+';base64,'+base64.b64encode(data).decode('ascii')
        size+=len(urls[ref])
        check(not limit or size<=limit,'整篇文章的图片较大，请分段复制，或使用「导出作品」中的排版文件。')
    return render(nodes,urls,theme)

def clipboard_html(fragment):
    # Offsets count UTF-8 bytes. https://learn.microsoft.com/windows/win32/dataxchg/html-clipboard-format
    template='Version:1.0\r\nStartHTML:%010d\r\nEndHTML:%010d\r\nStartFragment:%010d\r\nEndFragment:%010d\r\n'
    prefix='<html><head><meta charset="utf-8"></head><body><!--StartFragment-->'
    tail='<!--EndFragment--></body></html>'
    a=len((template%(0,0,0,0)).encode('utf-8'))
    b=a+len(prefix.encode('utf-8'))
    c=b+len(fragment.encode('utf-8'))
    end=c+len(tail.encode('utf-8'))
    return (template%(a,end,b,c))+prefix+fragment+tail

def page_html(title,fragment):
    return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1"><title>'+html.escape(title)
            +'</title></head><body style="margin:30px auto;padding:0 22px;max-width:680px">'+fragment+'</body></html>')
