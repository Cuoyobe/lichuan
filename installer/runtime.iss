// Detection is done in the same Windows account used to run the app.
const
  NetKey = 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full';
  EdgeKey = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  NetPackage = 'ndp48-web.exe';
  WebPackage = 'MicrosoftEdgeWebview2Setup.exe';
var
  Waiting: TOutputMarqueeProgressWizardPage;
  RestartAfterRuntime: Boolean;

function IsWebVersion(S: String): Boolean;
var V: Int64;
begin
  Result := StrToVersion(Trim(S), V);
  if Result then Result := (V > 0);
end;

function GoodNetVersion(R: Cardinal): Boolean;
begin
  Result := R >= 528040;
end;

function HasFramework: Boolean;
var R: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM32, NetKey, 'Release', R) and GoodNetVersion(R);
  if not Result then
    Result := RegQueryDWordValue(HKLM64, NetKey, 'Release', R) and GoodNetVersion(R);
end;

function HasWebView: Boolean;
var S: String;
begin
  Result := RegQueryStringValue(HKLM32, EdgeKey, 'pv', S) and IsWebVersion(S);
  if not Result then
    Result := RegQueryStringValue(HKCU, EdgeKey, 'pv', S) and IsWebVersion(S);
end;

function ComponentPresent(IsNet: Boolean): Boolean;
begin
  if IsNet then Result := HasFramework else Result := HasWebView;
end;

function StartRuntime(IsNet: Boolean; const PackageName, Expected: String; var Code: Integer): Boolean;
var Full: String;
begin
  Result := False;
  ExtractTemporaryFile(PackageName);
  Full := ExpandConstant('{tmp}\') + PackageName;
  if CompareText(GetSHA256OfFile(Full), Expected) <> 0 then
    RaiseException('安装组件校验失败。请重新获取完整的立传安装包。');
  if IsNet then
    Result := ShellExec('runas', Full, '/q /norestart', ExpandConstant('{tmp}'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code)
  else
    Result := Exec(Full, '/silent /install', ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, Code);
end;

function EnsureRuntime(IsNet: Boolean; var NeedsRestart: Boolean): String;
var Caption, PackageName, Digest: String;
    Code, I: Integer;
begin
  Result := '';
  if IsNet then begin
    Caption := '.NET Framework 4.8';
    PackageName := NetPackage;
    Digest := '{#NetHash}';
  end else begin
    Caption := 'Microsoft Edge WebView2';
    PackageName := WebPackage;
    Digest := '{#WebHash}';
  end;
  if ComponentPresent(IsNet) then begin
    Log('Ready, skipping bootstrapper: ' + Caption);
    Exit;
  end;
  Log('Missing, preparing bootstrapper: ' + Caption);
  Waiting.SetText('正在安装 ' + Caption, '正在从微软获取组件，请保持网络连接。');
  Waiting.Show;
  try
    Waiting.Animate;
    Code := 0;
    if not StartRuntime(IsNet, PackageName, Digest, Code) then begin
      Log('Bootstrapper could not start: ' + IntToStr(Code));
      if Code = 1223 then
        Result := '安装已取消。补装 ' + Caption + ' 需要管理员确认。请重新运行立传安装包。'
      else
        Result := '无法启动 ' + Caption + ' 安装程序。' + #13#10 + SysErrorMessage(Code);
      Exit;
    end;
    Log(Caption + ' returned ' + IntToStr(Code));
    if (Code = 3010) or (Code = 1641) then begin
      if ComponentPresent(IsNet) then RestartAfterRuntime := True
      else begin
        NeedsRestart := True;
        Result := '请先重启电脑，再打开立传安装包以完成 ' + Caption + ' 的配置。';
      end;
      Exit;
    end;
    { A concurrent update may have completed; use the actual installed state. }
    for I := 0 to 12 do begin
      if ComponentPresent(IsNet) then Exit;
      if Code <> 0 then Break;
      Sleep(250);
    end;
    Result := Caption + ' 未能安装。请检查网络连接和安装权限，再重新运行立传安装包。' + #13#10 + '返回代码 ' + IntToStr(Code);
    if Code = 0 then
      Result := Caption + ' 尚未就绪。请重启电脑后重新运行立传安装包。';
  finally
    Waiting.Hide;
  end;
end;

function NeedRestart(): Boolean;
begin
  Result := RestartAfterRuntime;
end;
