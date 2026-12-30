# Build an isolated multiplayer edition. Public launcher builds do not include these sources.
[CmdletBinding()]
param([switch] $Player)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").Path
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$out = Join-Path $repo 'build\mp-session'
if ($Player) { $out = Join-Path $repo 'build\mp-player' }
New-Item -ItemType Directory -Force -Path $out | Out-Null
$sources = Get-ChildItem -LiteralPath "$repo\launcher" -File -Filter '*.cs' | ForEach-Object FullName
$sources += "$repo\launcher\Multiplayer\AssignedGame.cs"
$sources += "$repo\launcher\Multiplayer\MatchInvitation.cs"
$network = @("$repo\launcher\Multiplayer\MatchSession.cs", "$repo\launcher\Multiplayer\MatchInvitation.cs",
    "$PSScriptRoot\FixedChoice.cs", "/resource:$PSScriptRoot\choice_fields.txt,choice_fields.txt",
    "$PSScriptRoot\SeatChannel.cs", "$PSScriptRoot\GameLink.cs", "$PSScriptRoot\GameTurnLink.cs")
$refs = 'System.Windows.Forms','System.Drawing','System.Xml.Linq','System.Web.Extensions','System.IO.Compression' |
    ForEach-Object { "/reference:$framework\$_.dll" }
$assets = Join-Path $repo 'launcher\assets'
$resources = @("/resource:$assets\opencc\TSCharacters.txt,TSCharacters.txt",
    "/resource:$assets\opencc\STCharacters.txt,STCharacters.txt", "/resource:$assets\LauncherEnglish.tsv,LauncherEnglish.tsv",
    "/resource:$assets\opencc\LICENSE,OpenCC-LICENSE", "/resource:$repo\LICENSE,LICENSE")
$flags = @('/nologo','/platform:anycpu','/codepage:65001','/optimize+','/warnaserror+')
if ($Player) {
    $sources += "$repo\launcher\Multiplayer\ServerPlay.cs"
    $flags += '/define:CHM_PLAYER'
    $resources += "/win32manifest:$repo\launcher\launcher.manifest", "/win32icon:$assets\hextech.ico",
        "/resource:$assets\hextech.ico,hextech.ico", "/resource:$assets\campaign.jpg,campaign.jpg"
    & "$framework\csc.exe" @flags /target:winexe /main:ChmLauncher.Launcher "/out:$out\CHM-Play.exe" @resources @refs @sources
    if ($LASTEXITCODE) { throw "Player launcher build failed." }
    & "$framework\csc.exe" @flags /target:exe "/out:$out\CHM-Network.exe" "/reference:$framework\System.Web.Extensions.dll" @network
    if ($LASTEXITCODE) { throw "Player network helper build failed." }
    $setup = @("$repo\launcher\Brand.cs", "$repo\launcher\Locale.cs", "$repo\launcher\Steam.cs", "$PSScriptRoot\PlayerSetup.cs")
    & "$framework\csc.exe" @flags /target:winexe "/out:$out\CHM-Setup.exe" @resources @refs @setup
    if ($LASTEXITCODE) { throw "Private player setup build failed." }
    Write-Output "$out\CHM-Play.exe", "$out\CHM-Network.exe", "$out\CHM-Setup.exe"
    return
}
$sources += "$repo\launcher\Multiplayer\MatchSession.cs", "$PSScriptRoot\SeatChannel.cs",
    "$PSScriptRoot\LauncherProbe.cs", "$PSScriptRoot\LauncherMission.cs", "$PSScriptRoot\LauncherReceipt.cs", "$PSScriptRoot\LauncherTurn.cs"
& "$framework\csc.exe" @flags /target:exe /main:ChmLauncher.Launcher "/out:$out\CHM-Match-Test.exe" @resources @refs @sources
if ($LASTEXITCODE) { throw "Private launcher build failed." }
Write-Output "$out\CHM-Match-Test.exe"

# A distinct entry point. Only the private transport and server protocol are linked.
& "$framework\csc.exe" @flags /target:exe "/out:$out\CHM-Network-Test.exe" "/reference:$framework\System.Web.Extensions.dll" @network "$PSScriptRoot\PickDrift.cs"
if ($LASTEXITCODE) { throw "Network helper build failed." }
Write-Output "$out\CHM-Network-Test.exe"
