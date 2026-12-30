# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
# Open the CHM administrator panel through SSH. Keep this window open while you use the panel.
# The key it uses can open the panel and nothing else on the server.
param([string]$Key = (Join-Path (Join-Path $HOME '.ssh') 'chm-panel'))
$ErrorActionPreference = 'Stop'

$settings = Join-Path $PSScriptRoot 'server.txt'
if (!(Test-Path -LiteralPath $settings)) {
    $name = (Read-Host 'Server address (asked once)').Trim()
    if ($name -notmatch '\A[A-Za-z0-9.-]+\z') { Write-Host 'That is not a server address.'; exit 1 }
    [IO.File]::WriteAllText($settings, $name)
}
$server = [IO.File]::ReadAllText($settings).Trim()
if ($server -notmatch '\A[A-Za-z0-9.-]+\z') { Write-Host "Write only the server address in $settings"; exit 1 }

if (!(Test-Path -LiteralPath $Key)) {
    Write-Host 'Making the key for the panel. A passphrase is optional. If you set one, you type it each time.'
    & ssh-keygen.exe -t ed25519 -f $Key -C chm-panel
    if ($LASTEXITCODE -ne 0) { exit 1 }
    Write-Host ''
    Write-Host 'Now let the server accept it. Run these two commands with your usual server access:'
    Write-Host "  scp `"$Key.pub`" root@${server}:/root/chm-panel.pub"
    Write-Host "  ssh root@$server chm-match key /root/chm-panel.pub"
    Write-Host 'Then double-click CHM Panel again.'
    exit 1
}

$start = [Diagnostics.ProcessStartInfo]::new('ssh.exe')
$start.Arguments = "-T -i `"$Key`" -o IdentitiesOnly=yes -o ExitOnForwardFailure=yes -o ConnectTimeout=15 " +
    "-o ServerAliveInterval=30 -o ServerAliveCountMax=4 -L 127.0.0.1:8091:127.0.0.1:8091 chm-panel@$server"
$start.UseShellExecute = $false
$start.RedirectStandardOutput = $true
Write-Host "Connecting to $server..."
$ssh = [Diagnostics.Process]::Start($start)
$link = $ssh.StandardOutput.ReadLine()
if ($link -notmatch '\Ahttp://127\.0\.0\.1:8091/#[A-Za-z0-9_-]+\z') {
    $ssh.WaitForExit()
    Write-Host 'The panel did not open. Close any other CHM Panel window, then check the message above.'
    exit 1
}
Start-Process $link
Write-Host 'The panel is open in your browser. Close this window when you are done.'
$ssh.WaitForExit()
Write-Host 'The connection has closed.'
exit 1
