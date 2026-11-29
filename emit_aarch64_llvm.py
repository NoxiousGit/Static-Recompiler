"""Emit verified AArch64 Android assembly with LLVM 21 under Linux or WSL."""

import argparse
import ctypes as C
from pathlib import Path


def emit(source, output, passes, *, verbose=False, optlevel=0):
    llvm = C.CDLL("libLLVM.so.21.1")
    pointer = C.c_void_p
    address = C.POINTER(pointer)
    string = C.c_char_p
    message = C.POINTER(string)

    def function(name, result, *arguments):
        operation = getattr(llvm, name)
        operation.restype = result
        operation.argtypes = arguments
        return operation

    for component in ("TargetInfo", "Target", "TargetMC", "AsmPrinter"):
        function("LLVMInitializeAArch64" + component, None)()
    options = (string * 5)(b"static_codegen", b"--aarch64-min-jump-table-entries=4",
                           b"--global-isel=false", b"--asm-verbose=true" if verbose else b"--asm-verbose=false",
                           b"--fast-isel=false")
    function("LLVMParseCommandLineOptions", None, C.c_int, message, string)(
        len(options), options, b"Offline Android AOT")

    error = string()
    buffer = pointer()
    module = pointer()
    target = pointer()
    triple = b"aarch64-unknown-linux-android28"
    context = function("LLVMContextCreate", pointer)()
    open_ir = function("LLVMCreateMemoryBufferWithContentsOfFile", C.c_int, string, address, message)
    parse_ir = function("LLVMParseIRInContext", C.c_int, pointer, pointer, address, message)
    verify = function("LLVMVerifyModule", C.c_int, pointer, C.c_int, message)
    select_target = function("LLVMGetTargetFromTriple", C.c_int, string, address, message)
    if open_ir(bytes(source), C.byref(buffer), C.byref(error)) or parse_ir(
            context, buffer, C.byref(module), C.byref(error)):
        raise SystemExit(error.value.decode())
    if verify(module, 2, C.byref(error)) or select_target(triple, C.byref(target), C.byref(error)):
        raise SystemExit(error.value.decode())
    print("LLVM IR verified", flush=True)

    create_machine = function("LLVMCreateTargetMachine", pointer, pointer, string, string, string,
                              C.c_int, C.c_int, C.c_int)
    machine = create_machine(target, triple, b"generic", b"", optlevel, 2, 0)
    if not machine:
        raise SystemExit("Could not create the AArch64 PIC target")
    if verbose:
        function("LLVMSetTargetMachineAsmVerbosity", None, pointer, C.c_int)(machine, 1)
    layout = function("LLVMCreateTargetDataLayout", pointer, pointer)(machine)
    layout_string = function("LLVMCopyStringRepOfTargetData", string, pointer)(layout)
    function("LLVMSetTarget", None, pointer, string)(module, triple)
    function("LLVMSetDataLayout", None, pointer, string)(module, layout_string)

    if passes:
        settings = function("LLVMCreatePassBuilderOptions", pointer)()
        run = function("LLVMRunPasses", pointer, pointer, string, pointer, pointer)
        failure = run(module, passes.encode(), machine, settings)
        function("LLVMDisposePassBuilderOptions", None, pointer)(settings)
        if failure:
            raise SystemExit(function("LLVMGetErrorMessage", string, pointer)(failure).decode())
        if verify(module, 2, C.byref(error)):
            raise SystemExit(error.value.decode())
        print(f"LLVM {passes} verified", flush=True)

    filename = C.create_string_buffer(bytes(output))
    emit_file = function("LLVMTargetMachineEmitToFile", C.c_int, pointer, pointer, pointer, C.c_int, message)
    if emit_file(machine, module, filename, 0, C.byref(error)):
        raise SystemExit(error.value.decode())
    print("LLVM emitted AArch64 Android assembly")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--simplify-cfg", action="store_true")
    parser.add_argument("--early-cse", action="store_true")
    parser.add_argument("--pipeline", help="Explicit LLVM optimization pipeline")
    parser.add_argument("--optlevel", type=int, choices=range(4), default=0)
    parser.add_argument("--verbose-asm", action="store_true")
    args = parser.parse_args()
    passes = [name for enabled, name in ((args.simplify_cfg, "simplifycfg"), (args.early_cse, "early-cse"))
              if enabled]
    if args.pipeline and passes:
        parser.error("Use either the explicit pipeline or individual pass switches")
    emit(args.input, args.output, args.pipeline or ",".join(passes),
         verbose=args.verbose_asm, optlevel=args.optlevel)

