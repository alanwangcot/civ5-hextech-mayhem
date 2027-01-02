param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('key', 'build', 'release', 'release-launcher', 'fetch-beta')]
    [string]$Action,
    [string]$PrivateKey,
    [string]$PublicKey,
    [string]$Origin,
    # The match website's address. Players' updates keep coming from -Origin.
    [string]$Site,
    # A launcher that players already use. It names -Origin and -PublicKey, and its
    # server has the current mod package for -Archive.
    [string]$From,
    [string]$Archive,
    [string]$BuildId,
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

function Get-Address([string]$Text) {
    $address = [Uri]::new($Text, [UriKind]::Absolute)
    if ($address.Scheme -notin @('http', 'https') -or $address.PathAndQuery -ne '/' -or
        $address.UserInfo -or $address.Fragment) { throw 'Use an HTTP address without a path or credentials.' }
    return $address.AbsoluteUri
}

# Windows has a "python" of its own that only opens the Store.
function Invoke-Python {
    $python = Get-Command python -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1
    if ($python) { & $python.Source @args } else { & py -3 @args }
}

function Read-Launcher([string]$Path) {
    # Reading the bytes keeps Windows from blocking a downloaded file. Nothing in it runs.
    $assembly = [Reflection.Assembly]::Load([IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Path).Path))
    foreach ($name in 'origin.txt', 'release-key.xml') {
        $stream = $assembly.GetManifestResourceStream($name)
        if (!$stream) { throw "$Path is not a CHM launcher." }
        $reader = [IO.StreamReader]::new($stream)
        try { $reader.ReadToEnd().Trim() } finally { $reader.Dispose() }
    }
}

