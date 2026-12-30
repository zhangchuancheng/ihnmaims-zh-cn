[CmdletBinding()]
param([string]$GamePath, [switch]$PrepareOnly, [switch]$Status)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

trap {
    Write-Host ("操作未完成。{0}" -f $_.Exception.Message) -ForegroundColor Red
    exit 1
}

function Find-SteamGame {
    $roots = @()
    $steam = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty SteamPath -ErrorAction SilentlyContinue)
    if ($steam) {
        $roots += $steam
        $config = [IO.Path]::Combine($steam,'steamapps\libraryfolders.vdf')
        foreach ($line in (Get-Content -LiteralPath $config -Encoding UTF8 -ErrorAction SilentlyContinue)) {
            if ($line -match '^\s*"path"\s+"([^"]+)"') { $roots += $Matches[1].Replace('\\','\') }
        }
    }
    foreach ($root in $roots) {
        # Removable libraries may still be listed while their drive is offline.
        if (-not [IO.Directory]::Exists($root)) { continue }
        $dir = [IO.Path]::Combine($root,'steamapps\common\IHNMAIMS')
        if ([IO.File]::Exists([IO.Path]::Combine($dir,'IHNMAIMS.exe'))) { return $dir }
    }
}
if (-not $GamePath) { $GamePath = Find-SteamGame }
if (-not $GamePath -and -not ($Status -or $PrepareOnly)) {
    $GamePath = Read-Host '请粘贴 Steam「管理 → 浏览本地文件」打开的 IHNMAIMS 目录路径'
}
if ([string]::IsNullOrWhiteSpace($GamePath)) { throw '未找到游戏，请用 -GamePath 指定游戏目录。' }
$GamePath = $GamePath.Trim().Trim('"')
if (-not (Test-Path -LiteralPath $GamePath -PathType Container -ErrorAction SilentlyContinue)) { throw "找不到游戏目录 $GamePath" }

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

$game = (Resolve-Path -LiteralPath $GamePath).ProviderPath.TrimEnd('\')
$required = @('IHNMAIMS.exe','GameAssembly.dll','UnityPlayer.dll')
foreach ($name in $required) {
    if (-not [IO.File]::Exists((Join-Path $game $name))) { throw "原版缺少 $name，请检查游戏目录和 Steam 文件完整性。" }
}
if (-not [IO.Directory]::Exists((Join-Path $game 'IHNMAIMS_Data'))) { throw '原版缺少 IHNMAIMS_Data。' }
$parent = Split-Path -Parent $game
$copy = Join-Path $parent ((Split-Path -Leaf $game) + '_zh_cn')
$owner = Join-Path $copy '.ihnm-zh-owned.txt'
$package = Split-Path -Parent $PSScriptRoot
$catalog = Join-Path $PSScriptRoot 'Chinese.tsv'
$relative = 'IHNMAIMS_Data\StreamingAssets\disk_EN\scream'
$exe = Join-Path $copy 'IHNMAIMS.exe'
$reader = Join-Path $PSScriptRoot 'ChinesePlayer.exe'
foreach ($item in $reader,$catalog) {
    if (-not [IO.File]::Exists($item)) { throw "补丁缺少 $([IO.Path]::GetFileName($item))，请重新完整解压。" }
}
function Test-CopyFiles {
    foreach ($file in $required) {
        $target = Join-Path $copy $file
        if (-not [IO.File]::Exists($target) -or (Get-Hash $target) -ne (Get-Hash (Join-Path $game $file))) { return $false }
    }
    $app = Join-Path $copy 'steam_appid.txt'
    return ([IO.File]::Exists($app) -and [IO.File]::ReadAllText($app).Trim() -eq '245390')
}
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
    $copyOK = Test-CopyFiles
    if ($Status) {
        foreach ($job in $jobs) {Write-Output ("{0} {1}" -f $job.Name,$(if ($job.Ready){'Patched'}else{'Not ready'}))}
        Write-Output "Game copy: $copy"
        if ($pending.Count -or -not $same -or -not $copyOK) {
            Write-Host 'Not ready · 副本未就绪。请关闭游戏，重新运行决定版启动脚本修复。'
            exit 1
        }
        Write-Output 'Ready'
        return
    }
    if ($pending.Count -or -not $same -or -not $copyOK) {
        if (Get-Process -Name IHNMAIMS -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) {throw '请关闭决定版游戏和字幕程序后重试。'}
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
                if ($mutable) {continue}
                if ($rel -in $required) {
                    if ((Get-Hash $dst) -eq (Get-Hash $item.FullName)) {continue}
                } else {
                    $current = Get-Item -LiteralPath $dst
                    if ($current.Length -eq $item.Length -and ($same -or $current.LastWriteTimeUtc -eq $item.LastWriteTimeUtc)) {continue}
                }
                [IO.File]::Delete($dst)
            }
            if ($mutable) {[IO.File]::Copy($item.FullName,$dst)}
            else {
                try {New-Item -ItemType HardLink -Path $dst -Target $item.FullName -ErrorAction Stop | Out-Null}
                catch {[IO.File]::Copy($item.FullName,$dst)}
            }
        }
        [void][IO.Directory]::CreateDirectory((Join-Path $copy $relative))
        foreach ($job in $pending) {
            $source = $null
            foreach ($dir in @((Join-Path $game $relative),(Join-Path $game '.opening-zh-cn-backup'),(Join-Path $game 'Classic'))) {
                $orig = Join-Path $dir $job.Name
                if ([IO.File]::Exists($orig) -and (Get-Hash $orig) -eq $job.Meta.original) {$source=$orig;break}
            }
            if (-not $source) {throw "原版资源不匹配，请检查 Steam Build 21176455 的 $($job.Name)。"}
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
    if (-not $copyOK -and -not (Test-CopyFiles)) { throw '决定版启动文件未通过校验，请检查原版和副本。' }
    if ($PrepareOnly) {Write-Output "Ready: $copy";return}
    $argsString = '"' + $catalog + '" "' + $exe + '"'
    Start-Process -FilePath $reader -ArgumentList $argsString -WorkingDirectory $copy
} finally {
    if($owned){$mutex.ReleaseMutex()}
    $mutex.Dispose()
}
