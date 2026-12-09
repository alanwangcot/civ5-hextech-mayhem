param(
    [Parameter(Mandatory)][string]$Game,
    [Parameter(Mandatory)][string]$Profile,
    [switch]$ConfigureOnly
)
# Keep display and movement preferences local to the test profile.
$ErrorActionPreference = 'Stop'
$gamePath = (Resolve-Path -LiteralPath $Game).Path
$profilePath = [IO.Path]::GetFullPath($Profile)
$exe = Join-Path $gamePath 'CivilizationV_DX11.exe'
if (!$ConfigureOnly) {
    $running = Get-Process -Name CivilizationV_DX11 -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -eq $exe } | Select-Object -First 1
    if ($running) {
        (New-Object -ComObject WScript.Shell).AppActivate($running.Id) | Out-Null
        Write-Output ("Existing DX11 window, PID {0}" -f $running.Id)
        return
    }
}
if ($profilePath.TrimEnd('\') -eq $env:USERPROFILE.TrimEnd('\')) {
    throw 'Use a separate test profile.'
}
$settingsDir = Join-Path $profilePath "Documents/My Games/Sid Meier's Civilization 5"
$installedSettingsDir = Join-Path ([Environment]::GetFolderPath('MyDocuments')) "My Games/Sid Meier's Civilization 5"
[IO.Directory]::CreateDirectory($settingsDir) | Out-Null
function Set-TestSettings($fileName, $values) {
    $settings = Join-Path $settingsDir $fileName
    if (!(Test-Path -LiteralPath $settings)) {
        Copy-Item -LiteralPath (Join-Path $installedSettingsDir $fileName) -Destination $settings
    }
    $current = [IO.File]::ReadAllText($settings)
    foreach ($key in $values.Keys) {
        $pattern = "(?m)^$key[ \t]*=[ \t]*-?[0-9]+"
        if (![regex]::IsMatch($current,$pattern)) { throw "$fileName is missing $key" }
        $current = [regex]::Replace($current,$pattern,("$key = " + $values[$key]))
    }
    [IO.File]::WriteAllText($settings,$current,[Text.UTF8Encoding]::new($false))
}
# Let DX11 create the window and input viewport at the configured size.
Set-TestSettings 'GraphicsSettingsDX11.ini' @{FullScreen=0; WindowResX=1920; WindowResY=1080}
Set-TestSettings 'UserSettings.ini' @{
    SkipIntroVideo=1; SinglePlayerQuickMovementEnabled=1; MultiplayerQuickMovementEnabled=1
    TutorialLevel=-1; AdvisorLevel=-1; DisableAdvisorSpeech=1; AdvisorBadAttackInterrupt=0; AdvisorCityAttackInterrupt=0; NoTileRecommendations=1
}
if ($ConfigureOnly) { return }
if (!(Test-Path -LiteralPath $exe)) { throw "Could not find $exe" }
$launch = [Diagnostics.ProcessStartInfo]::new()
$launch.FileName = $exe
$launch.WorkingDirectory = $gamePath
$launch.UseShellExecute = $false
$launch.EnvironmentVariables['USERPROFILE'] = $profilePath
$launch.EnvironmentVariables['SteamAppId'] = '8930'
$launch.EnvironmentVariables['SteamGameId'] = '8930'
$launch.EnvironmentVariables['__COMPAT_LAYER'] = ($launch.EnvironmentVariables['__COMPAT_LAYER'] + ' HIGHDPIAWARE').Trim()
$gameProcess = [Diagnostics.Process]::Start($launch)
Write-Output ("DX11 PID {0}, profile {1}" -f $gameProcess.Id,$profilePath)
