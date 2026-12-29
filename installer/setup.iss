#define Name "立传"
#define MutexName "LiChuan.App.0D76970D-301B-4D9A-BA98-287F80896EFA"
#define ApplicationKey "LiChuan.0D76970D-301B-4D9A-BA98-287F80896EFA"
[Setup]
AppId={#ApplicationKey}
AppName={#Name}
AppPublisher=cube
AppPublisherURL=https://github.com/Cuoyobe/lichuan
AppUpdatesURL=https://github.com/Cuoyobe/lichuan/releases
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppMutex={#MutexName}
SetupMutex=LiChuan.Install.0D76970D-301B-4D9A-BA98-287F80896EFA
VersionInfoVersion={#Version}.0
VersionInfoDescription=立传安装程序
VersionInfoCompany=cube
VersionInfoProductName=立传
VersionInfoProductVersion={#Version}.0
UninstallDisplayIcon={app}\立传.exe
UninstallDisplayName=立传
UninstallLogMode=append
OutputBaseFilename=立传_{#Version}_x64-setup
SetupIconFile=..\ui\app.ico
WizardSmallImageFile={#Logo}
WizardStyle=modern light
WizardSizePercent=112,106
DefaultDirName={localappdata}\Programs\立传
DefaultGroupName=立传
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.14393
UsePreviousAppDir=yes
DisableDirPage=no
AppendDefaultDirName=yes
DirExistsWarning=no
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableWelcomePage=yes
DisableFinishedPage=yes
UsePreviousLanguage=no
AllowNoIcons=yes
AllowUNCPath=no
AllowNetworkDrive=no
CloseApplications=no
RestartApplications=no
RestartIfNeededByRun=no
Compression=lzma2/fast
SolidCompression=yes
ShowLanguageDialog=no
ShowTasksTreeLines=no
ChangesAssociations=no

[Languages]
Name: "zh"; MessagesFile: "ChineseSimplified.isl"

[LangOptions]
DialogFontName=Microsoft YaHei UI
DialogFontSize=9

[Messages]
SetupWindowTitle=安装 %1
WizardSelectDir=立传  {#Version}
SelectDirDesc=本地素材管理与创作
SelectDirLabel3=安装位置
SelectDirBrowseLabel=请将素材库与程序分开存放。
ButtonBrowse=更改…
ButtonInstall=立即安装
ButtonNext=立即安装
DiskSpaceMBLabel=所需空间约 [mb] MB
WizardInstalling=正在安装立传
InstallingLabel=正在写入程序文件…
WizardPreparing=准备安装
PreparingDesc=正在检查 Windows 运行环境。
SetupAppRunningError=%1 正在运行。请保存作品并关闭程序，再继续安装。
UninstallAppRunningError=%1 正在运行。请保存作品并关闭程序，再继续卸载。
ConfirmUninstall=确定卸载 %1 吗？%n%n将移除立传程序及快捷方式，保留素材库、备份和个人设置。
UninstalledAll=%1 已卸载。素材库和个人设置已保留。
WindowsVersionNotSupported=立传需要 x64 版 Windows 10（1607 或更高版本）或 Windows 11。
ExitSetupMessage=确定退出安装吗？

[Files]
Source: "{#Redist}\ndp48-web.exe"; Flags: dontcopy
Source: "{#Redist}\MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy
Source: "{#Payload}\立传.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\tools\*"; DestDir: "{app}\tools"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\第三方许可\*"; DestDir: "{app}\第三方许可"; Flags: ignoreversion recursesubdirs
Source: "{#Payload}\使用说明.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{code:ShortcutName|Start}"; Filename: "{app}\立传.exe"; WorkingDir: "{app}"; Check: CanMakeIcons
Name: "{userdesktop}\{code:ShortcutName|Desktop}"; Filename: "{app}\立传.exe"; WorkingDir: "{app}"; Check: CanMakeDesktop

[Run]
Filename: "{app}\立传.exe"; WorkingDir: "{app}"; Flags: nowait skipifsilent runasoriginaluser; Check: WantLaunch

[Code]
#include "runtime.iss"

var
  DesktopCheck, LaunchCheck: TNewCheckBox;
  NetStatus, WebStatus, Hint: TNewStaticText;
  ExistingDir, StartName, DesktopName: String;
  Upgrade: Boolean;

function NewShortcutName(Folder, Key: String): String;
var N: Integer; Previous: String;
begin
  Previous := GetPreviousData(Key, '');
  if Upgrade and (Previous <> '') and (ExtractFileName(Previous) = Previous) and
    (Pos('立传', Previous) = 1) and (Pos(':', Previous) = 0) then begin
    Result := Previous;
    Exit;
  end;
  Result := '立传';
  Folder := AddBackslash(Folder);
  if FileExists(Folder + Result + '.exe') or FileExists(Folder + Result + '.lnk') then
    Result := '立传（安装版）';
  N := 1;
  while FileExists(Folder + Result + '.lnk') or FileExists(Folder + Result + '.exe') do begin
    N := N + 1;
    Result := '立传（安装版 ' + IntToStr(N) + '）';
  end;
end;

function ShortcutName(Kind: String): String;
begin
  if Kind = 'Start' then Result := StartName else Result := DesktopName;
end;

function CanMakeIcons(): Boolean;
begin
  Result := not WizardNoIcons;
end;

function CanMakeDesktop(): Boolean;
begin
  Result := CanMakeIcons and DesktopCheck.Checked;
end;

function WantLaunch(): Boolean;
begin
  Result := LaunchCheck.Checked and (not RestartAfterRuntime) and (not WizardSilent);
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  if DesktopCheck.Checked then SetPreviousData(PreviousDataKey,'Desktop','1')
  else SetPreviousData(PreviousDataKey,'Desktop','0');
  SetPreviousData(PreviousDataKey,'InstallDir',ExpandConstant('{app}'));
  if CanMakeDesktop then SetPreviousData(PreviousDataKey,'DesktopName',DesktopName);
  if CanMakeIcons then SetPreviousData(PreviousDataKey,'StartName',StartName);
end;

function AddLabel(const S: String; X, Y, W: Integer): TNewStaticText;
begin
  Result := TNewStaticText.Create(WizardForm);
  Result.Parent := WizardForm.SelectDirPage;
  Result.AutoSize := False;
  Result.SetBounds(X, Y, W, ScaleY(21));
  Result.Caption := S;
  Result.Font.Color := $00524334;
end;

function AddOption(const S: String; X,Y,W: Integer; Selected: Boolean): TNewCheckBox;
begin
  Result := TNewCheckBox.Create(WizardForm);
  Result.Parent := WizardForm.SelectDirPage;
  Result.SetBounds(X, Y, W, ScaleY(23));
  Result.Caption := S;
  Result.Checked := Selected;
end;

procedure Readiness(LabelControl: TNewStaticText; Ready: Boolean);
begin
  if Ready then begin
    LabelControl.Caption := '已就绪';
    LabelControl.Font.Color := $00586E0A;
  end else begin
    LabelControl.Caption := '将联网补装';
    LabelControl.Font.Color := $000D6792;
  end;
end;

procedure InitializeWizard;
var
  Left, Span, Row, Col, Mark: Integer;
  LabelControl: TNewStaticText;
  FreeMB, TotalMB: Cardinal;
begin
  ExistingDir := GetPreviousData('InstallDir','');
  if ExistingDir = '' then ExistingDir := WizardForm.PrevAppDir;
  Upgrade := (ExistingDir <> '') and DirExists(ExistingDir);
  StartName := NewShortcutName(ExpandConstant('{userprograms}'), 'StartName');
  DesktopName := NewShortcutName(ExpandConstant('{userdesktop}'), 'DesktopName');
  Waiting := CreateOutputMarqueeProgressPage('准备运行环境', '仅安装此电脑缺少的组件。');
  Left := WizardForm.DirEdit.Left;
  Span := WizardForm.DirBrowseButton.Left + WizardForm.DirBrowseButton.Width - Left;
  Col := Span div 2;
  Mark := ScaleY(42);
  WizardForm.WizardSmallBitmapImage.SetBounds(
    WizardForm.MainPanel.ClientWidth - WizardForm.PageDescriptionLabel.Left - Mark,
    (WizardForm.MainPanel.ClientHeight - Mark) div 2, Mark, Mark);
  WizardForm.PageNameLabel.Left := WizardForm.PageDescriptionLabel.Left;
  WizardForm.PageDescriptionLabel.Width := WizardForm.WizardSmallBitmapImage.Left -
    WizardForm.PageDescriptionLabel.Left - ScaleX(12);
  WizardForm.PageNameLabel.Width := WizardForm.PageDescriptionLabel.Width;
  WizardForm.PageNameLabel.Font.Size := 12;
  WizardForm.PageNameLabel.Height := ScaleY(23);
  WizardForm.PageNameLabel.Top := ScaleY(5);
  WizardForm.PageDescriptionLabel.Top := ScaleY(31);
  WizardForm.PageDescriptionLabel.Font.Color := $00776D60;
  WizardForm.SelectDirLabel.Visible := False;
  WizardForm.SelectDirBitmapImage.Visible := False;
  WizardForm.SelectDirBrowseLabel.Visible := False;
  LabelControl := AddLabel('安装位置', Left, ScaleY(4), Span);
  LabelControl.Font.Style := [fsBold];
  WizardForm.DirEdit.Top := ScaleY(29);
  WizardForm.DirBrowseButton.Top := WizardForm.DirEdit.Top +
    ((WizardForm.DirEdit.Height - WizardForm.DirBrowseButton.Height) div 2);
  Row := WizardForm.DirEdit.Top + WizardForm.DirEdit.Height + ScaleY(8);
  Hint := AddLabel('仅安装程序，素材库可在首次打开时选择。', Left, Row, Span);
  Hint.Font.Color := $00776D60;
  if Upgrade then begin
    Hint.Caption := '将沿用原安装位置，保留素材库和个人设置。';
    WizardForm.DirEdit.ReadOnly := True;
    WizardForm.DirBrowseButton.Enabled := False;
  end else if GetSpaceOnDisk(ExpandConstant('{localappdata}'), True, FreeMB, TotalMB) and (FreeMB < 1024) then begin
    Hint.Caption := '系统盘可用空间不足 1 GB，建议选择其他磁盘。';
  end;
  Row := Row + ScaleY(34);
  LabelControl := AddLabel('运行环境', Left, Row, Span);
  LabelControl.Font.Style := [fsBold];
  Row := Row + ScaleY(25);
  AddLabel('Microsoft .NET Framework 4.8 或更高版本', Left, Row, Span - ScaleX(103));
  NetStatus := AddLabel('', Left + Span - ScaleX(99), Row, ScaleX(99));
  Row := Row + ScaleY(24);
  AddLabel('Microsoft Edge WebView2', Left, Row, Span - ScaleX(103));
  WebStatus := AddLabel('', Left + Span - ScaleX(99), Row, ScaleX(99));
  Readiness(NetStatus, HasFramework);
  Readiness(WebStatus, HasWebView);
  Row := Row + ScaleY(34);
  DesktopCheck := AddOption('创建桌面快捷方式', Left, Row, Col, GetPreviousData('Desktop','1') = '1');
  LaunchCheck := AddOption('安装完成后打开立传', Left+Col, Row, Col, True);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectDir then begin
    WizardForm.PageNameLabel.Font.Color := $00444807;
    Readiness(NetStatus, HasFramework);
    Readiness(WebStatus, HasWebView);
    if Upgrade then WizardForm.NextButton.Caption := '更新安装'
    else WizardForm.NextButton.Caption := '立即安装';
  end;
end;

function TargetIssue(const Folder: String): String;
var
  Prefix: String;
  Current, Incoming: Int64;
begin
  Result := '';
  Prefix := AddBackslash(Folder);
  if FileExists(Prefix + 'LiChuan.sqlite3') or FileExists(Prefix + '立传.sqlite3') or FileExists(Prefix + '帧库.sqlite3') then begin
    Result := '这里是素材库。请为立传程序选择另一个独立文件夹。';
    Exit;
  end;
  if Upgrade then begin
    if not PathSame(RemoveBackslashUnlessRoot(Folder), RemoveBackslashUnlessRoot(ExistingDir)) then begin
      Result := '请在原位置更新立传。如需更换安装目录，请先卸载原安装版，素材库会保留。';
      Exit;
    end;
    if GetPackedVersion(Prefix + '立传.exe', Current) and StrToVersion('{#Version}.0',Incoming) then
      if ComparePackedVersion(Current, Incoming) > 0 then
        Result := '这台电脑已经安装了更新的立传。请使用同版本或更新的安装包。';
  end else if FileExists(Prefix + '立传.exe') or DirExists(Prefix + '_internal') or DirExists(Prefix + 'tools') or
              FileExists(Prefix + 'unins000.exe') or FileExists(Prefix + '使用说明.txt') or DirExists(Prefix + '第三方许可') then begin
    Result := '此目录中已有程序或同名文件。请选择新文件夹，旧版和已有资料会保留。';
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var Issue: String;
begin
  Result := True;
  if CurPageID <> wpSelectDir then Exit;
  Issue := TargetIssue(WizardDirValue);
  if Issue <> '' then begin
    Log(Issue);
    SuppressibleMsgBox(Issue, mbError, MB_OK, IDOK);
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := TargetIssue(ExpandConstant('{app}'));
  if Result <> '' then Exit;
  if CheckForMutexes('{#MutexName}') then begin
    Result := '正在运行立传。请保存作品并关闭立传，然后重试。';
    Exit;
  end;
  try
    Result := EnsureRuntime(True, NeedsRestart);
    if Result = '' then Result := EnsureRuntime(False, NeedsRestart);
  except
    Result := GetExceptionMessage;
  end;
  if Result <> '' then Log('Runtime setup stopped: ' + Result);
end;
