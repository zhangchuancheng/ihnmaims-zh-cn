[CmdletBinding()]
param([string]$GamePath, [switch]$PrepareOnly, [switch]$Status)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Find-Installation {
    $roots = @()
    try {
        $steam = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam').SteamPath
        $roots += $steam
        foreach ($line in (Get-Content -LiteralPath (Join-Path $steam 'steamapps\libraryfolders.vdf'))) {
            if ($line -match '"path"\s+"([^"]+)"') { $roots += $Matches[1].Replace('\\','\') }
        }
    } catch {}
    foreach ($item in $roots) {
        $candidate = Join-Path $item 'steamapps\common\IHNMAIMS'
        if ([IO.File]::Exists((Join-Path $candidate 'IHNMAIMS.exe'))) {return $candidate}
    }
    throw 'Use -GamePath followed by the installed Steam IHNMAIMS directory.'
}

function Get-Hash([string]$Path) {return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash}

function Write-Resource([string]$Original, $Patch, [string]$Output) {
    $src = [IO.File]::OpenRead($Original)
    try {
        $out = [IO.File]::Open($Output,[IO.FileMode]::CreateNew)
        try {
            $buffer = New-Object byte[] (512KB)
            foreach ($op in $Patch.operations) {
                if ($op -is [string]) {
                    $bytes = [Convert]::FromBase64String($op)
                    $out.Write($bytes,0,$bytes.Length)
                } else {
                    $src.Position = [long]$op[0]
                    $remaining = [long]$op[1]
                    while ($remaining -gt 0) {
                        $n = $src.Read($buffer,0,[int][Math]::Min($remaining,$buffer.Length))
                        if ($n -eq 0) {throw 'Unexpected end of source data.'}
                        $out.Write($buffer,0,$n)
                        $remaining -= $n
                    }
                }
            }
            if ($out.Length -ne $Patch.length) {throw 'Incorrect translated file length.'}
        } finally {$out.Dispose()}
    } finally {$src.Dispose()}
    if ((Get-Hash $Output) -ne $Patch.patched) {throw 'Translated resource checksum failed.'}
}

if (-not $GamePath) {$GamePath = Find-Installation}
$game = (Resolve-Path -LiteralPath $GamePath).ProviderPath.TrimEnd('\')
if (-not [IO.File]::Exists((Join-Path $game 'IHNMAIMS.exe'))) {throw 'IHNMAIMS.exe is missing.'}
$parent = Split-Path -Parent $game
$copy = Join-Path $parent ((Split-Path -Leaf $game) + '_zh_cn')
$owner = Join-Path $copy '.ihnm-zh-owned.txt'
$package = Split-Path -Parent $PSScriptRoot
$catalog = Join-Path $PSScriptRoot 'Chinese.tsv'
$relative = 'IHNMAIMS_Data\StreamingAssets\disk_EN\scream'
$exe = Join-Path $copy 'IHNMAIMS.exe'
if (-not [IO.File]::Exists($catalog)) {throw 'Chinese.tsv is missing. Extract the entire translation package.'}
$sha = [Security.Cryptography.SHA256]::Create()
try {$id=[BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($copy.ToLowerInvariant()))).Replace('-','')}
finally {$sha.Dispose()}
$mutex = New-Object Threading.Mutex($false, "Local\IhnmZhCopy-$id")
$owned = $false
try {
    try {$owned=$mutex.WaitOne(0)} catch [Threading.AbandonedMutexException] {$owned=$true}
    if (-not $owned) {throw 'Another Chinese game installation is in progress.'}
    if ([IO.Directory]::Exists($copy)) {
        if (-not [IO.File]::Exists($owner) -or [IO.File]::ReadAllText($owner).Trim() -ne $game) {
            throw "The destination is already in use by an unrelated directory: $copy"
        }
    }
    $jobs = @(foreach ($name in 'SCREAM.RES','SCRIPTS.RES') {
        $meta = Get-Content -LiteralPath (Join-Path $package "patch\$name.json") -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($meta.file -ne $name) {throw "Unexpected patch filename $($meta.file)."}
        $path = Join-Path (Join-Path $copy $relative) $name
        $ready = [IO.File]::Exists($path) -and (Get-Hash $path) -eq $meta.patched
        [pscustomobject]@{Name=$name; Meta=$meta; Path=$path; Ready=$ready}
    })
    $version = [string](Get-Item -LiteralPath (Join-Path $game 'GameAssembly.dll')).LastWriteTimeUtc.Ticks + ' ' + (Get-Hash (Join-Path $game 'IHNMAIMS.exe'))
    $generation = Join-Path $copy '.ihnm-zh-generation.txt'
    $same = [IO.File]::Exists($generation) -and [IO.File]::ReadAllText($generation).Trim() -eq $version
    $pending = @($jobs | Where-Object { -not $_.Ready })
    if ($Status) {
        foreach ($job in $jobs) {Write-Output ("{0} {1}" -f $job.Name,$(if ($job.Ready){'Patched'}else{'Not ready'}))}
        Write-Output "Game copy: $copy"
        return
    }
    if ($pending.Count -or -not $same -or -not [IO.File]::Exists($exe)) {
        if (Get-Process -Name IHNMAIMS -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) {throw 'Close the Chinese game before updating it.'}
        [IO.Directory]::CreateDirectory($copy) | Out-Null
        if (-not [IO.File]::Exists($owner)) {[IO.File]::WriteAllText($owner,$game)}
        $files = @(Get-ChildItem -LiteralPath (Join-Path $game 'IHNMAIMS_Data') -File -Recurse)
        $files += @(Get-ChildItem -LiteralPath $game -File | Where-Object {$_.Extension -in '.dll','.exe'})
        foreach ($item in $files) {
            $rel = $item.FullName.Substring($game.Length+1)
            if ($rel -eq "$relative\SCREAM.RES" -or $rel -eq "$relative\SCRIPTS.RES") {continue}
            $dst = Join-Path $copy $rel
            [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dst)) | Out-Null
            $mutable = $item.Extension -in '.SAV','.SWP','.PRF','.INI'
            if ([IO.File]::Exists($dst)) {
                if ($same -or $mutable) {continue}
                $current = Get-Item -LiteralPath $dst
                if ($current.Length -eq $item.Length -and $current.LastWriteTimeUtc -eq $item.LastWriteTimeUtc) {continue}
                [IO.File]::Delete($dst)
            }
            if ($mutable) {[IO.File]::Copy($item.FullName,$dst)}
            else {
                try {New-Item -ItemType HardLink -Path $dst -Target $item.FullName -ErrorAction Stop | Out-Null}
                catch {[IO.File]::Copy($item.FullName,$dst)}
            }
        }
        foreach ($job in $pending) {
            $source = $null
            foreach ($dir in @((Join-Path $game $relative),(Join-Path $game '.opening-zh-cn-backup'),(Join-Path $game 'Classic'))) {
                $orig = Join-Path $dir $job.Name
                if ([IO.File]::Exists($orig) -and (Get-Hash $orig) -eq $job.Meta.original) {$source=$orig;break}
            }
            if (-not $source) {throw "No matching original Steam resource found for $($job.Name)."}
            $stage = $job.Path + '.' + [Guid]::NewGuid().ToString('N') + '.tmp'
            try {
                Write-Resource $source $job.Meta $stage
                if ([IO.File]::Exists($job.Path)) {
                    $previous=$stage+'.previous'
                    [IO.File]::Replace($stage,$job.Path,$previous)
                    [IO.File]::Delete($previous)
                } else {[IO.File]::Move($stage,$job.Path)}
            } finally {if([IO.File]::Exists($stage)){[IO.File]::Delete($stage)}}
        }
        [IO.File]::WriteAllText((Join-Path $copy 'steam_appid.txt'),'245390',[Text.Encoding]::ASCII)
        [IO.File]::WriteAllText($generation,$version,[Text.Encoding]::ASCII)
    }
    if ($PrepareOnly) {Write-Output "Ready: $copy";return}
    $reader = Join-Path $PSScriptRoot 'ChinesePlayer.exe'
    $argsString = '"' + $catalog + '" "' + $exe + '"'
    Start-Process -FilePath $reader -ArgumentList $argsString -WorkingDirectory $copy
} finally {
    if($owned){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
