# Run the registry-free test variant only. Never touch production shortcuts.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $root ('.build\smoke-' + [guid]::NewGuid().ToString('N'))
$setup = Join-Path $root '.build\release\Smoke.exe'
$log = Join-Path $root '.build\smoke-setup.log'
$params = @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOICONS',('/DIR="' + $target + '"'),('/LOG="' + $log + '"'))
$process = Start-Process -FilePath $setup -ArgumentList $params -WindowStyle Hidden -Wait -PassThru
if ($process.ExitCode -ne 0) { throw "Installer failed. Check $log" }
$exe = @(Get-ChildItem -Path (Join-Path $target 'versions\*\PhantomCam.exe') -File)
if ($exe.Count -ne 1) { throw 'Expected one isolated payload' }
$report = Join-Path $target 'selftest.json'
$check = Start-Process -FilePath $exe[0].FullName -ArgumentList @('--self-test','--report',('"' + $report + '"')) -WindowStyle Hidden -Wait -PassThru
if ($check.ExitCode -ne 0) { throw "Installed self-test failed. See $report" }
$result = Get-Content -Raw -LiteralPath $report | ConvertFrom-Json
if ($result.ok -ne $true -or $result.camera_opened -ne $false) { throw 'Unexpected installed self-test result' }
$result | Select-Object build, ok, camera_opened, models_loaded, Crow, Dove, Portal, Particles
