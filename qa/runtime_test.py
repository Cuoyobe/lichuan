"""Exercise the actual prerequisite decision code inside Inno Setup.
This builds an isolated test harness. Microsoft installers and the registry are
replaced with fixtures, and Setup is always aborted before any deployment.
"""
from pathlib import Path
import hashlib, sys, subprocess as sp, tempfile

head = r'''
[Setup]
AppName=PrerequisiteTest
AppVersion=1
AppId=LiChuan.RuntimeTest.7D865BAF
DefaultDirName={tmp}\no-install
OutputDir=.
OutputBaseFilename=runtime-test
PrivilegesRequired=lowest
DisableDirPage=no
UsePreviousAppDir=no
Uninstallable=no
CreateAppDir=no
[Files]
Source: "ndp48-web.exe"; Flags: dontcopy
Source: "MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy
[Code]
var
  SimMode, Starts: Integer;
  Present: Boolean;
function SimulatedLaunch(ForNet: Boolean; var Code: Integer): Boolean;
begin
  Starts := Starts + 1;
  Code := 0;
  Result := True;
  case SimMode of
    1: Present := True;
    2: begin Code := 1223; Result := False; end;
    3: Code := 1603;
    4: begin Code := 3010; Present := True; end;
    5: Code := 3010;
    6: begin Code := 1638; Present := True; end;
    7: begin Code := 1641; Present := True; end;
  end;
end;
'''
tail = r'''
procedure AssertThat(Cond: Boolean; S: String);
begin
  if not Cond then RaiseException('FAIL ' + S);
  Log('PASS ' + S);
end;

procedure OneRun(IsFramework: Boolean; Mode: Integer; S: String);
var Pending: Boolean; Msg: String;
begin
  Pending := False;
  RestartAfterRuntime := False;
  Present := (Mode = 0);
  SimMode := Mode;
  Starts := 0;
  Msg := EnsureRuntime(IsFramework, Pending);
  if Mode = 0 then AssertThat((Msg = '') and (Starts = 0), S + ' available, no download')
  else begin
    AssertThat(Starts = 1, S + ' only one attempt ' + IntToStr(Mode));
    case Mode of
      1: AssertThat((Msg = '') and Present, S + ' successful recheck');
      2: AssertThat(Pos('取消', Msg) > 0, S + ' UAC cancellation');
      3: AssertThat(Pos('1603', Msg) > 0, S + ' network or setup failure');
      4,7: AssertThat((Msg = '') and NeedRestart(), S + ' reboot requested');
      5: AssertThat((Msg <> '') and Pending, S + ' pending restart, stop');
      6: AssertThat((Msg = '') and Present, S + ' concurrent install');
      8: AssertThat(Msg <> '', S + ' false success rejected');
    end;
  end;
end;

procedure InitializeWizard;
var K: Integer;
begin
  Waiting := CreateOutputMarqueeProgressPage('Checking', 'Testing offline');
  AssertThat(GoodNetVersion(528040) and GoodNetVersion(533320) and not GoodNetVersion(528039), '.NET 4.8 threshold');
  AssertThat(IsWebVersion('143.0.3650.42') and not IsWebVersion('0.0.0.0') and not IsWebVersion('') and not IsWebVersion('invalid'), 'WebView2 version check');
  for K := 0 to 8 do begin
    OneRun(True, K, 'NET');
    OneRun(False, K, 'WebView2');
  end;
  Log('ALL TESTS PASSED');
end;
function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := False;
end;
'''

def test(compiler):
    src = Path(__file__).resolve().parents[1] / 'installer' / 'runtime.iss'
    code = src.read_text(encoding='utf-8-sig')
    # Keep version validation, temporary file unpack & hash verification, result and restart handling.
    code = code[:code.index('function HasFramework:')] + (
        'function ComponentPresent(IsNet: Boolean): Boolean;\nbegin Result := Present; end;\n\n'
    ) + code[code.index('function StartRuntime('):]
    pos = code.index('  if IsNet then\n    Result := ShellExec(')
    code = code[:pos] + '  Result := SimulatedLaunch(IsNet,Code);\n' + code[code.index('end;\n\nfunction EnsureRuntime',pos):]
    assert 'ShellExec(' not in code and 'Exec(' not in code
    with tempfile.TemporaryDirectory(prefix='lc-runtime-') as td:
        path = Path(td)
        for package,var in [('ndp48-web.exe','NetHash'), ('MicrosoftEdgeWebview2Setup.exe','WebHash')]:
            data = ('inert test data ' + package).encode()
            (path/package).write_bytes(data)
            code = code.replace('{#'+var+'}',hashlib.sha256(data).hexdigest())
        (path/'test.iss').write_text(head+code+tail, encoding='utf-8-sig')
        sp.run([compiler,'/Q',str(path/'test.iss')],cwd=td,check=True)
        log = path/'run.log'
        result = sp.run([str(path/'runtime-test.exe'),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/LOG='+str(log)],cwd=td,timeout=50)
        lines = log.read_text('utf-8-sig',errors='replace')
        if 'ALL TESTS PASSED' not in lines or result.returncode != 1:
            print(lines[-2300:])
            raise RuntimeError('Runtime harness failed')
        print('PASS', lines.count('PASS '), 'simulated prerequisite checks. No Microsoft installer run.')
if __name__=='__main__':test(sys.argv[1])
