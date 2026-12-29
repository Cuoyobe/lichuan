"""Windows desktop client. All UI and media are read locally by WebView2."""
import os, queue, threading, json, ctypes, traceback, zipfile, sqlite3, subprocess, io
from PIL import Image, ImageOps
from pathlib import Path
import studio, converter, diagnostics, time, updater
from vault import Library, create, restore, VIDEO, PHOTO, enc, must, uid, now
BASE=Path(__file__).resolve().parent
PREF=Path(os.environ['LOCALAPPDATA'])/'LiChuan'
HOME=(BASE/'ui'/'index.html').as_uri()

def load_ui():
    global clr, Forms, Drawing, System, FolderPicker, WebView2, Props
    try:ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:pass
    import clr
    clr.AddReference('System.Windows.Forms')
    clr.AddReference('System.Drawing')
    import System
    import System.Windows.Forms as Forms
    import System.Drawing as Drawing
    from webview.platforms.winforms import OpenFolderDialog as FolderPicker
    from Microsoft.Web.WebView2.WinForms import WebView2, CoreWebView2CreationProperties as Props

def describe(e):
    if isinstance(e,zipfile.BadZipFile):return '压缩包损坏或不是有效的 ZIP 文件。'
    if isinstance(e,sqlite3.DatabaseError):return '无法读取素材库，请检查文件夹权限或使用完整备份。'+str(e)
    if isinstance(e,FileNotFoundError):return '找不到文件，请检查路径或设备连接。'+str(e.filename or '')
    if isinstance(e,OSError) and getattr(e,'winerror',None) in (32,33):return '文件正被占用，请关闭播放器或其他使用它的程序后重试。'
    if isinstance(e,FileExistsError):return '同一位置已存在同名文件，未覆盖原件。'
    if isinstance(e,OSError) and e.errno==28:return '磁盘剩余空间不足，请清理后重试。'
    if isinstance(e,PermissionError):return '此位置无法读写，请确认文件没有被占用，或选择其他目录。'
    if isinstance(e,(KeyError,IndexError,TypeError,UnicodeError,json.JSONDecodeError)):return '数据不完整或格式不正确，请检查所选文件。'
    return str(e) or '操作未完成，请重试。'

