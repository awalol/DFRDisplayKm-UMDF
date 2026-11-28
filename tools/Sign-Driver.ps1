[CmdletBinding()]
param(
    [ValidateSet('x64', 'ARM64')][string]$Architecture = 'x64',
    [ValidateSet('Debug', 'Release')][string]$Configuration = 'Release',
    [string]$CertificateThumbprint,
    [string]$KitRoot = "${env:ProgramFiles(x86)}\Windows Kits\10",
    [string]$KitVersion
)
$ErrorActionPreference = 'Stop'
function Invoke-Checked([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Executable failed: $LASTEXITCODE" }
}
$repoRoot = Split-Path $PSScriptRoot -Parent
$package = Join-Path $repoRoot "build\DFRDisplayUmdf\$Architecture\$Configuration"
$dll = Join-Path $package 'DFRDisplayUmdf.dll'
if (!(Test-Path -LiteralPath $dll)) { throw 'Build the driver package first.' }
if (!$KitVersion) {
    $KitVersion = (Get-ChildItem (Join-Path $KitRoot 'Include') -Directory |
        Where-Object { $_.Name -match '^\d+\.\d+\.\d+\.\d+$' } |
        Sort-Object { [version]$_.Name } -Descending | Select-Object -First 1).Name
}
$signtool = Join-Path $KitRoot "bin\$KitVersion\x64\signtool.exe"
if ($CertificateThumbprint) {
    $certificate = Get-Item -LiteralPath "Cert:\CurrentUser\My\$CertificateThumbprint"
} else {
    $certificate = New-SelfSignedCertificate -Type CodeSigningCert `
        -Subject 'CN=DFRDisplay UMDF Development' -CertStoreLocation 'Cert:\CurrentUser\My' `
        -KeyAlgorithm RSA -KeyLength 3072 -HashAlgorithm SHA256 `
        -NotAfter (Get-Date).AddYears(2)
}
if (!$certificate.HasPrivateKey) { throw 'The signing certificate needs a private key.' }
Export-Certificate -Cert $certificate -FilePath (Join-Path $package 'DFRDisplayUmdf.cer') | Out-Null
Invoke-Checked $signtool @('sign', '/fd', 'SHA256', '/s', 'My', '/sha1',
    $certificate.Thumbprint, $dll)
# Regenerate catalog hashes after signing the DLL.
$os = if ($Architecture -eq 'ARM64') { '10_ARM64' } else { '10_X64' }
Invoke-Checked (Join-Path $KitRoot "bin\$KitVersion\x86\Inf2Cat.exe") @(
    "/driver:$package", "/os:$os", '/uselocaltime')
foreach ($catalog in Get-ChildItem -LiteralPath $package -Filter '*.cat') {
    Invoke-Checked $signtool @('sign', '/fd', 'SHA256', '/s', 'My',
        '/sha1', $certificate.Thumbprint, $catalog.FullName)
}
Write-Output "Signed package: $package"
Write-Output "Certificate thumbprint: $($certificate.Thumbprint)"
Write-Output 'The certificate has not been added to machine trust stores; the driver has not been installed.'
