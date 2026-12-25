# Run with Windows PowerShell and matching signed dev downloads. No game install is modified.
param(
    [Parameter(Mandatory = $true)][string]$Executable,
    [Parameter(Mandatory = $true)][string]$Archive,
    [Parameter(Mandatory = $true)][string]$Manifest
)
$ErrorActionPreference = 'Stop'
$assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Executable).Path))
$dlcType = $assembly.GetType("ChmLauncher.Dlc", $true)
$build = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
$release = [Activator]::CreateInstance($assembly.GetType("ChmLauncher.Updates+Release", $true))
$release.buildId = $build.buildId
$release.signature = $build.signature
$zip = (Resolve-Path -LiteralPath $Archive).Path
if ($release.buildId -notmatch '-dev$') { throw 'Use a dev update manifest.' }
$root = Join-Path ([IO.Path]::GetTempPath()) ('chm-observer-' + [Guid]::NewGuid().ToString('N'))
$game = Join-Path $root 'Assets\DLC'
$target = Join-Path $game 'GameObserver'
$other = Join-Path $game 'CHMObserver'
$work = Join-Path $root '.chm-launcher'
function Assert-Refused([scriptblock]$action) {
    try { & $action } catch { return }
    throw 'Unsafe observer operation accepted.'
}
try {
    [IO.Directory]::CreateDirectory($game) | Out-Null
    $dlc = $dlcType.GetConstructor([type[]]@([string])).Invoke([object[]]@([string]$root))
    $dlc.InstallObserver($zip, $release)
    $expected = $build.buildId -replace '-dev$', '-bnw-observer'
    if ($dlc.ObserverBuild -ne $expected -or $dlc.Exists) { throw 'Observer-only install failed.' }
    $dlc.Install($zip, $release, $false)
    if ($dlc.ObserverBuild -ne $expected -or $dlc.Current -ne $release.buildId) { throw 'CHM install failed.' }
    $note = Join-Path $target 'personal.txt'
    [IO.File]::WriteAllText($note, "test")
    $release.signature = [Convert]::ToBase64String((New-Object byte[] 256))
    Assert-Refused { $dlc.InstallObserver($zip, $release) }
    $release.signature = $build.signature
    $release.buildId = '99.0.0-build1-dev'
    Assert-Refused { $dlc.InstallObserver($zip, $release) }
    $release.buildId = $build.buildId
    [IO.Directory]::CreateDirectory($other) | Out-Null
    $manifestPath = Join-Path $other 'CHMObserver.Civ5Pkg'
    [IO.File]::WriteAllText($manifestPath, 'existing')
    Assert-Refused { $dlc.InstallObserver($zip, $release) }
    if (![IO.File]::Exists($note)) { throw 'An unsuccessful install modified the previous DLC.' }
    [IO.File]::Delete($manifestPath)
    $dlc.InstallObserver($zip, $release)
    if (![IO.Directory]::GetFiles($work, 'personal.txt', [IO.SearchOption]::AllDirectories).Length) {
        throw 'The previous observer folder was not backed up.'
    }
    $dlc.RemoveObserver()
    if ($dlc.ObserverBuild -or $dlc.Current -ne $release.buildId) { throw 'Independent removal failed.' }
    [IO.Directory]::CreateDirectory($target) | Out-Null
    [IO.File]::WriteAllText($note, "unrelated")
    Assert-Refused { $dlc.InstallObserver($zip, $release) }
    Assert-Refused { $dlc.RemoveObserver() }
    if ([IO.File]::ReadAllText($note) -ne 'unrelated') { throw 'Unknown directory changed.' }
    Write-Output 'Observer-only install, concurrent CHM, invalid signature and version, conflict, preservation and removal passed.'
} finally {
    if ([IO.Directory]::Exists($root) -and (Resolve-Path -LiteralPath $root).Path -eq $root -and
        [IO.Path]::GetDirectoryName($root) -eq [IO.Path]::GetTempPath().TrimEnd('\') -and
        [IO.Path]::GetFileName($root) -match '^chm-observer-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $root -Recurse -Force
    }
}
