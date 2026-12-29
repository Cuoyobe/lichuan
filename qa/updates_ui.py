"""Hidden WebView2 checks with a real signed release served from local test files."""
import io
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
from urllib.error import URLError

from groups_ui import Test
import updates_signed as signed
import diagnostics
import lichuan as app
import release_feed as feed
import updater
import vault


class UpdateForm(Test):
    def __init__(self, staged, mode):
        super().__init__()
        self.local = signed.open_local(staged)
        self.mode = mode
        self.condition = 'current'
        self.captured = set()
        self.stream = None

    def fetch(self, url, *args, **kwargs):
        if self.condition == 'offline':
            raise URLError('offline')
        if url == feed.API and self.condition in ('current', 'cancel'):
            if self.condition == 'cancel':
                time.sleep(1.15)
            data = feed.canonical(dict(tag_name='v2.6.0', draft=False, prerelease=False, assets=[]))
            return signed.Body(io.BytesIO(data), len(data))
        return self.local(url, *args, **kwargs)

    def tick(self, desktop):
        # Optional screenshot capture for visual validation, on generated data only.
        dest = os.getenv('LICHUAN_QA_SHOTS')
        shots = {1:'storage', 2:'current', 3:'offline', 5:'available', 6:'verified'}
        if dest and self.stream:
            if not self.image.IsCompleted:
                return
            self.stream.Dispose()
            self.stream = None
        if (dest and self.checks in shots and self.checks not in self.captured and
                self.action == 'ready' and not desktop.busy and self.job and self.job.IsCompleted):
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as F
            self.captured.add(self.checks)
            fn = Path(dest) / ('update-' + self.mode + '-' + shots[self.checks] + '.png')
            self.stream = app.System.IO.File.Create(str(fn))
            self.image = desktop.browser.CoreWebView2.CapturePreviewAsync(F.Png, self.stream)
            return
        super().tick(desktop)

    def steps(self):
        yield next(Test.steps(self))
        yield 'js', """nav('store');window.updateModal=()=>$('#updateDialog');
           window.stateText=()=>updateModal()?.innerText||'';
           window.layoutOK=()=>!!updateModal()&&$$('.upBody,.modal-foot',updateModal()).every(e=>e.scrollWidth<=e.clientWidth+1)"""
        yield 'check', "$$('[data-a=updates]').length===1&&!!$('[data-a=export]')"
        yield 'js', "clickA('updates')"
        yield 'check', "layoutOK()&&stateText().includes('当前已是最新版本')&&stateText().includes('稳定版')&&stateText().includes('x64')"
        self.condition = 'offline'
        yield 'js', "clickA('updates',undefined,updateModal())"
        yield 'check', "layoutOK()&&stateText().includes('检查网络')&&!!$('[data-a=updates]',updateModal())"
        self.condition = 'cancel'
        yield 'js', "clickA('updates',undefined,updateModal());setTimeout(()=>$('#cancelUpdate').click(),480)"
        yield 'check', "layoutOK()&&stateText().includes('已取消更新')"
        self.condition = 'release'
        yield 'js', "clickA('updates',undefined,updateModal())"
        yield 'check', "layoutOK()&&stateText().includes('兼容更新')&&!!$('[data-a=downloadRelease]')&&!!$('[data-a=export]',updateModal())"
        yield 'js', "clickA('downloadRelease')"
        yield 'check', "layoutOK()&&stateText().includes('已通过校验')&&!!$('[data-a=installRelease]')&&$('.upHash code').textContent.length===64"
        yield 'js', "dirty(true);clickA('installRelease')"
        yield 'check', "layoutOK()&&stateText().includes('请先保存')"
        yield 'js', "dirty(false);bridge.postMessage({op:'coverDirty',data:true});clickA('installRelease')"
        yield 'check', "layoutOK()&&stateText().includes('请先保存')"
        yield 'js', "bridge.postMessage({op:'coverDirty',data:false});clickA('installRelease')"
        yield 'check', 'false'  # The application must close and return a ticket before this step.


def run(staged):
    mode = 'small' if '--small' in sys.argv else 'normal'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        root = Path(tmp)
        lib = vault.Library(vault.create(root))
        cfg = lib.state()['suggested']
        cfg['accounts'][0]['name'] = '更新测试'
        lib.configure(cfg)
        pref = root / 'profile'
        pref.mkdir()
        (pref / '上次打开.txt').write_text(str(lib.root), 'utf-8')
        lib.close()
        test = UpdateForm(staged, mode)
        original = app.Desktop.started

        def start(self, sender, args):
            self.form.Opacity = 0
            self.form.ShowInTaskbar = False
            if mode == 'small':
                self.form.Size = app.Drawing.Size(960, 680)
            original(self, sender, args)

        with patch.object(feed, 'open_stream', side_effect=test.fetch), \
                patch.object(diagnostics, 'VERSION', '2.6.0'), \
                patch.object(updater, 'target_folder', return_value=root), \
                patch.object(app.Desktop, 'started', start):
            ticket = app.main(pref, test)
        if test.failed or test.checks != 8 or not ticket:
            raise RuntimeError(test.failed or 'Update ticket missing')
        assert ticket[1]['version'] == diagnostics.VERSION and ticket[0].is_file()
        print('PASS', mode, test.checks, 'WebView2 checks and closed-app installer handoff, no real launch')


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
