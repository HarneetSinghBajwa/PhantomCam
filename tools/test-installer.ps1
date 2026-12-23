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
$version = $exe[0].Directory.Name
$inventory = Join-Path $root ".build\release\PhantomCam-$version-inventory.json"
$manifest = Get-Content -LiteralPath $inventory -Raw -Encoding UTF8 | ConvertFrom-Json
if ($manifest.version -ne $version) { throw 'Installer version does not match inventory' }
$expected = @{}
foreach ($item in $manifest.payload) { $expected.Add($item.path, $item.sha256) }
$expected.Add('_internal/licenses/InnoSetup.txt', (Get-FileHash -LiteralPath (Join-Path $root '.build\Inno\license.txt')).Hash)
$base = $exe[0].DirectoryName
$files = @(Get-ChildItem -LiteralPath $base -Force -Recurse -File)
foreach ($file in $files) {
    $relative = $file.FullName.Substring($base.Length + 1).Replace('\','/')
    if ($expected[$relative] -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
        throw "Unexpected or altered installed file: $relative"
    }
    $expected.Remove($relative)
}
if ($expected.Count -ne 0) { throw 'Files missing after installation' }
Write-Host "Verified $($files.Count) installed files"
$report = Join-Path $target 'selftest.json'
$check = Start-Process -FilePath $exe[0].FullName -ArgumentList @('--self-test','--report',('"' + $report + '"')) -WindowStyle Hidden -Wait -PassThru
if ($check.ExitCode -ne 0) { throw "Installed self-test failed. See $report" }
$result = Get-Content -Raw -LiteralPath $report | ConvertFrom-Json
if ($result.ok -ne $true -or $result.camera_opened -ne $false -or $result.frames_published -ne 0 -or
        $result.build -ne $version -or $result.models_loaded -ne $true) { throw 'Unexpected installed self-test result' }
foreach ($effect in @('Crow','Dove','Portal','Particles')) {
    if ($result.$effect -ne 'passed') { throw "Installed effect failed: $effect" }
}
$result | Select-Object build, ok, camera_opened, models_loaded, Crow, Dove, Portal, Particles
