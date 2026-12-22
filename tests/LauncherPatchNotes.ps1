# Run with Windows PowerShell against either or both compiled .NET Framework launchers.
param([Parameter(Mandatory = $true)][string[]]$Executable)
$ErrorActionPreference = 'Stop'
$sample = [IO.Path]::GetTempFileName()
try {
    foreach ($file in $Executable) {
        $assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $file).Path))
        $notes = $assembly.GetType('ChmLauncher.PatchNotes', $true)
        $dev = $assembly.GetType('ChmLauncher.Brand', $true).GetField('Route').GetRawConstantValue() -eq '/chm-dev'
        $bundled = $notes::Open($null, $null)
        $first = if ($dev) { '0.1.0-build26-dev' } else { '0.1.0-alpha58' }
        if ($bundled.entries[-1].id -ne $first) { throw "Missing Alpha 58 history in $file" }
        if (!$dev -and ($bundled.entries.preview -contains $true -or $bundled.entries.id -match '-dev$')) {
            throw 'Development notes leaked into the main launcher.'
        }

        # Both editions install into the same directory. A different channel or a rollback
        # must not replace the built-in notes with the other edition's history or an older copy.
        $newer = '99.0.0-alpha1'
        $other = '99.0.0-build1-dev'
        if ($dev) { $newer, $other = $other, $newer }
        $original = $bundled.entries[0].version
        $bundled.entries[0].version = 'Test update'
        foreach ($id in $other, $first, $newer) {
            $bundled.buildId = $id
            [IO.File]::WriteAllText($sample, ($bundled | ConvertTo-Json -Depth 10 -Compress))
            $loaded = $notes::Open($id, $sample)
            if (($loaded.entries[0].version -eq 'Test update') -ne ($id -eq $newer)) {
                throw "Wrong patch notes for installed build $id in $file"
            }
        }
        [IO.File]::WriteAllText($sample, '{')
        if ($notes::Open($newer, $sample).entries[0].version -ne $original) {
            throw 'Incomplete notes should fall back to the launcher.'
        }
        Write-Output "Passed offline, channel switch, rollback and newer DLC checks for $file"
    }
} finally {
    Remove-Item -LiteralPath $sample
}
