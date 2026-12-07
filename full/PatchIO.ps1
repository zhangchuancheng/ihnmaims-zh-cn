function Get-Sha([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

function Write-Patched([string]$Source, [string]$Output, $Patch) {
    $inputStream = [IO.File]::OpenRead($Source)
    try {
        $outStream = [IO.File]::Open($Output, [IO.FileMode]::CreateNew)
        try {
            $buffer = New-Object byte[] (512KB)
            foreach ($op in $Patch.operations) {
                if ($op -is [string]) {
                    $bytes = [Convert]::FromBase64String($op)
                    $outStream.Write($bytes, 0, $bytes.Length)
                } else {
                    $inputStream.Position = [long]$op[0]
                    $remaining = [long]$op[1]
                    while ($remaining -gt 0) {
                        $amount = $inputStream.Read($buffer, 0, [int][Math]::Min($remaining, $buffer.Length))
                        if ($amount -eq 0) { throw 'Unexpected end of the original resource.' }
                        $outStream.Write($buffer, 0, $amount)
                        $remaining -= $amount
                    }
                }
            }
            if ($outStream.Length -ne $Patch.length) { throw 'Output length check failed.' }
        } finally { $outStream.Dispose() }
    } finally { $inputStream.Dispose() }
    if ((Get-Sha $Output) -ne $Patch.patched) { throw "Output checksum failed for $($Patch.file)." }
}

