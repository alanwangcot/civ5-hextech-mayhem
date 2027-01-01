# Run with Windows PowerShell, a loopback launcher and launcher/server/reports.py on that port.
param([Parameter(Mandatory = $true)][string]$Executable, [Parameter(Mandatory = $true)][string]$Work)
$ErrorActionPreference = 'Stop'
$assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Executable).Path))
$any = [Reflection.BindingFlags]'Instance, Static, Public, NonPublic'
$origin = $assembly.GetType('ChmLauncher.Updates').GetField('Origin', $any).GetValue($null)
if ($origin.Host -ne '127.0.0.1') { throw 'Use a local test build' }
$workDir = (New-Item -ItemType Directory -Path $Work).FullName
$fixture = Join-Path $workDir 'CivilizationV_DX11.exe'
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x86 "/out:$fixture" "$PSScriptRoot\FrozenWindow.cs"
if ($LASTEXITCODE) { throw 'Failed to compile test fixture' }

# Avoid all launcher startup actions, Steam, the real profile and the player's settings.
$type = $assembly.GetType('ChmLauncher.Launcher')
$launcher = [Runtime.Serialization.FormatterServices]::GetUninitializedObject($type)
$settingsType = $assembly.GetType('ChmLauncher.Settings')
$settings = [Activator]::CreateInstance($settingsType, $true)
$settingsFile = Join-Path $workDir 'settings.json'
$type.GetField('data', $any).SetValue($launcher, $workDir)
$type.GetField('state', $any).SetValue($launcher, [Activator]::CreateInstance($assembly.GetType('ChmLauncher.LauncherState'), $true))
$type.GetField('settings', $any).SetValue($launcher, $settings)
$type.GetField('show', $any).SetValue($launcher, [Delegate]::CreateDelegate([Action], [Threading.Thread].GetMethod('MemoryBarrier')))
if ($null -ne $settings.hangReports) { throw 'First launch should ask' }
foreach ($answer in $false, $true) {
    $settings.hangReports = $answer
    $type.GetMethod('SaveSettings', $any).Invoke($launcher, @())
    if ($settingsType::Read($settingsFile).hangReports -ne $answer) { throw 'Consent did not persist' }
}
if ($settings.automaticReports) { throw 'Crash log consent should be separate' }
$isNew = $assembly.GetType('ChmLauncher.Steam').GetMethod('IsNewGame', $any)
$now = [DateTime]::UtcNow
$gamePath = [IO.Path]::Combine($workDir, 'CivilizationV_DX11.exe')
if (!$isNew.Invoke($null, @($workDir, $gamePath, $now, $now.AddSeconds(-1)))) { throw 'New launch missed' }
if ($isNew.Invoke($null, @($workDir, $gamePath, $now, $now.AddSeconds(1)))) { throw 'Already running game' }
if ($isNew.Invoke($null, @($workDir, $Executable, $now, $now))) { throw 'Unrelated application' }
$game = Start-Process -FilePath $fixture -PassThru -WindowStyle Hidden
try {
    for ($i=0; $i -lt 50 -and !$game.MainWindowHandle; ++$i) {
        Start-Sleep -Milliseconds 100
        $game.Refresh()
    }
    if (!$game.MainWindowHandle) { throw 'No test window' }
    $watch = $type.GetMethod('WatchHangs', $any).Invoke($launcher, @($game.PSObject.BaseObject, '1.0.22'))
    $file = [IO.Path]::Combine($workDir, 'last-hang.mdmp')
    if ($watch.Wait(15000) -or [IO.File]::Exists($file)) { throw 'Captured a short stall' }
    if (!$watch.Wait(60000)) { throw 'Monitor did not return when the game exited' }
    $state = $type.GetField('state', $any).GetValue($launcher)
    Write-Output $state.status
    if (![IO.File]::Exists($file) -or [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($file),0,4) -ne 'MDMP') {
        throw 'No Windows minidump'
    }
    $queue = [IO.Path]::Combine($workDir, 'hang-reports')
    if (@(Get-ChildItem -LiteralPath $queue -File).Count) { throw 'No receipt for hang report' }
    $settings.hangReports = $false
    $reports = $assembly.GetType('ChmLauncher.BugReport')
    if (!$reports.GetMethod('QueueHang',$any).Invoke($null, @('1.0.22', $file, $queue))) { throw 'Queue failed' }
    $type.GetMethod('RetryReports',$any).Invoke($launcher,@($true))
    if (@(Get-ChildItem -LiteralPath $queue -File).Count -ne 1) { throw 'Opt-out should prevent retries' }
    Write-Output 'Passed consent persistence, hung window, minidump, receipt and opt-out'
} finally { $game.Dispose() }
