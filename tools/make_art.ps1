# Slice the original illustrations into pixel-aligned BGRA textures for the BNW UI.
param([switch]$LandscapesOnly,[switch]$ReviewIconsOnly,[switch]$BuildIconsOnly)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
$root = Split-Path -Parent $PSScriptRoot
$art = Join-Path $root 'art'
$ui = Join-Path $root 'ui'

function Write-Dds($bitmap, $path) {
    $rect = [Drawing.Rectangle]::new(0, 0, $bitmap.Width, $bitmap.Height)
    $bits = $bitmap.LockBits($rect, [Drawing.Imaging.ImageLockMode]::ReadOnly,
        [Drawing.Imaging.PixelFormat]::Format32bppArgb)
    try {
        $bytes = New-Object byte[] ($bits.Stride * $bitmap.Height)
        [Runtime.InteropServices.Marshal]::Copy($bits.Scan0, $bytes, 0, $bytes.Length)
        $writer = [IO.BinaryWriter]::new([IO.File]::Create($path))
        try {
            $writer.Write([Text.Encoding]::ASCII.GetBytes('DDS '))
            # DDS_HEADER and an ordinary 32-bit RGBA DDS_PIXELFORMAT.
            $fields = @(124, 4111, $bitmap.Height, $bitmap.Width, $bits.Stride, 0, 0) +
                @(0)*11 + @(32, 65, 0, 32, 16711680, 65280, 255, 4278190080, 4096, 0, 0, 0, 0)
            foreach ($value in $fields) { $writer.Write([uint32]$value) }
            $writer.Write($bytes)
        } finally { $writer.Dispose() }
    } finally { $bitmap.UnlockBits($bits) }
}
function Draw-BuildIcon($graphics, $image, $src, $dst) {
    # BNW technology and improvement portraits use a 172px disc in a 256px
    # cell. Clip at 4x resolution so the final downsample smooths the rim.
    $canvas = [Drawing.Bitmap]::new(1024,1024)
    $g = [Drawing.Graphics]::FromImage($canvas)
    $clip = [Drawing.Drawing2D.GraphicsPath]::new()
    try {
        $disc = [Drawing.Rectangle]::new(168,168,688,688)
        $clip.AddEllipse($disc)
        $g.SetClip($clip)
        $g.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $g.DrawImage($image,$disc,$src,[Drawing.GraphicsUnit]::Pixel)
        $graphics.DrawImage($canvas,$dst)
    } finally { $clip.Dispose(); $g.Dispose(); $canvas.Dispose() }
}
function Export-Sheet($source, $columns, $rows, $cellWidth, $cellHeight, $outWidth, $outHeight, $target, $single = -1) {
    $image = [Drawing.Image]::FromFile((Join-Path $art $source))
    $bitmap = [Drawing.Bitmap]::new($outWidth,$outHeight,[Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $graphics = [Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $graphics.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        for ($i=0; $i -lt $columns * $rows; $i++) {
            if ($single -ge 0 -and $i -ne $single) { continue }
            $x=$i % $columns
            $y=[math]::Floor($i / $columns)
            $left=[math]::Round($image.Width * $x / $columns)
            $top=[math]::Round($image.Height * $y / $rows)
            $right=[math]::Round($image.Width * ($x+1) / $columns)
            $bottom=[math]::Round($image.Height * ($y+1) / $rows)
            # On States the lower row starts slightly high. The trumpet and
            # shields meet at x=625, left of the nominal second column break.
            if ($source -eq 'CHM_IconStates.png') {
                if ($y -eq 1) { $bottom=633 }
                if ($y -eq 2) {
                    $top=633
                    if ($x -eq 1) { $right=625 }
                    if ($x -eq 2) { $left=626 }
                }
            }
            # The river town reaches slightly into the first third.
            if ($source -eq 'CHM_IconLandfall.png') {
                if ($x -eq 0) { $right=695 }
                if ($x -eq 1) { $left=695 }
            }
            $src=[Drawing.Rectangle]::new($left,$top,($right-$left),($bottom-$top))
            if ($single -ge 0) { $x=0; $y=0 }
            $dst=[Drawing.Rectangle]::new(($x*$cellWidth),($y*$cellHeight),$cellWidth,$cellHeight)
            if (($source -eq 'CHM_IconStates.png' -and $i -in 11,12) -or $source -eq 'CHM_IconLandfall.png') {
                $back=[Drawing.SolidBrush]::new($image.GetPixel(0,0))
                try { $graphics.FillRectangle($back,$dst) } finally { $back.Dispose() }
                if ($source -eq 'CHM_IconLandfall.png') { $dst.Inflate(-8,-8) }
                else { $dst.Inflate(-5,-3) }
            }
            if ($single -ge 0) {
                Draw-BuildIcon $graphics $image $src $dst
            } else {
                $graphics.DrawImage($image,$dst,$src,[Drawing.GraphicsUnit]::Pixel)
            }
        }
        Write-Dds $bitmap (Join-Path $ui $target)
    } finally { $graphics.Dispose(); $bitmap.Dispose(); $image.Dispose() }
}
if (!$LandscapesOnly) {
    foreach ($size in 32,45,64,256) {
        Export-Sheet 'CHM_AugmentPromotion.png' 1 1 $size $size $size $size "CHM_AugmentPromotion$size.dds"
    }
    # Active build (EUI), worker actions, technology unlocks and Civilopedia.
    foreach ($size in 36,45,50,64,256) {
        Export-Sheet 'CHM_IconVoyage.png' 5 2 $size $size $size $size "CHM_Canal$size.dds" 9
        Export-Sheet 'CHM_IconSea.png' 5 3 $size $size $size $size "CHM_AtlanteanPlatform$size.dds" 0
    }
    if ($BuildIconsOnly) { return }
    foreach ($source in Get-ChildItem -LiteralPath $art -File -Filter 'CHM_Icon*.png') {
        if ($source.BaseName -eq 'CHM_IconYugong') {
            Export-Sheet $source.Name 1 1 128 128 128 128 "$($source.BaseName).dds"
        } elseif ($source.BaseName -eq 'CHM_IconLandfall') {
            Export-Sheet $source.Name 3 1 128 128 512 128 "$($source.BaseName).dds"
        } elseif ($source.BaseName -eq 'CHM_IconVoyage') {
            Export-Sheet $source.Name 5 2 128 128 1024 256 "$($source.BaseName).dds"
        } else {
            Export-Sheet $source.Name 5 3 128 128 1024 512 "$($source.BaseName).dds"
        }
    }
}
if ($ReviewIconsOnly) { return }
Export-Sheet 'CHM_Landscapes.png' 5 2 128 128 1024 256 'CHM_Landscapes.dds'
if ($LandscapesOnly) { return }
Export-Sheet 'CHM_Categories.png' 4 4 128 128 512 512 'CHM_Categories.dds'
Export-Sheet 'CHM_Categories.png' 4 4 32 32 128 128 'CHM_FamilyIcons.dds'
foreach ($id in 'S1','S2','G1','G2','P1','P2') {
    if (Test-Path -LiteralPath (Join-Path $art "CHM_$id.png")) {
        Export-Sheet "CHM_$id.png" 5 3 128 128 1024 512 "CHM_$id.dds"
    }
}
python (Join-Path $PSScriptRoot 'make_chm_controls.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not generate CHM controls' }
python (Join-Path $PSScriptRoot 'make_chm_interface.py')
if ($LASTEXITCODE -ne 0) { throw 'Could not generate the CHM interface skin' }