class Desktop:
    def __init__(self,pref,driver=None):
        self.pref=Path(pref)
        self.pref.mkdir(exist_ok=True,parents=True)
        self.last=self.pref/'上次打开.txt'
        self.driver=driver
        self.v=None
        self.q=queue.Queue(maxsize=40)
        self.received=0
        self.out=queue.Queue()
        self.busy=False
        self.studio=studio.Studio(self.out.put)
        self.cover_dirty=False
        self.dirty=False
        self.ready=False
        self.updates=updater.Updater(self.pref,self.progress)
        self.update_request=None
        self.handoff=None
    def post(self,obj):
        self.browser.CoreWebView2.PostWebMessageAsJson(enc(obj))
    def progress(self,title,x,total):
        self.out.put(dict(progress=True,title=title,x=x,total=total))
    def use(self,root):
        if not self.v or self.v.root!=Path(root).resolve():
            lib=Library(root,self.progress)
            try:state=lib.state()
            except:
                lib.close()
                raise
            if self.v:self.v.close()
            self.v=lib
        else:state=self.v.state()
        try:self.last.write_text(str(self.v.root),encoding='utf-8')
        except OSError:pass
        return state
    def process(self,op,d,files):
        if op=='updateInfo':return updater.system()
        if op in ('checkUpdate','downloadUpdate','installUpdate'):
            if op=='installUpdate':self.allow_install()
            return self.updates.run(op,self.v)
        if self.v and op not in ('open','restore') and self.v.unresolved:
            raise ValueError('请关闭并重新打开立传，恢复上次文件操作。')
        if op.startswith('tool'):
            return self.studio.dispatch(op,d,files,self.v)
        if op=='init':
            self.out.put(dict(studio='engine',**self.studio.dispatch('toolInfo',{},None,None)))
            if self.last.is_file():return self.use(self.last.read_text(encoding='utf-8'))
            return None
        if op=='make':return self.use(create(files[0]))
        if op=='open':return self.use(files[0])
        if op=='restore':return self.use(restore(files[0],files[1],self.progress))
        v=self.v
        must(v,'请先打开素材库。')
        if op=='state':return v.state()
        if op=='catalog':
            v.configure(d)
            return v.state()
        if op=='discardReport':v.report=None;return True
        if op=='discard':return v.discard_pending()
        if op=='tagBank':return v.tags(d['mode'],d['text'])
        if op=='pasteImage':return v.paste_image(d)
        if op=='richCopy':return v.rich_copy(d)
        if op=='copyImage':
            p=v.picture(d['key'])
            with Image.open(p) as im:
                must(im.width*im.height<=88000000,'图片过大，请从所在文件夹打开。')
                bitmap=ImageOps.exif_transpose(im).convert('RGBA')
                f=io.BytesIO()
                bitmap.save(f,format='PNG')
                return {'png':f.getvalue()}
        if op=='choose':return v.select(files,d['role'])
        if op=='save':return v.save(d)
        if op=='groupUpdate':return v.group_update(d)
        if op=='ingest':
            result=v.save(dict(files=d['files'],tasks=[],groupIds=d.get('groupIds',[])),standalone=True)
            result['state']=v.state()
            return result
        if op=='mediaUpdate':
            if d['mode']=='purge':
                paths={v.path(h) for h in d['keys']}
                must(not any(x['path'] in paths for x in self.studio.inputs.values()),'请先将素材从格式转换列表移除，再彻底删除。')
            return v.media_update(d['mode'],d['keys'])
        if op=='organize':return v.organize()
        if op=='rename':
            h=d['sha']
            src=v.path(h)
            related=[k for k,x in self.studio.inputs.items() if x['path']==src]
            must(not (related and self.studio.running),'该素材在转换列表中，请等当前批次完成后重命名。')
            a=v.rename(h,d['stem'])
            for key in related:
                item=self.studio.inputs[key]
                item['path']=v.path(h)
                item['info'].update(name=a['name'],folder=str(item['path'].parent))
                stat=item['path'].stat()
                item['stamp']=(stat.st_size,stat.st_mtime_ns)
            from vault import preview_rel
            prev=preview_rel(a)
            return dict(asset=dict(a,preview=prev if (v.root/prev).is_file() else ''),inputs=related,folder=str(v.path(h).parent))
        if op=='change':
            must(('tid' not in d or isinstance(d['tid'],str) and d['tid']),'平台任务无效。')
            must(type(d.get('desired')) is bool,'请指定目标状态。')
            return v.change(d['id'],d.get('tid'),d['desired'])
        if op=='history':return v.history(d['key'])
        if op=='link':return v.link(d['key'],d['work'])
        if op=='inspect':return v.preview_xlsx(files)
        if op=='accept':return v.accept()
        if op=='export':return v.export(files[0])
        if op=='pack':return v.pack(files[0],d['id'],d.get('tid',''))
        if op=='verify':return v.verify()
        if op=='folder':
            if d.get('sha'):
                target=v.path(d['sha'])
                must(target.is_file(),'素材缺失，请检查原件。')
                subprocess.Popen([os.path.join(os.environ['SystemRoot'],'explorer.exe'),'/select,',str(target)])
            else:os.startfile(str(v.root))
            return True
        if op=='text':
            path=Path(files[0])
            must(path.stat().st_size<3000000,'文本过长，请直接粘贴文案。')
            raw=path.read_bytes()
            for encoding in ('utf-8-sig','utf-16' if raw[:2] in (b'\xff\xfe',b'\xfe\xff') else 'gb18030'):
                try:return raw.decode(encoding)
                except UnicodeDecodeError:pass
            raise ValueError('无法识别编码，请先另存为 UTF-8 文本。')
        raise ValueError('未知命令。')
    def allow_install(self):
        must(not self.studio.running,'还有文件正在转换，请在转换结束后安装更新。')
        must(not (self.dirty or self.cover_dirty),'请先保存正在编辑的作品或封面工程，再安装更新。')
        must(self.q.empty(),'有其他操作等待完成，请稍后再安装。')
    def work(self,n,op,d,files):
        started=time.monotonic()
        try:
            result=self.process(op,d,files)
            if op=='installUpdate':self.out.put(dict(n=n,install=result))
            elif op in ('richCopy','copyImage'):self.out.put(dict(n=n,clipboard=result))
            else:self.out.put(dict(n=n,result=result))
        except Exception as e:
            if self.driver:traceback.print_exc()
            diagnostics.failure(op,e)
            self.out.put(dict(n=n,error=describe(e)))
        finally:diagnostics.timing(op,started)
    def folder(self,title):
        result=FolderPicker.show(self.form,'',False,title)
        return list(result or [])
    def choose(self,title,filter,multi=False,save=False,filename=None):
        box=Forms.SaveFileDialog() if save else Forms.OpenFileDialog()
        box.RestoreDirectory=True
        box.Title=title
        box.Filter=filter
        if save:
            box.FileName=filename or '立传备份-'+now().replace(':','').replace('T','-')+'.zip'
            box.DefaultExt=Path(filename).suffix[1:] if filename else 'zip'
            box.OverwritePrompt=True
        else:box.Multiselect=multi
        try:
            return list(box.FileNames) if box.ShowDialog(self.form)==Forms.DialogResult.OK else []
        finally:box.Dispose()
    def inputs(self,op,d):
        if op in ('toolImage','toolAdd'):
            if d.get('assets') or d.get('result'):return None
            image=op=='toolImage'
            types=converter.IMAGE_EXT if image else converter.INPUTS
            return self.choose('选择图层图片' if image else '添加要转换的文件',('静态图片' if image else '视频、音频及图片')+'|'+';'.join('*.'+e for e in types),not (image and d.get('replace')))
        if op=='toolFolder':return self.folder('选择转换结果的保存目录')
        if op=='toolOpen':return self.choose('打开立传封面工程','立传封面工程|*.lccover')
        if op=='toolProject':return self.choose('保存可编辑的封面工程','立传封面工程|*.lccover',save=True,filename='Cover-'+now()[:10]+'.lccover')
        if op=='toolExport':
            fmt=d['fmt']
            must(fmt in converter.OUTPUTS['image'])
            return self.choose('导出封面图片',fmt.upper()+' 图片|*.'+fmt,save=True,filename='Cover-'+now().replace(':','').replace('T','-')+'.'+fmt)
        if op=='make':return self.folder('选择新素材库的存放位置')
        if op=='open':return self.folder('选择已有的素材库文件夹')
        if op=='pack':return self.folder('选择导出位置，将为作品新建独立文件夹')
        if op=='inspect':return self.choose('选择立记导出的工作簿','Excel 工作簿|*.xlsx',True)
        if op=='text':return self.choose('选择文案','文本文案|*.txt;*.md')
        if op=='export':return self.choose('导出完整素材库，请存放在库文件夹之外','立传完整备份|*.zip',save=True)
        if op=='restore':
            zipfile_=self.choose('选择立传导出的 ZIP 备份','立传完整备份|*.zip')
            if not zipfile_:return []
            parent=self.folder('选择恢复位置，将新建独立素材库，不会覆盖之前的文件夹')
            return zipfile_+parent if parent else []
        if op=='choose':
            role=d['role']
            types=VIDEO+PHOTO if role=='素材' else (VIDEO if role=='视频' else PHOTO)
            return self.choose('选择'+role+' · 可多选',role+'|'+';'.join('*.'+e for e in types),not d.get('single'))
        return None
    def start(self,req):
        n=req['n']
        op=req['op']
        d=req.get('data',{})
        self.busy=True
        try:
            if op in ('checkUpdate','downloadUpdate'):
                self.updates.stop.clear()
                self.update_request=n
            if op=='copy':
                obj=Forms.DataObject()
                obj.SetText(d['text'],Forms.TextDataFormat.UnicodeText)
                self.send_clip(obj)
                self.out.put(dict(n=n,result=True))
                return
            if (op in ('toolAdd','toolImage') or (op=='choose' and d.get('role')=='素材')) and req.get('_drop') is not None:
                files=req['_drop']
                must(files,'未能识别拖入的文件，请点击添加文件。')
            else:files=self.inputs(op,d)
            if files==[]:
                self.out.put(dict(n=n,result=None))
                return
            threading.Thread(target=self.work,args=(n,op,d,files),daemon=True).start()
        except Exception as e:
            if self.driver:traceback.print_exc()
            self.out.put(dict(n=n,error=describe(e)))
    def send_clip(self,obj):
        if self.driver and hasattr(self.driver,'clipboard'):
            self.driver.clipboard(obj)
        else:
            Forms.Clipboard.SetDataObject(obj,True,5,80)
    def clip_result(self,result):
        obj=Forms.DataObject()
        if 'html' in result:
            obj.SetText(result['text'],Forms.TextDataFormat.UnicodeText)
            # Passing a string to WinForms can re-encode CF_HTML with the system
            # ANSI code page and invalidate the byte positions in the header.
            stream=System.IO.MemoryStream(System.Array[System.Byte](result['html'].encode('utf-8')+b'\0'))
            try:
                obj.SetData(Forms.DataFormats.Html,False,stream)
                self.send_clip(obj)
            finally:stream.Dispose()
            return dict(images=result['images'])
        png=System.IO.MemoryStream(System.Array[System.Byte](result['png']))
        img=Drawing.Image.FromStream(png)
        bitmap=Drawing.Bitmap(img)
        try:
            png.Position=0
            obj.SetData('PNG',False,png)
            obj.SetImage(bitmap)
            self.send_clip(obj)
        finally:
            bitmap.Dispose(); img.Dispose(); png.Dispose()
        return True
    def tick(self,*args):
        if not self.ready:return
        for _ in range(48):
            if self.out.empty():break
            msg=self.out.get()
            if self.update_request is not None and msg.get('n')==self.update_request:
                self.update_request=None
            if 'install' in msg:
                self.busy=False
                try:
                    self.allow_install()
                    self.handoff=msg.pop('install')
                    self.form.Close()
                    return
                except Exception as ex:
                    self.handoff=None
                    msg=dict(n=msg['n'],error=describe(ex))
            if 'clipboard' in msg:
                try:msg['result']=self.clip_result(msg.pop('clipboard'))
                except Exception as ex:
                    if self.driver:traceback.print_exc()
                    msg['error']='复制失败，请重试。'+describe(ex)
            if not msg.get('progress') and not msg.get('studio'):
                self.busy=False
            try:self.post(msg)
            except Exception as exc:
                diagnostics.failure('post',exc)
                if msg.get('n'):
                    try:self.post(dict(n=msg['n'],error='界面更新失败，请重新打开素材库核对结果。'))
                    except Exception:pass
        if not self.busy and not self.q.empty():self.start(self.q.get())
        if self.driver:self.driver.tick(self)
    def receive(self,s,e):
        if e.Source!=HOME:return
        try:
            obj=json.loads(e.WebMessageAsJson)
            if not isinstance(obj,dict):return
            obj.pop('_drop',None)
            op=obj.get('op')
            if not isinstance(op,str) or not op.isascii() or not op.isalpha() or len(op)>32:return
            if op=='stopUpdate':
                if self.update_request is not None and obj.get('n')==self.update_request:
                    self.updates.cancel()
                return
            if op not in ('dirty','coverDirty'):
                n=obj.get('n')
                if type(n) is not int or n<0 or (not n and op!='toolForget'):return
                if n and n<=self.received:return
                if n:self.received=n
                if not isinstance(obj.get('data',{}),dict) or self.q.full():
                    if n:self.post(dict(n=n,error='请求无效或队列已满，请稍后重试。'))
                    return
            if obj.get('op')=='coverDirty':
                self.cover_dirty=bool(obj.get('data'))
                return
            if op in ('toolAdd','toolImage','choose') and obj.get('drop') is True:
                try:obj['_drop']=[str(f.Path) for f in e.AdditionalObjects if hasattr(f,'Path') and f.Path]
                except Exception:obj['_drop']=[]
            if obj.get('op')=='dirty':
                self.dirty=bool(obj['data'])
                return
            self.q.put_nowait(obj)
        except Exception as exc:diagnostics.failure('receive',exc)
    def nav(self,s,e):
        if e.Uri!=HOME or self.navigated:e.Cancel=True
        else:self.navigated=True
    def popup(self,s,e):e.Handled=True
    def started(self,s,e):
        if not e.IsSuccess:
            Forms.MessageBox.Show('无法初始化 Microsoft Edge WebView2，建议修复 WebView2 运行时。','立传')
            self.form.Close()
            return
        c=self.browser.CoreWebView2
        c.Settings.AreDefaultContextMenusEnabled=False
        c.Settings.AreDevToolsEnabled=False
        c.Settings.AreBrowserAcceleratorKeysEnabled=False
        c.Settings.IsStatusBarEnabled=False
        c.Settings.IsZoomControlEnabled=False
        c.Settings.IsPasswordAutosaveEnabled=False
        c.Settings.IsGeneralAutofillEnabled=False
        c.Settings.AreHostObjectsAllowed=False
        self.browser.AllowExternalDrop=True
        c.NewWindowRequested+=self.popup
        c.NavigationStarting+=self.nav
        c.WebMessageReceived+=self.receive
        self.navigated=False
        self.ready=True
        c.Navigate(HOME)
    def closing(self,s,e):
        if self.busy or not self.q.empty():
            e.Cancel=True
            Forms.MessageBox.Show(self.form,'当前操作还在进行中，请完成后再关闭。','立传')
        elif self.studio.running:
            e.Cancel=True
            if Forms.MessageBox.Show(self.form,'格式转换尚未完成。要停止剩余任务吗？已完成的文件会保留。停止后可再次关闭立传。','立传',Forms.MessageBoxButtons.YesNo)==Forms.DialogResult.Yes:
                self.studio.stop.set()
        elif (self.dirty or self.cover_dirty) and not self.driver:
            e.Cancel=Forms.MessageBox.Show(self.form,'已编辑的内容尚未保存，放弃并退出？','立传',Forms.MessageBoxButtons.YesNo)!=Forms.DialogResult.Yes
    def run(self):
        Forms.Application.EnableVisualStyles()
        Forms.Application.SetCompatibleTextRenderingDefault(False)
        f=self.form=Forms.Form()
        f.Text='立传'
        f.Icon=Drawing.Icon(str(BASE/'ui'/'app.ico'))
        f.StartPosition=Forms.FormStartPosition.CenterScreen
        ar=Forms.Screen.PrimaryScreen.WorkingArea
        scale=min(max(ctypes.windll.user32.GetDpiForSystem()/96.,1),2.5)
        w,h=min(ar.Width-45,int(1360*scale)),min(ar.Height-55,int(880*scale))
        f.MinimumSize=Drawing.Size(min(w,int(950*scale)),min(h,int(652*scale)))
        f.Size=Drawing.Size(w,h)
        f.BackColor=Drawing.Color.FromArgb(247,248,246)
        b=self.browser=WebView2()
        props=Props()
        props.UserDataFolder=str(self.pref/'WebView')
        props.AdditionalBrowserArguments='--disable-features=ElasticOverscroll'
        b.CreationProperties=props
        b.Dock=Forms.DockStyle.Fill
        f.Controls.Add(b)
        f.FormClosing+=self.closing
        b.CoreWebView2InitializationCompleted+=self.started
        self.timer=Forms.Timer()
        self.timer.Interval=35
        self.timer.Tick+=self.tick
        self.timer.Start()
        b.EnsureCoreWebView2Async(None)
        try:Forms.Application.Run(f)
        finally:
            self.timer.Stop()
            if self.v:self.v.close()
            if not self.handoff:self.updates.discard()
            f.Dispose()
        return self.handoff

