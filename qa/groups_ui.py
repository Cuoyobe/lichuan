"""Windows-only regression tests. The harness drives our own WebView2 form in a temporary profile.

Run once normally and once with --small. Use --drop separately to test the
native file bridge. Only generated pictures and video enter the test library.
"""
import json, sys, subprocess, time, tempfile, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image
import converter, lichuan as app, vault


def sample_files(root):
    def picture(name, color):
        path = root / (name+'.png')
        Image.new('RGB', (96, 70), color).save(path)
        return path

    def video(name, color):
        path = root / (name+'.mp4')
        subprocess.run([str(converter.FFMPEG), '-hide_banner', '-nostdin', '-loglevel', 'error',
                        '-f', 'lavfi', '-i', f'color=c={color}:size=192x108:duration=0.4',
                        '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(path)],
                       check=True, timeout=30, creationflags=converter.HIDDEN)
        return path

    return {'视频': [video('视频一', 'red')], '横屏封面': [picture('横屏', 'teal')],
            '竖屏封面': [picture('竖屏', 'blue')], '封面': [picture('北岸封面', 'gold')],
            '素材': [video('视频二', 'blue'), picture('配图1', 'pink'), picture('配图2', 'red')]}


def inputs(self, op, data):
    if op == 'choose':
        return [str(p) for p in files[data['role']]]
    if op == 'export':
        return [str(root/'library.zip')]
    if op == 'restore':
        return [str(root/'library.zip'), str(root)]
    return None


class Test:
    def __init__(self):
        self.job = None
        self.action = 'boot'
        self.script = ''
        self.events = iter(self.steps())
        self.checks = 0
        self.deadline = time.monotonic() + 155
        self.wait = 0
        self.failed = None
        self.ok = False

    def tick(self, desktop):
        if desktop.busy or not desktop.q.empty():
            return
        try:
            self.run_step(desktop)
        except Exception:
            self.failed = traceback.format_exc()
            self.job = None
            desktop.form.Close()

    def run_step(self, desktop):
        if time.monotonic() > self.deadline:
            raise TimeoutError(self.script)
        if self.job is not None:
            if not self.job.IsCompleted:
                return
            result = json.loads(str(self.job.Result))
            self.job = None
            if self.action == 'ready' and result is True:
                self.action = 'next'
            elif self.action == 'ready':
                self.wait = time.monotonic()+.08
            elif self.action == 'check':
                if result is not True:
                    raise AssertionError((self.script, result))
                self.checks += 1
                self.action = 'idle'
            elif self.action in ('js', 'setup'):
                if result != 'ok':
                    raise AssertionError((self.script, result))
                self.action = 'idle'
                self.wait = time.monotonic()+.23
        if time.monotonic() < self.wait:
            return
        core = desktop.browser.CoreWebView2
        if self.action != 'next':
            self.action = 'ready'
            self.job = core.ExecuteScriptAsync("!!(document.querySelector('#content,#studioArea') && typeof db!=='undefined' && db?.config && !mediaBusy && !pending.size)")
            return
        try:
            self.action, self.script = next(self.events)
        except StopIteration:
            self.ok = True
            self.wait = float('inf')
            desktop.form.Close()
            return
        if self.action == 'check':
            code = ("const ok=(" + self.script + "); const c=checks();"
                    "return ok===true&&!c.err.length&&!c.over.length&&!c.issue || c")
        else:
            code = self.script + ";return 'ok'"
        self.job = core.ExecuteScriptAsync("(()=>{try{" + code + "}catch(e){return String(e.stack)}})()")

    def steps(self):

        yield 'setup',"""window.failures=[];window.onerror=(m,u,l,c)=>{failures.push(m+' '+u+' '+l+' '+c)};
    window.addEventListener('unhandledrejection',e=>failures.push(String(e.reason?.stack||e.reason)));
    window.clickA=(name,value,at=document)=>{let e=[...at.querySelectorAll('button[data-a="'+name+'"]')].find(b=>value===undefined||b.dataset.v===String(value));if(!e)throw Error('missing button '+name+' '+value);e.click()};
    window.writeValue=(target,v)=>{let el=typeof target==='string'?$(target):target;if(!el)throw Error('missing field '+target);el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}));el.dispatchEvent(new Event('change',{bubbles:true}))};
    window.topmodal=()=>$$('dialog[open]').at(-1);
    window.checks=()=>({w:innerWidth,h:innerHeight,err:failures,mod:topmodal()?.id,issue:topmodal()?.innerText.includes('操作未完成')?topmodal()?.innerText:'',over:$$('#indexRows,#editor .modal-body,main,#schedule,.composeGrid').filter(e=>e.scrollWidth>e.clientWidth+3).map(e=>[e.id||e.tagName,e.clientWidth,e.scrollWidth])});true"""

def demo():
    lib=vault.Library(vault.create(root))
    try:
        cfg=lib.state()['suggested']
        cfg['accounts'][0]['name']='山川摄影'
        lib.configure(cfg)
        src=[files['视频'][0],files['横屏封面'][0],files['竖屏封面'][0],files['封面'][0],*files['素材']]
        picked=lib.select(src,'素材')
        for f,r in zip(picked,['视频','横屏封面','竖屏封面','封面','视频','配图','封面']):f['role']=r
        lib.save(dict(files=picked,tasks=[]),True)
        keys=list(lib.assets)
        lib.save(dict(kind='视频',title='山野日记',files=[dict(sha=h,name=lib.assets[h]['name'],role=lib.assets[h]['role']) for h in keys[:3]],tasks=[dict(p='dy')]))
        (root/'profile').mkdir(exist_ok=True)
        (root/'profile'/'上次打开.txt').write_text(str(lib.root),'utf-8')
    finally:lib.close()
    Image.new('RGB',(65,60),'#fdcf91').save(root/'黄昏 · 补拍.png')
    files['素材']=[root/'黄昏 · 补拍.png',root/'北岸封面.png']

class Groups(Test):
    def steps(self):
        yield next(Test.steps(self))
        yield 'js',"""nav('media');
          window.qaScope=()=>MediaGroups.current();window.clean=()=>$('#toast').hidden=true;
          window.gid=n=>db.groups.find(g=>g.name===n)?.id;
          window.grp=n=>clickA('groupSelect',n?gid(n)||n:'');
          window.gchk=n=>$('#assignRows input[value="'+gid(n)+'"]');
          window.attached=(ix,n)=>db.groupLinks[db.assets[ix].sha]?.includes(gid(n))||false;
          window.editG=n=>clickA('groupEdit',gid(n));window.collapseG=n=>clickA('groupExpand',gid(n));
          window.newG=(n,p='')=>{clickA('groupNew','');writeValue('#groupName',n);if(p)writeValue('#groupParent',gid(p));clickA('groupSave')};
          window.key=i=>db.assets[i].sha;window.pickKey=i=>clickA('stockPick',key(i));window.cardIx=i=>cardKey(key(i));
          window.gds=()=>$('.groupRow.on .groupName').dataset.v;
          window.gOK=()=>!$$('#mediaArea,main,.stockTabs,.stockFilters,.stockFoot,#groupPanel,#groupScroll,.modal-body,.modal-foot,.groupRow').some(e=>e.scrollWidth>e.clientWidth+2);
          window.unfold=()=>{if(!$('#mediaArea').classList.contains('groupsOpen'))$('.showGroups').click()};
          window.dragInto=(ix,n)=>{const item=cardIx(ix),target=$('.groupRow[data-group="'+gid(n)+'"] .groupName');let dataTransfer=new DataTransfer();for(const [node,type] of [[item,'dragstart'],[target,'dragover'],[target,'drop'],[item,'dragend']])node.dispatchEvent(new DragEvent(type,{bubbles:true,cancelable:true,dataTransfer}))};
          window.ks=(el,key)=>el.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,cancelable:true}));
          window.checkCards=()=>$$('.stockItem').length;window.gc=(n)=>$$('.groupRow').find(e=>e.dataset.group===gid(n));"""
        yield 'check',"db.assets.length===7&&db.groups.length===0&&checkCards()===7&&gOK()&&$$('.stockFilters select').length===1"
        yield 'js',"unfold();clickA('groupNew','');writeValue('#groupName','   ');clickA('groupSave')"
        yield 'check',"$('.groupError').textContent.length>0&&db.groups.length===0&&gOK()"
        yield 'js',"writeValue('#groupName','山野日记');clickA('groupSave')"
        yield 'check',"qaScope()===gid('山野日记')&&checkCards()===0&&!!$('[data-a=groupCollect]')&&gOK()"
        yield 'js',"clickA('groupCollect');$('#collectList [data-collect=\"'+key(0)+'\"]').click();$('#collectSave').click()"
        yield 'check',"checkCards()===1&&attached(0,'山野日记')&&gOK()"
        yield 'js',"unfold();editG('山野日记');clickA('groupChild');writeValue('#groupName','横竖封面');clickA('groupSave')"
        yield 'check',"db.groups[1].parent===gid('山野日记')&&qaScope()===gid('横竖封面')&&gOK()"
        yield 'js',"unfold();newG('拍摄花絮','山野日记')"
        yield 'js',"unfold();newG('常用封面')"
        yield 'js',"unfold();newG('城市漫游')"
        yield 'js',"unfold();newG('品牌素材')"
        yield 'js',"unfold();newG('品牌素材')"
        yield 'check',"$('.groupError').textContent.includes('同名')&&db.groups.length===6"
        yield 'js',"clickA('close',undefined,topmodal());grp('');pickKey(1);pickKey(2);clickA('groupAssign','');gchk('横竖封面').click();gchk('常用封面').click();$('#applyGroups').click()"
        yield 'check',"attached(1,'横竖封面')&&attached(2,'常用封面')&&selected.size===0&&gOK()"
        yield 'js',"pickKey(1);pickKey(3);clickA('groupAssign','')"
        yield 'check',"gchk('常用封面').indeterminate&&gchk('横竖封面').indeterminate&&gOK()"
        yield 'js',"gchk('常用封面').click();clean()"
        yield 'js',"$('#applyGroups').click()"
        yield 'check',"attached(1,'横竖封面')&&!attached(3,'横竖封面')&&attached(3,'常用封面')"
        yield 'js',"unfold();dragInto(3,'城市漫游')"
        yield 'check',"attached(3,'城市漫游')&&attached(3,'常用封面')&&gOK()"
        yield 'js',"pickKey(0);pickKey(1);unfold();dragInto(1,'拍摄花絮')"
        yield 'check',"attached(0,'拍摄花絮')&&attached(1,'拍摄花絮')&&!attached(2,'拍摄花絮')"
        yield 'js',"unfold();grp('山野日记')"
        yield 'check',"qaScope()===gid('山野日记')&&checkCards()===3&&MediaGroups.stats().planned===3&&+$('.sTab.planned b').innerText===3&&gOK()"
        yield 'js',"clickA('stock','unused')"
        yield 'check',"checkCards()===0&&$('#content').innerText.includes('本组没有')&&gOK()"
        yield 'js',"clickA('stock','');unfold();grp('ungrouped')"
        yield 'check',"checkCards()===3&&gOK()"
        yield 'js',"unfold();grp('');writeValue('#query','横竖封面')"
        yield 'check',"checkCards()===2"
        yield 'js',"writeValue('#query','');writeValue('[data-filter=order]','name');clean()"
        yield 'js',"unfold();clean()"
        yield 'js',"collapseG('山野日记')"
        yield 'check',"!gc('横竖封面')&&!!gc('山野日记')"
        yield 'js',"collapseG('山野日记');grp('拍摄花絮');pickKey(1);clickA('groupOut');clickA('yes')"
        yield 'check',"!attached(1,'拍摄花絮')&&attached(1,'横竖封面')&&attached(1,'常用封面')&&checkCards()===1"
        yield 'js',"unfold();grp('城市漫游');clickA('batch')"
        yield 'check',"$('#batch-group').value===gid('城市漫游')&&gOK()"
        yield 'js',"clean()"
        yield 'js',"clickA('ingest')"
        yield 'check',"db.assets.length===8&&checkCards()===2&&attached(7,'城市漫游')&&attached(3,'城市漫游')&&attached(3,'常用封面')&&gOK()"
        yield 'js',"cardIx(7).click();clickA('groupAssign',key(7),$('#asset'));clickA('groupNew','assign');writeValue('#groupName','<参考> & \\u0022灵感\\u0022');clickA('groupSave')"
        yield 'check',"$('#assignGroups')!==null&&$$('#assignRows input:checked').length===2&&gOK()"
        yield 'js',"$('#applyGroups').click()"
        yield 'check',"$('#previewGroups').innerText.includes('<参考>')&&db.groupLinks[key(7)].length===2&&gOK()"
        yield 'js',"close($('#asset'));cardIx(7).focus();ks(cardIx(7),'F2');writeValue('#assetStem','营地黄昏');clickA('renameSave')"
        yield 'check',"db.groupLinks[key(7)].length===2&&assets[key(7)].name==='营地黄昏.png'&&checkCards()===2&&gOK()"
        yield 'js',"clickA('manage','trash|'+key(7));clickA('yes')"
        yield 'check',"checkCards()===1&&MediaGroups.stats().unused===1&&db.groupLinks[key(7)].length===2"
        yield 'js',"clickA('stock','trash');clickA('manage','restore|'+key(7))"
        yield 'check',"checkCards()===0&&attached(7,'城市漫游')"
        yield 'js',"unfold();grp('城市漫游');clickA('batch')"
        yield 'js',"clickA('groupNew','batch');writeValue('#groupName','灵感');clickA('groupSave')"
        yield 'check',"$('#batch-group').value===gid('灵感')&&gOK()"
        yield 'js',"clickA('ingest')"
        yield 'check',"db.assets.length===8&&qaScope()===gid('灵感')&&checkCards()===2&&attached(7,'城市漫游')&&attached(7,'灵感')&&gOK()"
        yield 'js',"unfold();editG('灵感');writeValue('#groupName','素材灵感');$('#groupDialog [name=folderColor][value=\"5\"]').click();clickA('groupSave')"
        yield 'check',"gid('素材灵感')===qaScope()&&attached(3,'素材灵感')&&checkCards()===2"
        yield 'js',"unfold();editG('素材灵感');clickA('groupMove','-1')"
        yield 'check',"db.groups.at(-2).name==='素材灵感'&&gOK()"
        yield 'js',"unfold();editG('素材灵感');writeValue('#groupParent',gid('城市漫游'));clickA('groupSave')"
        yield 'check',"db.groups.find(g=>g.name==='素材灵感').parent===gid('城市漫游')&&gOK()"
        yield 'js',"unfold();grp('山野日记');clean()"
        yield 'check',"'横竖封面'===cardIx(1).querySelector('.groupBadge .ellipsis').textContent&&!!$('.pagehead [data-a=groupCollect]')"
        yield 'js',"clickA('groupCollect');$('#collectLoose').click()"
        yield 'check',"$$('#collectList .groupPick').length===3"
        yield 'js',"close(topmodal());clean()"
        yield 'js',"A.compose('图文');clickA('reuse','封面')"
        yield 'check',"$('#existing-group').value===gid('山野日记')&&$$('#existing-list .card').length===2&&gOK()"
        yield 'js',"writeValue('#existing-group',gid('城市漫游'))"
        yield 'check',"$$('#existing-list .card').length===2&&gOK()"
        yield 'js',"close($('#picker'));clickA('close',undefined,$('#editor'))"
        yield 'js',"nav('convert');clickA('studioLibrary','convert');writeValue('#studio-group',gid('山野日记'))"
        yield 'check',"$$('#studio-choices .card').length===3&&gOK()"
        yield 'js',"close($('#studio-library'));nav('cover');clickA('studioLibrary','cover');writeValue('#studio-group',gid('山野日记'))"
        yield 'check',"$$('#studio-choices .card').length===2&&gOK()"
        yield 'js',"close($('#studio-library'));nav('media');unfold();grp('');cardIx(6).dispatchEvent(new MouseEvent('click',{ctrlKey:true,bubbles:true}));cardIx(4).dispatchEvent(new MouseEvent('click',{shiftKey:true,bubbles:true}))"
        yield 'check',"selected.size===3&&gOK()"
        yield 'js',"clickA('clearAssets');cardIx(1).focus();ks(cardIx(1),' ')"
        yield 'check',"!!$('#asset')&&$('#previewGroups').textContent.includes('横竖封面')&&gOK()"
        yield 'js',"close($('#asset'));unfold();grp('城市漫游');editG('城市漫游');clickA('groupDelete');clickA('close',undefined,topmodal());clickA('close',undefined,topmodal())"
        yield 'check',"!!gid('城市漫游')&&!!gid('素材灵感')&&checkCards()===2"
        yield 'js',"window.beforeDB=JSON.stringify([db.groups,db.assets.map(a=>[a.sha,a.rel,db.groupLinks[a.sha]])]);nav('store');clickA('export')"
        yield 'check',"topmodal().innerText.includes('整库备份已保存')"
        yield 'js',"close(topmodal());clickA('restore')"
        yield 'check',"beforeDB===JSON.stringify([db.groups,db.assets.map(a=>[a.sha,a.rel,db.groupLinks[a.sha]])])&&topmodal().innerText.includes('8 个分组')&&db.assets.every(a=>!a.missing)"
        yield 'js',"close(topmodal());nav('media');unfold();grp('城市漫游');editG('城市漫游');clickA('groupDelete');clickA('yes')"
        yield 'check',"!gid('城市漫游')&&!gid('素材灵感')&&db.assets.length===8&&attached(3,'常用封面')&&db.groupLinks[key(7)].length===1&&checkCards()===8&&gOK()"
        yield 'js',"unfold();newG('高空航拍')"
        yield 'js',"unfold();newG('主理人采访')"
        yield 'js',"unfold();newG('平面设计｜品牌库 01')"
        yield 'js',"unfold();writeValue('#groupQuery','横竖')"
        yield 'check',"$$('.groupRow').length===2&&gOK()"
        yield 'js',"writeValue('#groupQuery','');grp('');clean();nav('store');clickA('verify')"
        yield 'check',"topmodal().innerText.includes('完整性检查通过')&&topmodal().innerText.includes('9 个分组')"
        yield 'js',"close(topmodal());nav('works');clickA('compose','视频')"
        yield 'check',"$('#edGroupField').hidden"
        yield 'js',"clickA('addFiles','视频')"
        yield 'check',"!$('#edGroupField').hidden&&gOK()"
        yield 'js',"writeValue('#ed-group',gid('高空航拍'));writeValue('#ed-title','出发');clickA('save')"
        yield 'check',"!topmodal()&&attached(0,'高空航拍')&&attached(0,'山野日记')&&db.works.length===2"
        yield 'js',"clickA('compose','图文');clickA('addFiles','封面')"
        yield 'js',"writeValue('#ed-group',gid('主理人采访'));writeValue('#ed-title','访谈记录');clickA('save')"
        yield 'check',"!topmodal()&&attached(3,'主理人采访')&&db.works.length===3&&gOK()"
        yield 'js',"nav('cover');clickA('cvRect');clickA('cvExport')"
        yield 'check',"!!$('#cv-group')&&gOK()"
        yield 'js',"writeValue('#cv-group',gid('常用封面'));clickA('cvRender','library')"
        yield 'js',"void 0"
        yield 'check',"!topmodal()&&db.assets.length===9&&attached(8,'常用封面')&&gOK()"
        self.ok=True

class Drop(Test):
    def tick(self,desktop):
        self.core=desktop.browser.CoreWebView2
        return super().tick(desktop)
    def drop(self,selector,*paths):
        read=self.core.ExecuteScriptAsync("(()=>{const r=$("+json.dumps(selector)+").getBoundingClientRect();return [r.x+r.width*.53,r.y+r.height*.46]})()")
        yield 'js','void 0'
        x,y=json.loads(str(read.Result))
        data=dict(items=[],files=[str(p) for p in paths],dragOperationsMask=1)
        for typ in ['dragEnter','dragOver','drop']:
            emit=self.core.CallDevToolsProtocolMethodAsync('Input.dispatchDragEvent',json.dumps(dict(type=typ,x=round(x),y=round(y),data=data)))
            yield 'js','void 0'
            assert emit.IsCompleted and not emit.IsFaulted,typ
    def steps(self):
        yield next(Test.steps(self))
        yield 'js',"nav('media');clickA('groupNew','');writeValue('#groupName','周末外拍');clickA('groupSave')"
        yield 'check',"!!MediaGroups.current()&&db.groups.length===1"
        yield from self.drop('#content',*files['素材'])
        yield 'check',"$('#batch-group')?.value===db.groups[0].id&&batch.length===2&&topmodal()?.id==='batch-modal'&&db.assets.length===7"
        yield 'js',"clickA('close',undefined,topmodal())"
        yield 'js',"clickA('groupSelect','')"
        yield 'check',"batch.length===0&&db.assets.length===7&&!MediaGroups.current()"
        yield from self.drop('.groupRow .groupName',*files['素材'])
        yield 'check',"batch.length===2&&$('#batch-group')?.value===db.groups[0].id&&db.assets.length===7"
        yield 'js',"clickA('ingest')"
        yield 'check',"db.assets.length===8&&MediaGroups.current()===db.groups[0].id&&$$('.stockItem').length===2&&db.groupLinks[db.assets[7].sha].length===1"
        yield 'js',"nav('convert')"
        yield from self.drop('.dropBox',files['视频'][0])
        yield 'check',"Studio.queue.rows.length===1&&!topmodal()"
        yield 'js',"nav('cover')"
        yield from self.drop('#cvPaper',files['素材'][0])
        yield 'check',"Cover.available()===9&&!topmodal()"
        self.ok=True

if __name__=='__main__':
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root=Path(tmp)
        files=sample_files(root)
        demo()
        original=app.Desktop.started

        def on_start(self,sender,event):
            self.form.Opacity=0
            self.form.ShowInTaskbar=False
            if '--small' in sys.argv:
                self.form.Size=app.Drawing.Size(960,680)
            original(self,sender,event)

        app.Desktop.inputs=inputs
        app.Desktop.started=on_start
        test=Drop() if '--drop' in sys.argv else Groups()
        app.main(root/'profile',test)
        if test.failed or not test.ok:
            raise RuntimeError(test.failed or 'Form exited before tests finished')
        print('PASS',test.checks,'WebView2 checks')
