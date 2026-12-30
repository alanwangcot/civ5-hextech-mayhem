# Exercise the launcher session using in-memory game and transport callbacks.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path -LiteralPath "$PSScriptRoot\..\..").Path
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$out = Join-Path $repo 'build\mp-session-tests'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$sources = "$repo\launcher\Multiplayer\MatchSession.cs", "$PSScriptRoot\MatchSessionTests.cs",
    "$repo\launcher\Multiplayer\MatchInvitation.cs", "$PSScriptRoot\SeatChannel.cs",
    "$PSScriptRoot\FixedChoice.cs", "/resource:$PSScriptRoot\choice_fields.txt,choice_fields.txt"
& "$framework\csc.exe" /nologo /codepage:65001 /warnaserror+ "/reference:$framework\System.Web.Extensions.dll" "/out:$out\MatchSessionTests.exe" @sources
if ($LASTEXITCODE) { throw "Match session test build failed." }
& "$out\MatchSessionTests.exe"
if ($LASTEXITCODE) { throw "Match session tests failed." }
