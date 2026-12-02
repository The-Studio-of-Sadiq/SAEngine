<#
.SYNOPSIS
  Makes the verification pack's Revit-exported IFC sample (issue #299) with Revit 2027.

.DESCRIPTION
  Builds revit-addin/SAEngine.IfcSample, registers it for this run only (a .addin file in the
  user's Revit 2027 add-ins folder, removed afterwards), starts Revit with
  SAENGINE_IFC_SAMPLE_OUT set, waits for the add-in to model the building, export IFC2X3 and
  IFC4, closes that Revit, then copies the two files to python/src/saengine/verification/data.
  Revit asks once whether to load the unsigned add-in: answer "Load Once".

.PARAMETER Work
  A scratch folder for the build and the export (default: a new folder under %TEMP%).
#>
param([string]$Work = (Join-Path $env:TEMP "saengine-revit-ifc-sample"))

$ErrorActionPreference = 'Stop'
$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$revit = Join-Path $env:ProgramW6432 'Autodesk\Revit 2027\Revit.exe'
if (-not (Test-Path $revit)) { throw "Revit 2027 is not installed ($revit)." }
if (Get-Process Revit -ErrorAction SilentlyContinue | Where-Object { -not $_.HasExited }) { throw 'Close Revit first.' }

$bin = Join-Path $Work ('bin-' + (Get-Date -Format 'yyyyMMddHHmmss')) # a DLL Revit loaded stays locked
$out = Join-Path $Work 'out'
New-Item -ItemType Directory -Force $bin, $out | Out-Null
Remove-Item (Join-Path $out '*') -Force -ErrorAction SilentlyContinue
dotnet build (Join-Path $repo 'revit-addin\SAEngine.IfcSample\SAEngine.IfcSample.csproj') -c Release -o $bin | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'The add-in did not build.' }

$addins = Join-Path $env:APPDATA 'Autodesk\Revit\Addins\2027'
New-Item -ItemType Directory -Force $addins | Out-Null
$manifest = Join-Path $addins 'SAEngine.IfcSample.addin'
@"
<?xml version="1.0" encoding="utf-8" standalone="no"?>
<RevitAddIns>
  <AddIn Type="DBApplication">
    <Name>SAEngine IFC sample</Name>
    <Assembly>$(Join-Path $bin 'SAEngine.IfcSample.dll')</Assembly>
    <AddInId>3B6C1E52-9A4F-4D8B-8E27-6F1D0C9A5B34</AddInId>
    <FullClassName>SAEngine.IfcSample.SampleApp</FullClassName>
    <VendorId>SAEN</VendorId>
    <VendorDescription>SAEngine contributors (MIT Licence)</VendorDescription>
  </AddIn>
</RevitAddIns>
"@ | Set-Content -Encoding utf8 $manifest

try {
    $env:SAENGINE_IFC_SAMPLE_OUT = $out
    $started = Get-Date
    Start-Process $revit | Out-Null # a launcher: Revit itself is another process
    $deadline = $started.AddMinutes(15)
    $result = { (Test-Path (Join-Path $out 'done.txt')) -or (Test-Path (Join-Path $out 'error.txt')) }
    while (-not (& $result) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 5 }
    Start-Sleep -Seconds 2
    # Close the Revit this run started (no project of the user's is open in it).
    Get-Process Revit -ErrorAction SilentlyContinue | Where-Object { $_.StartTime -ge $started } |
        ForEach-Object { taskkill /PID $_.Id /T /F | Out-Null }
    if (-not (& $result)) { throw 'Revit did not finish within 15 minutes.' }
} finally {
    Remove-Item $manifest -Force -ErrorAction SilentlyContinue
    Remove-Item Env:\SAENGINE_IFC_SAMPLE_OUT -ErrorAction SilentlyContinue
}

if (Test-Path (Join-Path $out 'error.txt')) { throw (Get-Content -Raw (Join-Path $out 'error.txt')) }
if (-not (Test-Path (Join-Path $out 'done.txt'))) { throw 'Revit closed without exporting.' }
$data = Join-Path $repo 'python\src\saengine\verification\data'
foreach ($name in 'saengine-revit-sample-ifc2x3.ifc', 'saengine-revit-sample-ifc4.ifc') {
    Copy-Item (Join-Path $out $name) (Join-Path $data $name) -Force
}
Get-Content (Join-Path $out 'done.txt')
