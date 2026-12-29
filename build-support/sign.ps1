param(
    [Parameter(Mandatory=$true)][string]$Path,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{40}$')][string]$Thumbprint,
    [Parameter(Mandatory=$true)][string]$Version,
    [switch]$Setup,
    [switch]$VerifyOnly
)
$ErrorActionPreference='Stop'
$cert=Get-Item -LiteralPath "Cert:\CurrentUser\My\$Thumbprint"
if($cert.Subject -ne 'CN=cube' -or !$cert.HasPrivateKey -or $cert.NotAfter -lt (Get-Date)){
    throw 'The requested code-signing identity is unavailable or expired.'
}
$exe=(Resolve-Path -LiteralPath $Path).Path
if(!$VerifyOnly){
    # Never install the self-signed certificate as a trusted root. A local
    # chain error alone is not a substitute for checking the actual file.
    $null=Set-AuthenticodeSignature -LiteralPath $exe -Certificate $cert -HashAlgorithm SHA256 -IncludeChain Signer
}
& py -3.10 (Join-Path $PSScriptRoot 'release.py') verify $exe $Version $(if($Setup){'setup'}else{'app'})
if($LASTEXITCODE -ne 0){throw 'Pinned Authenticode verification failed.'}
Write-Host "Verified cube signature: $exe"
