param([Parameter(Mandatory)][string]$NdkRoot)
$ErrorActionPreference = 'Stop'
$bin = Join-Path $NdkRoot 'toolchains/llvm/prebuilt/windows-x86_64/bin'
foreach ($sub in @('', 'alternate', 'br24')) {
    $dir = if ($sub) { Join-Path "$PSScriptRoot/out" $sub } else { Join-Path $PSScriptRoot 'out' }
    foreach ($mode in @('plain', 'indexed')) {
        $ll = Join-Path $dir "$mode.ll"
        if ($mode -eq 'indexed') { & python "$PSScriptRoot/test_host.py" generate "$dir/fixture.pcode.tsv" $ll --indexed }
        else { & python "$PSScriptRoot/test_host.py" generate "$dir/fixture.pcode.tsv" $ll }
        if ($LASTEXITCODE -ne 0) { throw 'IR generation failed' }
        & "$bin/clang.exe" --target=x86_64-pc-windows-msvc -O2 -Wno-override-module -c $ll -o "$dir/$mode.obj"
        if ($LASTEXITCODE -ne 0) { throw 'Windows compilation failed' }
        & "$bin/ld.lld.exe" -flavor link /dll /noentry /export:translated "/out:$dir/$mode.dll" "$dir/$mode.obj"
        if ($LASTEXITCODE -ne 0) { throw 'Windows linking failed' }
        & python "$PSScriptRoot/test_host.py" compare "$dir/$mode.dll" $dir
        if ($LASTEXITCODE -ne 0) { throw 'Differential comparison failed' }
    }
}
