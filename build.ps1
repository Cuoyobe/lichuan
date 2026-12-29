param(
    [string]$BuildRoot = (Join-Path $PSScriptRoot "build"),
    [string]$ToolDirectory = (Join-Path $PSScriptRoot "tools"),
    [switch]$MakePortable,
    [string]$SigningThumbprint
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$version = '2.7.0'
$BuildRoot = [IO.Path]::GetFullPath($BuildRoot)
$ToolDirectory = (Resolve-Path -LiteralPath $ToolDirectory).Path
$toolHashes = @{
    'ffmpeg.exe' = 'ed8f66cb877087a96f5bbb40a2944f0e764f2ad8870d5cb647360d912e62bc07'
    'ffprobe.exe' = 'df0199f606faa88e9ad192732a7c3987acfb647663534c297772e17730611a08'
}
foreach($name in $toolHashes.Keys){
    if((Get-FileHash -LiteralPath (Join-Path $ToolDirectory $name) -Algorithm SHA256).Hash -ne $toolHashes[$name]){
        throw "Unexpected $name. Please run py -3.10 build-support/acquire_tools.py."
    }
}
$dist = Join-Path $BuildRoot 'dist'
$app = Join-Path $dist '立传'
if(Test-Path -LiteralPath $app){throw "Build directory in use. Choose an empty -BuildRoot for a clean build: $app"}
New-Item -ItemType Directory -Force -Path $BuildRoot | Out-Null
py -3.10 -m PyInstaller --distpath $dist --workpath (Join-Path $BuildRoot 'pyi') --specpath $PSScriptRoot --onedir --windowed --noupx --name '立传' --version-file 'version.txt' --icon 'ui\app.ico' --add-data 'ui;ui' --collect-all 'pythonnet' --collect-all 'clr_loader' --collect-all 'webview' --hidden-import '_cffi_backend' --exclude-module 'tkinter' --exclude-module 'PyQt5' --exclude-module 'PyQt6' --exclude-module 'PySide6' --exclude-module 'PySide2' --exclude-module 'imageio_ffmpeg' --exclude-module 'gi' --exclude-module 'cefpython3' --exclude-module 'win32com' 'lichuan.py'
if($LASTEXITCODE -ne 0){throw 'Application build failed.'}
if((Get-Item -LiteralPath (Join-Path $app '立传.exe')).VersionInfo.ProductVersion -ne $version){throw 'Product version mismatch.'}
$lic=Join-Path $app '第三方许可'
$tools=Join-Path $app 'tools'
New-Item -ItemType Directory -Path $lic,$tools | Out-Null
foreach ($name in @('ffmpeg.exe','ffprobe.exe','LICENSE','README.txt')){
    Copy-Item -LiteralPath (Join-Path $ToolDirectory $name) -Destination $tools
}
foreach ($name in @('notices.txt','konva-license.txt','lucide-license.txt')){
    Copy-Item -LiteralPath (Join-Path 'ui' $name) -Destination $lic
}
Copy-Item -LiteralPath '创作工具许可说明.txt' -Destination (Join-Path $lic '创作工具.txt')
Copy-Item -LiteralPath '使用说明.txt' -Destination $app
if($SigningThumbprint){
    & (Join-Path $PSScriptRoot 'build-support\sign.ps1') -Path (Join-Path $app '立传.exe') -Thumbprint $SigningThumbprint -Version $version
}
if($MakePortable){
    py -3.10 -m zipfile -c (Join-Path $BuildRoot "立传_${version}_x64-portable.zip") $app
    if($LASTEXITCODE -ne 0){throw 'Portable build failed.'}
}
Write-Host "Application ready: $app"
