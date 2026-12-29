param(
    [string]$BuildRoot = (Join-Path $PSScriptRoot '..\build'),
    [string]$Compiler,
    [string]$Redist,
    [string]$Destination,
    [string]$SigningThumbprint
)
$ErrorActionPreference = 'Stop'
$BuildRoot = [IO.Path]::GetFullPath($BuildRoot)
$src = Split-Path -Parent $PSScriptRoot
$payload = Join-Path $BuildRoot 'dist\立传'
if(!$Redist){$Redist = Join-Path $BuildRoot 'redist'}
if(!$Destination){$Destination = $BuildRoot}
if(!$Compiler){
    $Compiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
    if(!(Test-Path -LiteralPath $Compiler)){$Compiler=(Get-Command ISCC.exe -ErrorAction Stop).Source}
}
if(!(Test-Path -LiteralPath $Compiler -PathType Leaf)){throw 'Inno Setup 6.7.3 (ISCC.exe) is required.'}
foreach($name in @('立传.exe','_internal\ui\index.html','_internal\python310.dll','tools\ffmpeg.exe','tools\ffprobe.exe','使用说明.txt','第三方许可\创作工具.txt')){
    if(!(Test-Path -LiteralPath (Join-Path $payload $name) -PathType Leaf)){throw "Missing $name. Run build.ps1 first."}
}
$version = (Get-Item -LiteralPath (Join-Path $payload '立传.exe')).VersionInfo.ProductVersion
if($version -ne '2.7.0'){throw "Unexpected version $version"}
if($SigningThumbprint){
    & (Join-Path $src 'build-support\sign.ps1') -Path (Join-Path $payload '立传.exe') -Thumbprint $SigningThumbprint -Version $version -VerifyOnly
}
$Redist = [IO.Path]::GetFullPath($Redist)
$Destination = [IO.Path]::GetFullPath($Destination)
New-Item -ItemType Directory -Force -Path $Redist,$Destination | Out-Null
function Get-LiChuanRuntimeSetup([string]$Name, [string]$Uri, [string]$Description) {
    $p = Join-Path $Redist $Name
    if(!(Test-Path -LiteralPath $p -PathType Leaf)){
        Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $p -MaximumRedirection 12
    }
    $sig = Get-AuthenticodeSignature -LiteralPath $p
    $info = (Get-Item -LiteralPath $p).VersionInfo
    if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '^CN=Microsoft Corporation,' -or $info.FileDescription -notlike $Description){
        throw "Invalid Microsoft signature or file description: $Name"
    }
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash
    Write-Host $Name $info.ProductVersion 'Microsoft Authenticode OK' $hash
    return $hash
}
$net = Get-LiChuanRuntimeSetup 'ndp48-web.exe' 'https://go.microsoft.com/fwlink/?LinkId=2085155' 'Microsoft .NET Framework 4.8*'
$edge = Get-LiChuanRuntimeSetup 'MicrosoftEdgeWebview2Setup.exe' 'https://go.microsoft.com/fwlink/p/?LinkId=2124703' 'Microsoft Edge*'
# Reuse the application's Windows icon in the wizard header.
Add-Type -AssemblyName System.Drawing
$logo=Join-Path $BuildRoot 'logo.png'
$ico=[Drawing.Icon]::new((Join-Path $src 'ui\app.ico'),256,256)
$bitmap=$ico.ToBitmap()
try {$bitmap.Save($logo,[Drawing.Imaging.ImageFormat]::Png)} finally {$bitmap.Dispose();$ico.Dispose()}
& $Compiler '/Qp' "/DVersion=$version" "/DPayload=$payload" "/DRedist=$Redist" "/DNetHash=$net" "/DWebHash=$edge" "/DLogo=$logo" "/O$Destination" (Join-Path $PSScriptRoot 'setup.iss')
if($LASTEXITCODE -ne 0){throw "ISCC failed ($LASTEXITCODE)"}
$setup=Join-Path $Destination ('立传_'+$version+'_x64-setup.exe')
if($SigningThumbprint){
    & (Join-Path $src 'build-support\sign.ps1') -Path $setup -Thumbprint $SigningThumbprint -Version $version -Setup
}
Get-FileHash -LiteralPath $setup -Algorithm SHA256 | Format-List
