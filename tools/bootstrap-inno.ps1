# Install a private, pinned compiler under .build, never machine-wide.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$cache = Join-Path $root '.build'
New-Item -Path $cache -ItemType Directory -Force | Out-Null
$dest = Join-Path $cache 'Inno'
$file = Join-Path $cache 'innosetup-6.7.4.exe'
$hash = 'A549929319F9120716677C685535CA4671E4B937B5FDC87E2585F32D8EB30E8C'
if (-not (Test-Path -LiteralPath $file)) {
    Invoke-WebRequest -Uri 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' -OutFile $file
}
if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $hash) { throw 'Compiler checksum mismatch' }
$sig = Get-AuthenticodeSignature -LiteralPath $file
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=Pyrsys B\.V\.') { throw 'Compiler signature rejected' }
$params = @('/PORTABLE=1','/CURRENTUSER','/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOICONS',('/DIR="' + $dest + '"'))
$setup = Start-Process -FilePath $file -ArgumentList $params -WindowStyle Hidden -Wait -PassThru
if ($setup.ExitCode -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $dest 'ISCC.exe'))) {
    throw 'Could not prepare Inno Setup'
}
