"""Per-library publishing catalog and canonical hashtag handling."""
import datetime as dt, re, uuid, unicodedata
from urllib.parse import urlsplit
from framelog import PLATFORMS

# Defaults are configurable, not platform restrictions.
SITES = [
    ('dy','www.douyin.com','both','tall'),
    ('wx','channels.weixin.qq.com','video','tall'),
    ('xhs','www.xiaohongshu.com','both','tall'),
    ('bili','www.bilibili.com','both','wide'),
    ('bj','baijiahao.baidu.com','both','wide'),
    ('zh','www.zhihu.com','both','wide'),
    ('mp','mp.weixin.qq.com','article','wide'),
    ('toutiao','www.toutiao.com','both','wide'),
    ('wb','weibo.com','both','tall'),
    ('yt','www.youtube.com','video','wide'),
    ('x','x.com','both','wide'),
    ('tt','www.tiktok.com','both','tall'),
    ('ig','www.instagram.com','both','tall'),
    ('fb','www.facebook.com','both','wide'),
    ('li','www.linkedin.com','both','wide')
]
FOREIGN={'yt','x','tt','ig','fb','li'}
IDENT=re.compile(r'[a-f0-9]{32}')
CUSTOM=re.compile(r'custom_[a-f0-9]{32}')
TAG_SEP=re.compile(r'[\s#＃,，、;；|｜\u200b\ufeff]+')
def check(ok,message):
    if not ok:raise ValueError(message)

def text(x,limit=160):
    check(isinstance(x,str) and len(x)<=limit,'名称或内容格式不正确，请核对后再保存。')
    return x.strip()

def homepage(value,required=False):
    v=text(value,4096)
    if not v and not required:return ''
    try:
        h=urlsplit(v)
        valid=h.scheme in ('http','https') and h.hostname and not (h.username or h.password or h.port==0)
        valid=valid and not re.search(r'[\s\\\x00-\x1f<>"\x7f]',v)
    except (ValueError,UnicodeError):
        valid=False
    check(valid,'请填写完整的主页链接，以 https:// 或 http:// 开头。')
    return v

def schedule(s):
    if not s:return ''
    check(isinstance(s,str) and re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?',s),'请补全发布时间。')
    try:dt.datetime.fromisoformat(s)
    except ValueError:raise ValueError('请检查发布日期与时间。')
    return s

def unique_names(values):
    out=[]; seen=set()
    for v in values:
        k=unicodedata.normalize('NFKC',v).lower()
        if k and k not in seen:out.append(v);seen.add(k)
    return out

def parse_tags(s):
    if isinstance(s,list):s=' '.join(s)
    check(isinstance(s,str),'标签必须是文字。')
    items=unique_names(x for x in TAG_SEP.split(s) if x)
    check(all(len(t)<=4000 for t in items),'请用空格、井号或逗号分隔不同标签。')
    return items

def hashtags(s):
    return ''.join('#'+n+' ' for n in parse_tags(s))

def tag_key(v):return unicodedata.normalize('NFKC',v).lower()

def tag_bank(raw=None,works=()):
    raw=raw or {}
    tags=parse_tags(raw.get('saved',''))
    pinned=parse_tags(raw.get('pinned',''))
    current=[t for w in works for t in parse_tags(w.get('tags',''))]
    names=unique_names([*tags,*pinned,*current])
    return dict(saved=hashtags(names),pinned=hashtags(pinned))

def tag_list(bank,works):
    counts={}
    latest={}
    pins={tag_key(t) for t in parse_tags(bank.get('pinned',''))}
    for w in works:
        for t in parse_tags(w.get('tags','')):
            k=tag_key(t)
            counts[k]=counts.get(k,0)+1
            latest[k]=max(latest.get(k,''),w['updated'])
    out=[]
    for name in parse_tags(bank.get('saved','')):
        k=tag_key(name)
        out.append(dict(name=name,count=counts.get(k,0),last=latest.get(k,''),pinned=k in pins))
    out.sort(key=lambda x:(x['pinned'],x['count'],x['last']),reverse=True)
    return out

def new_account(name='',group=''):
    return dict(id=uuid.uuid4().hex,name=name,group=group,profiles={})

def suggested(works=(),summary=()):
    platforms=[]
    for p,site,kind,cover in SITES:
        platforms.append(dict(id=p,name=PLATFORMS[p],region='global' if p in FOREIGN else 'cn',
                              kind=kind,cover=cover,home='https://'+site+'/',enabled=True))
    names=unique_names([t['account'].strip() for w in works for t in w['tasks'] if t['account'].strip()])
    if '主号' in names:names.remove('主号');names.insert(0,'主号')
    accounts=[new_account(name,name) for name in names]
    if not accounts:accounts.append(new_account('','主号'))
    return dict(primary=accounts[0]['id'],accounts=accounts,platforms=platforms)

def index_config(d):
    check(isinstance(d,dict),'请先建立账号和平台索引。')
    platforms=[]; accounts=[]; ids=set(); names=set(); pids=set()
    for p in d['platforms']:
        code=p['id']; name=text(p['name'],80)
        check((code in PLATFORMS or CUSTOM.fullmatch(code)) and code not in pids,'发布平台代码不正确或重复。')
        check(name and name.casefold() not in names,'平台名称不能为空或重复。')
        names.add(name.casefold());pids.add(code)
        check(p['kind'] in ('video','article','both') and p['cover'] in ('wide','tall','all') and p['region'] in ('cn','global'),'请核对平台属性。')
        enabled=bool(p['enabled'])
        try:home=homepage(p.get('home',''),enabled)
        except ValueError as ex:raise ValueError(name+' 的主页地址无效。请填写完整的 http 或 https 链接。') from ex
        platforms.append(dict(id=code,name=name,home=home,region=p['region'],kind=p['kind'],cover=p['cover'],enabled=enabled))
    check(any(p['enabled'] for p in platforms),'请至少启用一个发布平台。')
    check(set(PLATFORMS)<=pids,'内置平台可以停用，请保留它们的代码。')
    names=set()
    for a in d['accounts']:
        aid=a['id']; name=text(a['name'],160);group=text(a.get('group',''),160)
        check(IDENT.fullmatch(aid) and aid not in ids,'账号编号重复。')
        check(name and name.casefold() not in names,'请填写账号名称，不同账号的名称不能重复。')
        ids.add(aid);names.add(name.casefold())
        profiles={}
        for p,entry in a.get('profiles',{}).items():
            check(p in pids,'账号中有未登记的平台。')
            nick=text(entry.get('nick',''),160)
            try:home=homepage(entry.get('home',''))
            except ValueError as ex:raise ValueError(name+' 的账号主页链接无效，请核对。') from ex
            if nick or home:profiles[p]=dict(nick=nick,home=home)
        accounts.append(dict(id=aid,name=name,group=group,profiles=profiles))
    check(accounts and d['primary'] in ids,'请为素材库指定一个主号。')
    return dict(primary=d['primary'],accounts=accounts,platforms=platforms)

def display_map(config):
    result=dict(PLATFORMS)
    if config:result.update({p['id']:p['name'] for p in config['platforms']})
    return result

def task_account(config,aid,p):
    for a in config['accounts']:
        if a['id']==aid:
            nick=a['profiles'].get(p,{}).get('nick','')
            return nick or a['name'],a['group']
    raise ValueError('请选择账号索引中的有效账号。')
