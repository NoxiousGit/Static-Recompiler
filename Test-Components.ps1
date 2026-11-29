param([Parameter(Mandatory)][string]$NdkRoot, [Parameter(Mandatory)][string]$AndroidJar)
$ErrorActionPreference='Stop'
$bin=Join-Path $NdkRoot 'toolchains/llvm/prebuilt/windows-x86_64/bin'
$dst=Join-Path $PSScriptRoot 'out/component-tests'
New-Item -ItemType Directory -Force "$dst/java" | Out-Null
& "$bin/clang.exe" --target=x86_64-pc-windows-msvc -ffreestanding -fno-builtin -O2 -Wall -Wextra -Werror -I "$PSScriptRoot/tests/include" -c "$PSScriptRoot/tests/test_guest_free_list.c" -o "$dst/heap.obj"
if ($LASTEXITCODE -ne 0) { throw 'C compilation failed' }
& "$bin/ld.lld.exe" -flavor link /dll /noentry /export:test_free_list "/out:$dst/heap.dll" "$dst/heap.obj"
if ($LASTEXITCODE -ne 0) { throw 'C linking failed' }
& python -c 'import ctypes,sys; r=ctypes.CDLL(sys.argv[1]).test_free_list(); print("free list:", "PASS" if r == 0 else "FAIL " + str(r)); sys.exit(r)' "$dst/heap.dll"
if ($LASTEXITCODE -ne 0) { throw 'C test failed' }
& javac -encoding UTF-8 --release 8 -classpath $AndroidJar -d "$dst/java" "$PSScriptRoot/launcher/android/src/org/staticrecompiler/launcher/DocumentAccess.java"
if ($LASTEXITCODE -ne 0) { throw 'Android helper compilation failed' }
Write-Output 'Android helper compiled against android.jar; device behavior not tested'
