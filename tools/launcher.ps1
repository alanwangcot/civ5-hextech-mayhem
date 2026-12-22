param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('key', 'build', 'release', 'release-launcher')]
    [string]$Action,
    [string]$PrivateKey,
    [string]$PublicKey,
    [string]$Origin,
    [string]$Archive,
    [string]$PreviousArchive,
    [string]$Executable,
    # dev builds the dev edition: its own name, server routes and settings, for dev branch packages.
    [ValidateSet('release', 'dev')]
    [string]$Channel = 'release'
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot
$buildDir = Join-Path $repo 'build/launcher'
$distDir = Join-Path $repo 'dist'
$utf8 = [Text.UTF8Encoding]::new($false)
$dev = $Channel -eq 'dev'

# The launcher's product name, which also names its EXE: the base name plus the dev edition suffix.
function Get-LauncherName {
    $brand = Get-Content -LiteralPath (Join-Path $repo 'launcher/Brand.cs') -Raw -Encoding UTF8
    $name = [regex]::Match($brand, 'const string Name = "([^"]+)"').Groups[1].Value
    if ($dev) { $name += [regex]::Match($brand, 'const string Edition = "([^"]+)"').Groups[1].Value }
    return $name
}

function New-ReleaseSignature([string]$Path) {
    $key = [Security.Cryptography.RSACng]::new()
    try {
        $key.FromXmlString([IO.File]::ReadAllText((Resolve-Path -LiteralPath $PrivateKey).Path))
        $file = [IO.File]::OpenRead($Path)
        try {
            return [Convert]::ToBase64String($key.SignData($file, [Security.Cryptography.HashAlgorithmName]::SHA256,
                [Security.Cryptography.RSASignaturePadding]::Pkcs1))
        } finally {
            $file.Dispose()
        }
    } finally {
        $key.Dispose()
    }
}

