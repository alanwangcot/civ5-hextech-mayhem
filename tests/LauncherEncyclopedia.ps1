# Windows PowerShell, STA. Exercise the launcher's actual WinForms controls without starting the updater.
param([Parameter(Mandatory = $true)][string[]]$Executable)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class EncyclopediaInput {
    [DllImport("user32.dll")]
    public static extern IntPtr SendMessage(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam);
}
'@
[Windows.Forms.Application]::EnableVisualStyles()
[Windows.Forms.Application]::SetUnhandledExceptionMode('ThrowException')

function Get-EncyclopediaField([string]$Name) {
    $window.GetType().GetField($Name, 'Instance,NonPublic').GetValue($window)
}

function Assert-SelectedCard([string]$Code) {
    if ($list.SelectedIndices.Count -ne 1 -or !$tag.Text.StartsWith("$Code ") -or
        !$list.Items[$list.SelectedIndices[0]].Text.StartsWith("$Code ") -or !$effect.Text) {
        throw "Selection and details disagree for $Code ($language)."
    }
}

foreach ($file in $Executable) {
    $assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $file).Path))
    $locale = $assembly.GetType('ChmLauncher.Locale', $true)
    $catalogType = $assembly.GetType('ChmLauncher.EncyclopediaCatalog', $true)
    $windowType = $assembly.GetType('ChmLauncher.EncyclopediaWindow', $true)
    foreach ($language in 'en', 'zh-Hans', 'zh-Hant') {
        $locale::Select($language)
        $catalog = $catalogType::Open($null)
        $window = [Activator]::CreateInstance($windowType, @($catalog))
        try {
            $window.ShowInTaskbar = $false
            $window.Opacity = 0
            $window.Show()
            [Windows.Forms.Application]::DoEvents()
            $list = Get-EncyclopediaField results
            $query = Get-EncyclopediaField query
            $effect = Get-EncyclopediaField effect
            $tag = Get-EncyclopediaField tag
            $speed = Get-EncyclopediaField speed
            $round = Get-EncyclopediaField round
            $tier = Get-EncyclopediaField tier
            $english = Get-EncyclopediaField english
            if ($list.Items.Count -ne $catalog.cards.Count -or $english.Visible -ne ($language -ne 'en')) {
                throw "Incomplete initial layout ($language)."
            }

            $list.TopItem = $list.Items[25]
            $query.Text = '  '
            if ($list.TopItem.Index -ne 25) { throw 'Unchanged results jumped to the selected card.' }
            $query.Text = 'P111'
            $query.Text = 'p11'
            Assert-SelectedCard P11
            $nextCode = $list.Items[1].Text.Split(' ')[0]
            [void]$list.Focus()
            [void][EncyclopediaInput]::SendMessage($list.Handle, 0x100, 40, 1) # Down
            [void][EncyclopediaInput]::SendMessage($list.Handle, 0x101, 40, 1)
            Assert-SelectedCard $nextCode
            $query.Text = 'P11'
            Assert-SelectedCard P11

            $effect.Select($effect.TextLength, 0)
            $effect.ScrollToCaret()
            $speed.SelectedIndex = 1
            if ($effect.GetCharIndexFromPosition([Drawing.Point]::Empty) -ne 0) { throw 'Stale effect scroll.' }
            $full = $effect.Text
            $round.SelectedIndex = 3
            $before = $effect.Text
            $speed.SelectedIndex = 2
            Assert-SelectedCard P11
            if ($round.SelectedIndex -ne 3 -or $full.Length -le $before.Length -or $effect.Text -eq $before) {
                throw 'Round or speed left stale card values.'
            }
            if ($catalog.tierOdds) {
                $dialog = $windowType.GetMethod('TierOddsDialog',[Reflection.BindingFlags]'Instance,NonPublic').Invoke($window,@())
                try {
                    $dialog.Opacity = 0
                    $dialog.Show()
                    [Windows.Forms.Application]::DoEvents()
                    $layout = $dialog.Controls[0]
                    $chooser = $layout.GetControlFromPosition(0,0).GetControlFromPosition(1,0)
                    $grid = $layout.GetControlFromPosition(0,2)
                    if ($chooser.SelectedIndex -ne 2 -or $grid.GetControlFromPosition(1,3).Text -ne '56' -or
                        $grid.GetControlFromPosition(5,3).Text -ne (72.447596785.ToString('0.0')+'%')) {
                        throw "Wrong Epic round 3 or Prismatic odds ($language)."
                    }
                    foreach ($index in 0..3) {
                        $chooser.SelectedIndex = $index
                        if ($grid.GetControlFromPosition(1,8).Text -ne @('130','194','291','582')[$index]) {
                            throw "Wrong final turn at speed $index."
                        }
                    }
                    foreach ($cell in $grid.Controls) {
                        if ($cell -is [Windows.Forms.Label] -and $cell.GetPreferredSize($cell.Size).Height -gt $cell.Height) {
                            throw "Tier odds label clipped ($language) $($cell.Text)"
                        }
                    }
                    $dialog.Close()
                    if ($speed.SelectedIndex -ne 3 -or $round.SelectedIndex -ne 3) { throw 'Speed or round lost.' }
                } finally { $dialog.Dispose() }
            }
            $round.SelectedIndex = 0
            $tier.SelectedIndex = 1
            if ($list.Items.Count -or $tag.Text) { throw 'Stale details for no results.' }
            $tier.SelectedIndex = 0
            Assert-SelectedCard P11

            $query.Text = 'P144'
            if ($catalog.cards.code -contains 'G160') { Assert-SelectedCard G160 }
            else { Assert-SelectedCard P144 }
            $query.Text = 'G67'
            $point = (($list.Items[0].Bounds.Bottom + 10) -shl 16) + 20
            [void][EncyclopediaInput]::SendMessage($list.Handle, 0x201, 1, $point) # Click blank space.
            [void][EncyclopediaInput]::SendMessage($list.Handle, 0x202, 0, $point)
            Assert-SelectedCard G67
            $window.Size = $window.MinimumSize
            [Windows.Forms.Application]::DoEvents()
            $availability = Get-EncyclopediaField availability
            if ($list.ClientSize.Height -ne $list.Height -or $effect.Height -lt 2 * $effect.Font.Height -or
                $availability.GetPreferredSize($availability.Size).Height -gt $availability.Height) {
                throw "Clipped conditions, effects or unexpected horizontal scrollbar ($language)."
            }
            $query.Text = 'P27'
            Assert-SelectedCard P27
            foreach ($index in 0, 1) {
                $speed.SelectedIndex = $index
                $turn = @(110, 164)[$index]
                if (!$availability.Text.Contains($round.Items[7]) -or !$availability.Text.Contains("$turn") -or
                    $effect.Text.Contains("$turn")) { throw "P27 turn must appear only in availability ($language)." }
            }
            $query.Text = 'S35'
            Assert-SelectedCard S35
            if (!$availability.Text.Contains([Environment]::NewLine) -or
                $effect.Text -match 'Requires a coastal city') {
                throw "S35 coastal requirement must be separate from the effect ($language)."
            }
            $query.Text = 'S30'
            Assert-SelectedCard S30
            if ($effect.Height -lt 2 * $effect.Font.Height) { throw 'Long conditions crowded out effects.' }
            Write-Output "Passed encyclopedia search, selection, scrolling and layout for $language ($($catalog.buildId))."
        } finally {
            $window.Dispose()
            $catalog.Dispose()
        }
    }
}
