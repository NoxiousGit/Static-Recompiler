param([string]$Serial = '', [string]$Adb = 'adb.exe', [switch]$Alternate,
    [switch]$Relocated, [string]$CorpusDirectory = '', [int]$MemorySize = 64,
    [ValidateRange(1, 50)][int]$Runs = 5)

$ErrorActionPreference = 'Stop'
if (($Alternate -and $Relocated) -or ($CorpusDirectory -and ($Alternate -or $Relocated))) {
    throw 'Choose one corpus directory or fixture selector'
}
$OutDir = if ($CorpusDirectory) { (Resolve-Path -LiteralPath $CorpusDirectory).Path } else {
    Join-Path $PSScriptRoot $(if ($Relocated) { 'out/br24' } elseif ($Alternate) { 'out/alternate' } else { 'out' })
}
$Log = Join-Path $OutDir galaxy.txt
$Binary = Join-Path $OutDir static-fixture-arm64
$InputFile = Join-Path $OutDir cases.bin
$OutputFile = Join-Path $OutDir galaxy-arm64.bin

if (!$Serial) {
    $Serial = & $Adb get-serialno
    if ($LASTEXITCODE -ne 0 -or !$Serial) { throw 'ADB needs one connected device or -Serial' }
}
function Invoke-Device {
    $result = & $Adb -s $Serial @args
    if ($LASTEXITCODE -ne 0) { throw "adb $args failed ($LASTEXITCODE)" }
    $result
}

$model = Invoke-Device shell getprop ro.product.model
$abi = Invoke-Device shell getprop ro.product.cpu.abi
$sdk = Invoke-Device shell getprop ro.build.version.sdk
if ($model -notmatch '^SM-S916' -or $abi -ne 'arm64-v8a') {
    throw "Expected Galaxy S23+ arm64-v8a, found $model $abi"
}
"model=$model abi=$abi sdk=$sdk" | Set-Content -LiteralPath $Log
$remote = '/data/local/tmp/nitro-static-' + [guid]::NewGuid().ToString('N')
Invoke-Device shell mkdir $remote
try {
    Invoke-Device push $Binary "$remote/fixture"
    Invoke-Device push $InputFile "$remote/cases.bin"
    Invoke-Device shell chmod 700 "$remote/fixture"
    foreach ($file in @('fixture', 'cases.bin')) {
        $local = if ($file -eq 'fixture') { $Binary } else { $InputFile }
        $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $local).Hash.ToLowerInvariant()
        $deviceHash = ((Invoke-Device shell sha256sum "$remote/$file") -split '\s+')[0]
        if ($hash -ne $deviceHash) { throw "Transfer hash mismatch for $file" }
        "sha256 $file $hash" | Add-Content -LiteralPath $Log
    }
    $referenceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $OutDir windows-armv6.bin)).Hash.ToLowerInvariant()
    foreach ($run in 1..$Runs) {
        $result = Invoke-Device shell "$remote/fixture" "$remote/cases.bin" "$remote/result.bin"
        $runHash = ((Invoke-Device shell sha256sum "$remote/result.bin") -split '\s+')[0]
        if ($runHash -ne $referenceHash) { throw "Differential hash mismatch in run $run" }
        "run=$run $result sha256=$runHash" | Tee-Object -Append -FilePath $Log
    }
    $deviceHash = ((Invoke-Device shell sha256sum "$remote/result.bin") -split '\s+')[0]
    Invoke-Device pull "$remote/result.bin" $OutputFile
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $OutputFile).Hash.ToLowerInvariant()
    if ($hash -ne $deviceHash) { throw 'Transfer hash mismatch for result' }
    "sha256 result.bin $hash" | Add-Content -LiteralPath $Log
} finally {
    Invoke-Device shell rm -f "$remote/fixture" "$remote/cases.bin" "$remote/result.bin"
    Invoke-Device shell rmdir $remote
}
& python (Join-Path $PSScriptRoot reference.py) compare $OutDir --memory-size $MemorySize | Tee-Object -Append -FilePath $Log
if ($LASTEXITCODE -ne 0) { throw 'Differential comparison failed' }
