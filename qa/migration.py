"""Create and verify a small library and a full ZIP without using any personal data."""
from pathlib import Path
import sys, tempfile, json, hashlib, zipfile, os
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
from vault import Library, create, restore

def snapshot(v):
    state = v.state()
    keys = ('assets', 'works', 'config', 'platforms', 'tagList', 'summary', 'snapshots')
    result = {k: state[k] for k in keys}
    assert not v.verify()
    for h in v.assets:
        assert hashlib.sha256(v.path(h).read_bytes()).hexdigest() == h
    return result

def create_fixture(tmp):
    new = tmp / '新设备'
    old = tmp / '旧设备'
    old.mkdir()
    new.mkdir()
    v = Library(create(old))
    try:
        config = v.state()['suggested']
        account = config['accounts'][0]
        account['name'] = '测试号'
        v.configure(config)
        v.tags('add', '未使用标签 #体验')
        v.tags('pin','体验')
        files = []
        for i in range(4):
            p = old / ('测试图片%d.png' % i)
            Image.new('RGB',(160,90),(20,60+30*i,120)).save(p)
            files.append(p)
        post = v.save(dict(kind='图文', title='换机测试', body='测试文案', tags='体验', notes='只有自己可见',
                          files=v.select(files[:1],'封面'), tasks=[dict(p='mp',accountId=account['id'],account='测试号',group='主号',when='2027-03-01T09:10')]))
        v.change(post['id'],v.get(post['id'])['tasks'][0]['uid'])
        v.save(dict(files=v.select(files[1:],'素材'),tasks=[]),standalone=True)
        keys = list(v.assets)
        v.media_update('plan',keys[-2:-1])
        v.media_update('trash',keys[-1:])
        original = snapshot(v)
        output = tmp / '整库备份.zip'
        v.export(output)
        assert zipfile.ZipFile(output).testzip() is None
        (tmp/'snapshot.json').write_text(json.dumps(original,ensure_ascii=False),'utf-8')
    finally:
        v.close()
    root = restore(output,new)
    assert (root/'LiChuan.sqlite3').exists()
    with zipfile.ZipFile(output) as src, zipfile.ZipFile(tmp/'故障样本.zip','x') as dest:
        for n in src.namelist():
            raw = src.read(n)
            if n.endswith('.png'): raw = b'X' + raw[1:]
            dest.writestr(n,raw)
    try: restore(tmp/'故障样本.zip',new)
    except ValueError: pass
    else: raise AssertionError('An invalid backup was accepted')
    assert list(new.iterdir()) == [root]
    return root

def check_fixture(tmp):
    original = json.loads((tmp/'snapshot.json').read_text('utf-8'))
    assert len(original['assets']) == 4 and original['works'][0]['tasks'][0]['done']
    for machine in ['新设备','旧设备']:
        v = Library(tmp/machine/'LiChuan_Library')
        try:
            assert snapshot(v) == original
        finally:
            v.close()
    assert zipfile.ZipFile(tmp/'整库备份.zip').testzip() is None
    print('PASS: both libraries, account, tags, original media, pending, unused, recycle bin, posted state and ZIP')

if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as base:
        create_fixture(Path(base))
        check_fixture(Path(base))
