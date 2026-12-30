[CmdletBinding()]
param(
    [string]$GamePath,
    [ValidateSet('Prepare','Play','Status')][string]$Action='Play'
)
$ErrorActionPreference='Stop'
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
        if ([IO.File]::Exists([IO.Path]::Combine($dir,'Classic\ScummVM\scummvm.exe'))) { return $dir }
    }
}
if (-not $GamePath) { $GamePath = Find-SteamGame }
if (-not $GamePath -and $Action -eq 'Play') {
    $GamePath = Read-Host '请粘贴 Steam「管理 → 浏览本地文件」打开的 IHNMAIMS 目录路径'
}
if ([string]::IsNullOrWhiteSpace($GamePath)) { throw '未找到游戏，请用 -GamePath 指定游戏目录。' }
$GamePath = $GamePath.Trim().Trim('"')
if (-not (Test-Path -LiteralPath $GamePath -PathType Container -ErrorAction SilentlyContinue)) { throw "找不到游戏目录 $GamePath" }
$game=(Resolve-Path -LiteralPath $GamePath).ProviderPath
$src=Join-Path $game 'Classic'
$dst=Join-Path $game 'ChineseStory'
$owner=Join-Path $dst '.ihnm-zh-native.txt'
if ([IO.Directory]::Exists($dst) -and
    (-not [IO.File]::Exists($owner) -or [IO.File]::ReadAllText($owner) -ne $game)) {
    throw "The target directory is already in use: $dst"
}
$data=Join-Path $dst 'Data'
$saves=Join-Path $dst 'Saves'
$exe=Join-Path $dst 'scummvm-zh.exe'
$cfg=Join-Path $dst 'zh-cn.ini'
$engine=Get-Content -LiteralPath (Join-Path $PSScriptRoot 'patch\engine.json') -Raw | ConvertFrom-Json
function FileHash([string]$p) {
    if ([IO.File]::Exists($p)) { return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash }
    return ''
}
function HexBytes([string]$value) {
    $buf = New-Object byte[] ($value.Length / 2)
    for ($i=0; $i -lt $buf.Length; $i++) { $buf[$i]=[Convert]::ToByte($value.Substring($i*2,2),16) }
    return ,$buf
}
. (Join-Path $PSScriptRoot 'PatchIO.ps1')
$jobs=@(foreach ($n in 'SCREAM.RES','SCRIPTS.RES') {
    $meta=Get-Content -LiteralPath (Join-Path $PSScriptRoot "patch\$n.json") -Raw | ConvertFrom-Json
    if ($meta.file -ne $n) { throw 'Unexpected resource manifest.' }
    [PSCustomObject]@{ Name=$n; Meta=$meta; Original=(Join-Path $src $n); Target=(Join-Path $data $n) }
})
$ready = ((FileHash $exe) -eq $engine.patched)
foreach ($job in $jobs) {
    if ((FileHash $job.Target) -ne $job.Meta.patched) { $ready=$false }
}
$shared=@('MUSICFM.RES','MUSICGM.RES','PATCH.RE_','SFX.RES','VOICESS.RES') + @(1..6 | ForEach-Object { 'VOICES' + $_ + '.RES' })
foreach ($name in $shared) {
    $sourceInfo=[IO.FileInfo](Join-Path $src $name)
    if (-not $sourceInfo.Exists) { throw "经典版原版缺少 $name，请检查 Steam 文件完整性。" }
    $linked=[IO.FileInfo](Join-Path $data $name)
    if (-not $linked.Exists -or $linked.Length -ne $sourceInfo.Length) { $ready=$false }
}
if (-not [IO.File]::Exists($cfg) -or -not [IO.File]::Exists((Join-Path $dst 'Play.cmd'))) { $ready=$false }
if ($Action -eq 'Status') {
    if (-not $ready) { Write-Host 'Not ready · 请重新运行经典版启动脚本修复。'; exit 1 }
    Write-Output 'Ready'
    return
}
if (-not $ready) {
    foreach ($job in $jobs) {
        if ((FileHash $job.Original) -ne $job.Meta.original) { throw "经典版原版资源不匹配，请检查 $($job.Name)。" }
    }
    $originalExe=Join-Path $src 'ScummVM\scummvm.exe'
    if ((FileHash $originalExe) -ne $engine.original) { throw '请使用受支持的原版 ScummVM。' }
    if (Get-Process -Name 'scummvm-zh' -ErrorAction SilentlyContinue | Where-Object Path -eq $exe) { throw 'Close the Chinese game before updating.' }
    [IO.Directory]::CreateDirectory($data) | Out-Null
    [IO.Directory]::CreateDirectory($saves) | Out-Null
    $guard=[IO.File]::Open((Join-Path $dst 'install.lock'),'OpenOrCreate','ReadWrite','None')
    if (-not [IO.File]::Exists($owner)) { [IO.File]::WriteAllText($owner,$game) }
    $work=Join-Path $dst ('.stage-' + [guid]::NewGuid().ToString('N'))
    try {
        [IO.Directory]::CreateDirectory($work) | Out-Null
        $targets=@()
        foreach ($job in $jobs) {
            if ((FileHash $job.Target) -eq $job.Meta.patched) { continue }
            $stage=Join-Path $work $job.Name
            Write-Patched $job.Original $stage $job.Meta
            $targets+=@([pscustomobject]@{ From=$stage; To=$job.Target })
        }
        if ((FileHash $exe) -ne $engine.patched) {
            $stage=Join-Path $work 'scummvm-zh.exe'
            [IO.File]::Copy($originalExe,$stage)
            $stream=[IO.File]::Open($stage,'Open','ReadWrite')
            try {
                foreach ($edit in $engine.edits) {
                    $before=HexBytes $edit.before
                    $after=HexBytes $edit.after
                    if ($before.Length -ne $after.Length) { throw 'Invalid detection metadata.' }
                    $stream.Position=$edit.offset
                    foreach ($byte in $before) { if ($stream.ReadByte() -ne $byte) { throw 'ScummVM version mismatch.' } }
                    $stream.Position=$edit.offset
                    $stream.Write($after,0,$after.Length)
                }
            } finally { $stream.Dispose() }
            if ((FileHash $stage) -ne $engine.patched) { throw 'Modified engine verification failed.' }
            $targets+=@([pscustomobject]@{ From=$stage; To=$exe })
        }
        foreach ($name in $shared) {
            $s=Join-Path $src $name
            $t=Join-Path $data $name
            if ([IO.File]::Exists($t) -and ([IO.FileInfo]$s).Length -eq ([IO.FileInfo]$t).Length) { continue }
            $stage=Join-Path $work $name
            try { New-Item -ItemType HardLink -Path $stage -Target $s -ErrorAction Stop | Out-Null }
            catch { [IO.File]::Copy($s,$stage) }
            $targets+=@([pscustomobject]@{ From=$stage; To=$t })
        }
        $done=@()
        try {
            foreach ($pair in $targets) {
                $old=$null
                if ([IO.File]::Exists($pair.To)) {
                    $old=Join-Path $work ([guid]::NewGuid().ToString('N')+'.old')
                    [IO.File]::Replace($pair.From,$pair.To,$old)
                } else { [IO.File]::Move($pair.From,$pair.To) }
                $done+=@([pscustomobject]@{ Target=$pair.To; Previous=$old })
            }
        } catch {
            foreach ($pair in $done) {
                if ($pair.Previous) { [IO.File]::Copy($pair.Previous,$pair.Target,$true) } else { [IO.File]::Delete($pair.Target) }
            }
            throw
        }
        if (-not [IO.File]::Exists($cfg)) {
            $ini=@('[scummvm]','updates_check=0','subtitles=true','speech_mute=false','fullscreen=true','aspect_ratio=false','','[ihnm]','engineid=saga','gameid=ihnm','description=I Have No Mouth - Chinese Story','platform=pc','language=zh_TW',("path="+$data),("savepath="+$saves))
            [IO.File]::WriteAllLines($cfg,$ini,(New-Object Text.UTF8Encoding($false)))
        }
        [IO.File]::WriteAllLines((Join-Path $dst 'Play.cmd'),@('@echo off','start "" "%~dp0scummvm-zh.exe" --config="%~dp0zh-cn.ini" ihnm'),[Text.Encoding]::ASCII)
    } finally {
        if ([IO.Directory]::Exists($work)) {
            foreach ($f in [IO.Directory]::GetFiles($work)) { [IO.File]::Delete($f) }
            [IO.Directory]::Delete($work)
        }
        $guard.Dispose()
    }
}
Write-Host "Ready: $exe"
if ($Action -eq 'Play') {
    Start-Process -FilePath $exe -ArgumentList @('--config="'+$cfg+'"','ihnm') -WorkingDirectory $dst
}