def main(pref=PREF,driver=None):
    handoff=[]
    def launch():
        try:
            ticket=Desktop(pref,driver).run()
            if ticket:handoff.append(ticket)
        except Exception as e:
            diagnostics.failure('desktop',e)
            if driver:traceback.print_exc()
            else:ctypes.windll.user32.MessageBoxW(0,describe(e),'立传 · 启动失败',16)
    load_ui()
    t=System.Threading.Thread(System.Threading.ThreadStart(launch))
    t.SetApartmentState(System.Threading.ApartmentState.STA)
    t.Start()
    t.Join()
    return handoff[0] if handoff else None
if __name__=='__main__':
    # The installer and uninstaller check this marker before replacing any files.
    # Retain the handle for the lifetime of the process. The database lock is separate.
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_wchar_p]
    kernel.CreateMutexW.restype=ctypes.c_void_p
    setup_marker=kernel.CreateMutexW(None,False,'LiChuan.App.0D76970D-301B-4D9A-BA98-287F80896EFA')
    diagnostics.start(PREF)
    try:
        ticket=main()
        if ticket:
            if setup_marker:
                kernel.CloseHandle.argtypes=[ctypes.c_void_p]
                kernel.CloseHandle(setup_marker)
            try:updater.launch(ticket)
            except Exception as e:
                diagnostics.failure('startSetup',e)
                ctypes.windll.user32.MessageBoxW(0,'未能启动更新安装包，旧版仍可使用。请重新打开立传检查更新。','立传 · 更新未启动',16)
    except Exception as e:
        diagnostics.failure('startup',e)
        ctypes.windll.user32.MessageBoxW(0,'请重新运行安装包以检查 .NET Framework 和 WebView2 运行时。\n'+describe(e),'立传 · 启动失败',16)