# Microsoft's WebView2 libraries, which the launcher carries inside itself. Change the version and the hash together.
function Get-WebView {
    $version = '1.0.4443.33'
    $hash = 'A570CB0767DB31C525040C4F889AA32CEDBD71FF92D5FC2E0E98B85F9530D44B'
    $package = Join-Path $buildDir "webview2-$version.zip"
    if (!(Test-Path -LiteralPath $package) -or (Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $hash) {
        [Net.WebClient]::new().DownloadFile("https://www.nuget.org/api/v2/package/Microsoft.Web.WebView2/$version", $package)
        if ((Get-FileHash -LiteralPath $package -Algorithm SHA256).Hash -ne $hash) {
            throw 'The WebView2 package differs from the one this launcher was tested with.'
        }
    }
    $folder = Join-Path $buildDir "webview2-$version"
    Expand-Archive -LiteralPath $package -DestinationPath $folder -Force
    return $folder
}

# The same check that every player's launcher makes.
function Get-CurrentPackage([string]$Origin, [string]$KeyXml) {
    $route = if ($dev) { 'chm-dev' } else { 'chm' }
    $web = [Net.WebClient]::new()
    $release = $web.DownloadString("${Origin}$route/updates/v1/latest.json") | ConvertFrom-Json
    if ($release.buildId -notmatch '\A[A-Za-z0-9.-]+\z') { throw 'The update server returned no build.' }
    $zip = Join-Path $buildDir "HextechMayhem-$($release.buildId).zip"
    $web.DownloadFile("${Origin}$route/releases/HextechMayhem-$($release.buildId).zip", $zip)
    Confirm-SignedPackage $zip $KeyXml $release.signature
    return $zip
}

function Confirm-SignedPackage([string]$Path, [string]$KeyXml, [string]$Signature) {
    $key = [Security.Cryptography.RSACng]::new()
    $file = [IO.File]::OpenRead($Path)
    try {
        $key.FromXmlString($KeyXml)
        if (!$key.VerifyData($file, [Convert]::FromBase64String($Signature),
            [Security.Cryptography.HashAlgorithmName]::SHA256, [Security.Cryptography.RSASignaturePadding]::Pkcs1)) {
            throw 'The downloaded package has a wrong signature.'
        }
    } finally {
        $file.Dispose()
        $key.Dispose()
    }
}

switch ($Action) {
    'fetch-beta' {
        # Older launchers still need a flat Stock ZIP of exactly the game the server runs.
        if ($BuildId -cnotmatch '\A\d+\.\d+\.\d+-[a-f0-9]{12}-mp-probe\z') { throw 'Expected a CHM Beta build.' }
        $url = (Get-Address $Origin) + 'chm/releases/CHM-Match-' + $BuildId
        $release = Invoke-RestMethod -Uri "$url.json" -TimeoutSec 30
        if ($release.buildId -cne $BuildId) { throw 'Match version mismatch.' }
        Invoke-WebRequest -Uri "$url.zip" -OutFile $Archive -TimeoutSec 180
        Confirm-SignedPackage $Archive (Get-Content -LiteralPath $PublicKey -Raw) $release.signature
    }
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
        if (!$Site) { throw 'Set -Site to the address of the match website.' }
        $Site = Get-Address $Site
        [IO.Directory]::CreateDirectory($buildDir) | Out-Null
        if ($From) {
            $Origin, $keyXml = Read-Launcher $From
            $PublicKey = Join-Path $buildDir 'public-key.xml'
            [IO.File]::WriteAllText($PublicKey, $keyXml, $utf8)
            if (!$Archive) { $Archive = Get-CurrentPackage (Get-Address $Origin) $keyXml }
        }
        if (!$PublicKey -or !$Origin -or !$Archive) { throw 'Set -From, or -PublicKey, -Origin and -Archive.' }
        $Origin = Get-Address $Origin
        $publicPath = (Resolve-Path -LiteralPath $PublicKey).Path
        if ([IO.File]::ReadAllText($publicPath) -notmatch '\A<RSAKeyValue><Modulus>[^<]+</Modulus><Exponent>[^<]+</Exponent></RSAKeyValue>\s*\z') {
            throw 'Provide the launcher public key XML.'
        }
        [IO.Directory]::CreateDirectory($distDir) | Out-Null
        $originFile = Join-Path $buildDir 'origin.txt'
        [IO.File]::WriteAllText($originFile, $Origin, $utf8)
        $siteFile = Join-Path $buildDir 'site.txt'
        [IO.File]::WriteAllText($siteFile, $Site, $utf8)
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
        Invoke-Python (Join-Path $PSScriptRoot 'launcher_catalog.py') @catalogArguments
        if ($LASTEXITCODE -ne 0) { throw 'Could not export the encyclopedia from the DLC ZIP.' }
        $webView = Get-WebView
        $framework = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319'
        $compiler = Join-Path $framework 'csc.exe'
        $assemblies = @('System.Windows.Forms', 'System.Drawing', 'System.Xml.Linq',
            'System.Web.Extensions', 'System.IO.Compression')
        $references = $assemblies | ForEach-Object { "/reference:$(Join-Path $framework "$_.dll")" }
        $webResources = @("/resource:$(Join-Path $webView 'LICENSE.txt'),WebView2-LICENSE")
        foreach ($name in 'Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.WinForms.dll') {
            $library = Join-Path $webView "lib/net462/$name"
            $references += "/reference:$library"
            $webResources += "/resource:$library,$name"
        }
        foreach ($name in 'x64', 'x86') {
            $webResources += "/resource:$(Join-Path $webView "runtimes/win-$name/native/WebView2Loader.dll"),WebView2Loader.$name.dll"
        }
        foreach ($name in 'index.html', 'ui.css', 'ui.js') {
            $webResources += "/resource:$(Join-Path $launcher "ui/$name"),ui/$name"
        }
        $sources = Get-ChildItem -LiteralPath $launcher -File -Filter '*.cs' |
            ForEach-Object FullName
        # Website rooms. The launcher is also its own network helper for a match.
        $probe = Join-Path $repo 'tests/mp_probe'
        $choices = Join-Path $probe 'choice_fields.txt'
        $sources += 'RoomLaunch', 'RoomPlay', 'RoomLink', 'RoomData', 'AssignedGame', 'MatchInvitation', 'MatchSession' |
            ForEach-Object { Join-Path $launcher "Multiplayer/$_.cs" }
        $sources += 'FixedChoice', 'SeatChannel', 'GameLink', 'GameTurnLink' | ForEach-Object { Join-Path $probe "$_.cs" }
        $flags = @('/nologo', '/target:winexe', '/main:ChmLauncher.Program', '/define:CHM_ROOMS;CHM_PLAYER;CHM_WEB',
            "/resource:$choices,choice_fields.txt", '/platform:anycpu', '/codepage:65001', '/optimize+', '/warnaserror+',
            "/out:$executable", "/win32manifest:$manifest", "/win32icon:$icon", "/resource:$icon,hextech.ico",
            "/resource:$art,campaign.jpg", "/resource:$originFile,origin.txt", "/resource:$siteFile,site.txt",
            "/resource:$publicPath,release-key.xml",
            "/resource:$encyclopedia,CHM_Encyclopedia.json", "/resource:$encyclopediaIcons,CHM_EncyclopediaIcons.png",
            "/resource:$notes,CHM_PatchNotes.json", "/resource:$variants,TSCharacters.txt",
            "/resource:$traditionalVariants,STCharacters.txt", "/resource:$translations,LauncherEnglish.tsv",
            "/resource:$variantsLicense,OpenCC-LICENSE", "/resource:$license,LICENSE") + $webResources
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
