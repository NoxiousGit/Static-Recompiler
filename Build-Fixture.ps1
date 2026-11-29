param(
    [string]$NdkRoot = '',
    [string]$GhidraRoot = $env:GHIDRA_ROOT,
    [switch]$Alternate,
    [switch]$Relocated,
    [switch]$SkipOracle
)

$ErrorActionPreference = 'Stop'
if ($Alternate -and $Relocated) { throw 'Choose -Alternate or -Relocated' }
$OutDir = Join-Path $PSScriptRoot $(if ($Relocated) { 'out/br24' } elseif ($Alternate) { 'out/alternate' } else { 'out' })
$null = New-Item -ItemType Directory -Force -Path $OutDir
if (!$NdkRoot) {
    $sdk = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else {
        Split-Path (Split-Path (Get-Command adb.exe).Source -Parent) -Parent
    }
    $NdkRoot = Join-Path $sdk 'ndk/29.0.14206865'
}
$BinDir = Join-Path $NdkRoot 'toolchains/llvm/prebuilt/windows-x86_64/bin'
$Ghidra = Join-Path $GhidraRoot 'support/analyzeHeadless.bat'

function Invoke-Tool([string]$Program) {
    & $Program @args
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}

function Export-Pcode([string]$Tag) {
    $unique = 'StaticFixture' + [guid]::NewGuid().ToString('N')
    $pcode = Join-Path $OutDir "$Tag.pcode.tsv"
    $arguments = @(
        $OutDir, $unique, '-import', "$OutDir/$Tag.macho", '-deleteProject', '-scriptPath', $PSScriptRoot,
        '-postScript', 'ExportFixturePcode.java', $pcode, '-log', "$OutDir/$Tag.ghidra.log",
        '-scriptlog', "$OutDir/$Tag.script.log"
    )
    & $Ghidra @arguments *> "$OutDir/$Tag.ghidra-console.log"
    if ($LASTEXITCODE -ne 0 -or !(Select-String -Quiet -LiteralPath "$OutDir/$Tag.ghidra-console.log" -Pattern 'Post-analysis succeeded') -or
        !(Test-Path -LiteralPath $pcode)) {
        Get-Content -LiteralPath "$OutDir/$Tag.ghidra-console.log" -Tail 20
        throw "Ghidra export failed for $Tag"
    }
}

$oldCache = $env:XDG_CACHE_HOME
$oldConfig = $env:XDG_CONFIG_HOME
$env:XDG_CACHE_HOME = Join-Path $OutDir ghidra-cache
$env:XDG_CONFIG_HOME = Join-Path $OutDir ghidra-config
try {
    $Defines = @()
    if ($Alternate) { $Defines = @('-DFIXTURE_ALTERNATE') }
    if ($Relocated) {
        Invoke-Tool "$BinDir/clang.exe" --target=armv6-apple-ios3.0 -x assembler-with-cpp -DFIXTURE_RELOCATION_PROBE -c "$PSScriptRoot/fixture.s" -o "$OutDir/unresolved.macho"
        Invoke-Tool python "$PSScriptRoot/macho_arm_br24.py" "$OutDir/unresolved.macho" "$OutDir/fixture.macho" "$OutDir/relocations.json"
    } else {
        Invoke-Tool "$BinDir/clang.exe" --target=armv6-apple-ios3.0 -x assembler-with-cpp @Defines -c "$PSScriptRoot/fixture.s" -o "$OutDir/fixture.macho"
    }
    Invoke-Tool "$BinDir/llvm-objdump.exe" --macho --private-headers --reloc --full-contents "$OutDir/fixture.macho" |
        Set-Content "$OutDir/fixture-macho.txt"
    Export-Pcode fixture
    if (!$Alternate -and !$Relocated) {
        Invoke-Tool "$BinDir/clang.exe" --target=armv6-apple-ios3.0 -x assembler-with-cpp -DFIXTURE_RELOCATION_PROBE -c "$PSScriptRoot/fixture.s" -o "$OutDir/fixture-reloc.macho"
        Invoke-Tool "$BinDir/llvm-objdump.exe" --macho --private-headers --reloc --full-contents "$OutDir/fixture-reloc.macho" |
            Set-Content "$OutDir/fixture-reloc-macho.txt"
        Export-Pcode fixture-reloc
        $negativeTarget = Join-Path $OutDir ("rejected-" + [guid]::NewGuid().ToString('N') + ".ll")
        $diagnostic = & python "$PSScriptRoot/lower.py" "$OutDir/fixture-reloc.pcode.tsv" $negativeTarget 2>&1
        if ($LASTEXITCODE -eq 0 -or (Test-Path -LiteralPath $negativeTarget) -or
            "$diagnostic" -notmatch 'fixture requires relocation handling.*UNSUPPORTED') {
            throw 'Expected rejection of the unsupported Mach-O relocation'
        }
        "$diagnostic" | Set-Content "$OutDir/relocation-rejection.txt"
    }
} finally {
    $env:XDG_CACHE_HOME = $oldCache
    $env:XDG_CONFIG_HOME = $oldConfig
}

Invoke-Tool python "$PSScriptRoot/lower.py" "$OutDir/fixture.pcode.tsv" "$OutDir/fixture.ll" |
    Tee-Object -FilePath "$OutDir/lowering.txt"
Invoke-Tool "$BinDir/clang.exe" --target=aarch64-linux-android26 -O2 -Wno-override-module -Wall -Wextra -Werror "$OutDir/fixture.ll" "$PSScriptRoot/driver.c" -o "$OutDir/static-fixture-arm64"
Invoke-Tool "$BinDir/llvm-readobj.exe" --file-header --needed-libs "$OutDir/static-fixture-arm64" |
    Set-Content "$OutDir/arm64-elf.txt"
if (!(Select-String -Quiet -LiteralPath "$OutDir/arm64-elf.txt" -Pattern EM_AARCH64)) {
    throw 'Expected an ELF AArch64 binary'
}
Invoke-Tool "$BinDir/llvm-objdump.exe" -d --disassemble-symbols=translated "$OutDir/static-fixture-arm64" |
    Set-Content "$OutDir/arm64-translated.asm"
if (!$SkipOracle) {
    Invoke-Tool python "$PSScriptRoot/reference.py" generate $OutDir |
        Tee-Object -FilePath "$OutDir/windows.txt"
}

