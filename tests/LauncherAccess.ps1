# Exercise localized errors in a compiled launcher without changing file permissions.
param([Parameter(Mandatory = $true)][string]$Executable)
$ErrorActionPreference = 'Stop'
$assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Executable).Path))
$access = $assembly.GetType('ChmLauncher.WindowsAccess', $true)
$locale = $assembly.GetType('ChmLauncher.Locale', $true)
$flags = [Reflection.BindingFlags]'Static, NonPublic'
$describe = $access.GetMethod('Describe', $flags)
$step = $access.GetMethod('ModStep', $flags).Invoke($null, @('--install-match'))
$locale::Select('en')
foreach ($errorCase in [UnauthorizedAccessException]::new('denied'), [ComponentModel.Win32Exception]::new(5)) {
    $message = $describe.Invoke($null, @($step, $errorCase))
    if (!$message.Contains('Install the match build') -or !$message.Contains($errorCase.Message)) { throw $message }
}
$other = [ComponentModel.Win32Exception]::new(1223)
if ($describe.Invoke($null, @($step, $other)) -ne $other.Message) { throw 'UAC cancellation misreported' }
$locale::Select('zh-Hant')
if (!$describe.Invoke($null, @($step, [UnauthorizedAccessException]::new())).Contains('安裝對局版本')) {
    throw 'Missing traditional Chinese step'
}
$locale::Select('zh-Hans')
if (!$describe.Invoke($null, @($step, [UnauthorizedAccessException]::new())).Contains('安装对局版本')) {
    throw 'Missing simplified Chinese step'
}
Write-Output 'Passed Windows denial, managed access error, UAC cancellation and all three languages'
