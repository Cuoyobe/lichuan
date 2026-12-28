"""Read FrameLog XLSX files offline. Only cell text & cached values are read."""
import datetime as dt
import posixpath, re, zipfile, math, json, hashlib
from collections import defaultdict
from defusedxml import ElementTree as ET

PLATFORMS=dict(dy='抖音',wx='视频号',xhs='小红书',bili='B站',bj='百家号',zh='知乎',mp='公众号',toutiao='今日头条',wb='微博',yt='YouTube',x='X',tt='TikTok',ig='Instagram',fb='Facebook',li='LinkedIn')
ALIASES={v.casefold():k for k,v in PLATFORMS.items()}
ALIASES.update({'x（推特）':'x','twitter':'x','linkedin（领英）':'li','领英':'li','微信视频号':'wx','微信公众号':'mp','哔哩哔哩':'bili','百度号':'bj','bilibili':'bili'})
METRICS=['浏览量','点赞','评论','收藏','分享','转发','弹幕','投币','赞同']
ACC=['粉丝数','账号累计播放']
NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RID='{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'

def sid(*args):
    return hashlib.sha256(json.dumps(args,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def timestamp(text):
    try:
        num=float(text)
        if not 10000<num<120000: return ''
        t=dt.datetime(1899,12,30)+dt.timedelta(milliseconds=round(num*86400000))
    except (ValueError,TypeError,OverflowError):
        try: t=dt.datetime.fromisoformat(str(text).strip().replace('/','-').replace('Z','+00:00')).replace(tzinfo=None)
        except ValueError: return ''
    return t.isoformat(' ',timespec='milliseconds')

def number(s):
    if s is None or not str(s).strip():return None
    try:
        x=float(str(s).replace(',','').strip())
        if math.isfinite(x) and 0<=x<1e17:return int(x) if x.is_integer() else x
    except (TypeError,ValueError):pass

def xlsx(z):
    if len(z.infolist())>5000 or sum(i.file_size for i in z.infolist())>512*1024**2:
        raise ValueError('工作簿过大，请在立记中按分组导出。')
    if len(z.namelist())!=len(set(z.namelist())) or any(z.getinfo(k).file_size>8*1024**2 for k in ('xl/_rels/workbook.xml.rels','xl/workbook.xml')):
        raise ValueError('工作簿结构异常，建议从立记重新导出。')
    rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    targets={x.get('Id'):posixpath.normpath(posixpath.join('xl',x.get('Target',''))).lstrip('/') for x in rel if x.get('TargetMode')!='External'}
    book=ET.fromstring(z.read('xl/workbook.xml'))
    sheets={s.get('name'):targets.get(s.get(RID)) for s in book.iter(NS+'sheet')}
    strings=[]
    if 'xl/sharedStrings.xml' in z.namelist():
        for _,s in ET.iterparse(z.open('xl/sharedStrings.xml')):
            if s.tag==NS+'si':
                strings.append(''.join(t.text or '' for t in s.iter(NS+'t')))
                s.clear()
    def rows(name):
        if name not in sheets:return
        header={}
        with z.open(sheets[name]) as fp:
            for _,r in ET.iterparse(fp):
                if r.tag!=NS+'row':continue
                if len(r)>16384:raise ValueError('工作表列数异常，请重新导出。')
                line={}
                for i,c in enumerate(r.iter(NS+'c')):
                    col=re.sub(r'\d','',c.get('r','')) or str(i)
                    v=c.findtext(NS+'v','')
                    if c.get('t')=='inlineStr':v=''.join(t.text or '' for t in c.iter(NS+'t'))
                    if c.get('t')=='s':v=strings[int(v)]
                    if v is not None and str(v).strip():line[col]=str(v).strip()
                r.clear()
                if not header:
                    header={k:re.sub(r'\s+','',v) for k,v in line.items()}
                    if any('（示例）' in s for s in header.values()):
                        raise ValueError('这是示例报表。请在立记中切回实际数据后重新导出。')
                elif line:
                    yield {header[k]:v for k,v in line.items() if k in header}
    return sheets,rows

def parse(path):
    with zipfile.ZipFile(path) as z:
        sheets,rows=xlsx(z)
        tab=next((t for t in ['规范明细','全部采集','最新数据','账号历史'] if t in sheets),None)
        if not tab:raise ValueError('没找到立记的明细工作表，请选择立记导出的 .xlsx 文件。')
        flat=tab=='规范明细'
        items=[]
        omit=0
        for r in rows(tab):
            if r.get('是否示例')=='是' or r.get('是否排除')=='是':
                omit+=1
                continue
            acct=tab=='账号历史' or r.get('记录类别')=='账号'
            p=r.get('平台代码','').lower()
            if p not in PLATFORMS:p=ALIASES.get(r.get('平台','').casefold(),'')
            group=r.get('分组') or r.get('账号/分组') or '未分组'
            remote='' if acct else r.get('作品ID','')
            at=timestamp(r.get('采集时间') or r.get('最近采集'))
            if not p or not at or (not acct and not remote) or (flat and r.get('记录类别') not in ('账号','作品')):
                omit+=1
                continue
            name=(r.get('账号名称') or r.get('账号') or group) if acct else (r.get('作品原标题') or r.get('作品标题') or remote)
            source='账号主页' if acct else r.get('来源','公开')
            kind=r.get('内容类型') or ('图文' if p in ['mp','toutiao','li'] or ('阅读' in r and '播放' not in r) else '视频')
            data={m:number(r.get(m)) for m in (ACC if acct else METRICS)}
            if not flat:
                if acct:data['粉丝数']=number(r.get('粉丝总数'))
                else:
                    keys=['阅读','播放'] if kind=='图文' else ['播放','阅读']
                    data['浏览量']=next((number(r[k]) for k in keys if k in r and number(r[k]) is not None),None)
                    if '红心' in r:data['点赞']=(data['点赞'] or 0)+(number(r.get('红心')) or 0)
                    if p=='wb' and r.get('入口')=='列表' and data['转发'] is None:
                        data['转发'],data['分享']=data['分享'],None
            data={k:v for k,v in data.items() if v is not None}
            approx=r.get('约数指标','')
            approx+=','.join(k[:-2] for k,v in r.items() if k.endswith('原文') and re.search(r'[万亿千KkMm]',v))
            key=sid(acct,group,p,remote)
            items.append(dict(id=sid(key,source,at),key=key,at=at,account=acct,group=group,p=p,remote=remote,
                       source=source,name=name,series=r.get('共同作品名',''),kind=kind,lang=r.get('内容语言',''),
                       link=r.get('作品或账号链接') or r.get('作品或列表链接',''),published=r.get('发布时间',''),
                       data=data,approx=approx,flat=flat))
        if not items:
            raise ValueError('没有可导入的采集记录。已排除和示例数据不会入库。请使用包含真实作品明细的导出。')
        return tab,items,omit

def summarize(items):
    bykey=defaultdict(list)
    for r in items:bykey[r['key']].append(r)
    result=[]
    for key,g in bykey.items():
        g.sort(key=lambda x:(x['source']=='后台',x['at']),reverse=True)
        head=g[0]
        d={**head,'at':max(x['at'] for x in g),'count':len(g),'data':{},'approx':False}
        for r in g:
            if r['approx']:d['approx']=True
            if not d['series'] and r['series']:d['series']=r['series']
            for m,v in r['data'].items():
                if v is not None:d['data'].setdefault(m,v)
        result.append(d)
    return sorted(result,key=lambda s:s['at'],reverse=True)