switch ($Action) {
    'key' {
        if (!$PrivateKey -or !$PublicKey) { throw 'Set -PrivateKey and -PublicKey.' }
        $privatePath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PrivateKey)
        $publicPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($PublicKey)
        if ($privatePath -eq $publicPath -or (Test-Path -LiteralPath $privatePath) -or
            (Test-Path -LiteralPath $publicPath)) { throw 'Use two new key paths.' }
        $key = [Security.Cryptography.RSACng]::new(3072)
        try {
            [IO.File]::WriteAllText($privatePath, $key.ToXmlString($true), $utf8)
            [IO.File]::WriteAllText($publicPath, $key.ToXmlString($false), $utf8)
        } finally {
            $key.Dispose()
        }
    }
    'build' {
        if (!$PublicKey -or !$Origin -or !$Archive) { throw 'Set -PublicKey, -Origin and -Archive.' }
        $base = [Uri]::new($Origin, [UriKind]::Absolute)
        if ($base.Scheme -notin @('http', 'https') -or $base.PathAndQuery -ne '/' -or
            $base.UserInfo -or $base.Fragment) { throw 'Use an HTTP origin without a path or credentials.' }
        $publicPath = (Resolve-Path -LiteralPath $PublicKey).Path
        if ([IO.File]::ReadAllText($publicPath) -notmatch '\A<RSAKeyValue><Modulus>[^<]+</Modulus><Exponent>[^<]+</Exponent></RSAKeyValue>\s*\z') {
            throw 'Provide the launcher public key XML.'
        }
        [IO.Directory]::CreateDirectory($buildDir) | Out-Null
        [IO.Directory]::CreateDirectory($distDir) | Out-Null
        $originFile = Join-Path $buildDir 'origin.txt'
        [IO.File]::WriteAllText($originFile, $base.AbsoluteUri, $utf8)
        $launcher = Join-Path $repo 'launcher'
        $brand = Get-Content -LiteralPath (Join-Path $launcher 'Brand.cs') -Raw -Encoding UTF8
        $launcherName = Get-LauncherName
        $launcherVersion = [regex]::Match($brand, 'const string Version = "([0-9.]+)"').Groups[1].Value
        if (!$launcherName -or !$launcherVersion) { throw 'Missing launcher name or version.' }
        $executable = Join-Path $distDir "$launcherName-$launcherVersion.exe"
        $art = Join-Path $launcher 'assets/campaign.jpg'
        $icon = Join-Path $launcher 'assets/hextech.ico'
        $manifest = Join-Path $launcher 'launcher.manifest'
        $encyclopedia = Join-Path $buildDir 'CHM_Encyclopedia.json'
        $encyclopediaIcons = Join-Path $buildDir 'CHM_EncyclopediaIcons.png'
        $notes = Join-Path $buildDir 'CHM_PatchNotes.json'
        $variants = Join-Path $launcher 'assets/opencc/TSCharacters.txt'
        $traditionalVariants = Join-Path $launcher 'assets/opencc/STCharacters.txt'
        $translations = Join-Path $launcher 'assets/LauncherEnglish.tsv'
        $license = Join-Path $repo 'LICENSE'
        $variantsLicense = Join-Path $launcher 'assets/opencc/LICENSE'
        $catalogArguments = @($Archive, $buildDir)
        if ($PreviousArchive) { $catalogArguments += @('--previous-archive', $PreviousArchive) }
        $catalogArguments += @('--channel', $Channel)
        & python (Join-Path $PSScriptRoot 'launcher_catalog.py') @catalogArguments
        if ($LASTEXITCODE -ne 0) { throw 'Could not export the encyclopedia from the DLC ZIP.' }
        $framework = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319'
        $compiler = Join-Path $framework 'csc.exe'
        $assemblies = @('System.Windows.Forms', 'System.Drawing', 'System.Xml.Linq',
            'System.Web.Extensions', 'System.IO.Compression')
        $references = $assemblies | ForEach-Object { "/reference:$(Join-Path $framework "$_.dll")" }
        $sources = Get-ChildItem -LiteralPath $launcher -File -Filter '*.cs' |
            ForEach-Object FullName
        $flags = @('/nologo', '/target:winexe', '/platform:anycpu', '/codepage:65001', '/optimize+', '/warnaserror+',
            "/out:$executable", "/win32manifest:$manifest", "/win32icon:$icon", "/resource:$icon,hextech.ico",
            "/resource:$art,campaign.jpg", "/resource:$originFile,origin.txt", "/resource:$publicPath,release-key.xml",
            "/resource:$encyclopedia,CHM_Encyclopedia.json", "/resource:$encyclopediaIcons,CHM_EncyclopediaIcons.png",
            "/resource:$notes,CHM_PatchNotes.json", "/resource:$variants,TSCharacters.txt",
            "/resource:$traditionalVariants,STCharacters.txt", "/resource:$translations,LauncherEnglish.tsv",
            "/resource:$variantsLicense,OpenCC-LICENSE", "/resource:$license,LICENSE")
        if ($dev) { $flags += '/define:CHM_DEV' }
        if ($PreviousArchive) {
            $previousCatalog = Join-Path $buildDir 'previous/CHM_Encyclopedia.json'
            $previousIcons = Join-Path $buildDir 'previous/CHM_EncyclopediaIcons.png'
            $flags += "/resource:$previousCatalog,CHM_Encyclopedia.previous.json"
            if (Test-Path -LiteralPath $previousIcons) {
                $flags += "/resource:$previousIcons,CHM_EncyclopediaIcons.previous.png"
            }
        }
        & $compiler @flags @references @sources
        if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed.' }
        Write-Output $executable
    }
    'release' {
        if (!$PrivateKey -or !$Archive) { throw 'Set -PrivateKey and -Archive.' }
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archivePath = (Resolve-Path -LiteralPath $Archive).Path
        $zip = [IO.Compression.ZipFile]::OpenRead($archivePath)
        try {
            if (!$zip.GetEntry('HextechMayhem/CHM_Encyclopedia.json') -or
                !$zip.GetEntry('HextechMayhem/CHM_EncyclopediaIcons.png')) {
                throw 'Use tools/package.py to include the matching encyclopedia and icons in the release ZIP.'
            }
            $entry = $zip.GetEntry('HextechMayhem/build-id.txt')
            if (!$entry) { throw 'The ZIP is missing HextechMayhem/build-id.txt.' }
            $reader = [IO.StreamReader]::new($entry.Open())
            try { $build = $reader.ReadToEnd().Trim() } finally { $reader.Dispose() }
        } finally {
            $zip.Dispose()
        }
        $pattern = '\A\d{1,6}\.\d{1,6}\.\d{1,6}(?:-alpha\d{1,6})?\z'
        if ($dev) { $pattern = '\A\d{1,6}\.\d{1,6}\.\d{1,6}-build\d{1,6}-dev\z' }
        if ($build -notmatch $pattern -or [IO.Path]::GetFileName($archivePath) -cne "HextechMayhem-$build.zip") {
            throw "Provide a versioned $Channel multiplayer ZIP."
        }
        $manifest = [ordered]@{ buildId = $build; signature = (New-ReleaseSignature $archivePath) }
        $latestPath = Join-Path (Split-Path $archivePath) 'latest.json'
        [IO.File]::WriteAllText($latestPath, ($manifest | ConvertTo-Json -Compress), $utf8)
        Write-Output $latestPath
    }
    'release-launcher' {
        if (!$PrivateKey -or !$Executable) { throw 'Set -PrivateKey and -Executable.' }
        $launcherPath = (Resolve-Path -LiteralPath $Executable).Path
        $info = [Diagnostics.FileVersionInfo]::GetVersionInfo($launcherPath)
        $launcherName = Get-LauncherName
        $version = "$($info.FileMajorPart).$($info.FileMinorPart).$($info.FileBuildPart)"
        if (!$launcherName -or $info.ProductName -cne $launcherName -or $info.ProductVersion -cne $version -or
            [IO.Path]::GetFileName($launcherPath) -cne "$launcherName-$version.exe") {
            throw 'Provide a versioned CHM launcher EXE.'
        }
        $manifest = [ordered]@{ version = $version; signature = (New-ReleaseSignature $launcherPath) }
        $launcherManifest = Join-Path (Split-Path $launcherPath) 'launcher.json'
        [IO.File]::WriteAllText($launcherManifest, ($manifest | ConvertTo-Json -Compress), $utf8)
        Write-Output $launcherManifest
    }
}
