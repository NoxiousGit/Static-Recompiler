// Export raw SLEIGH P-code from the original synthetic fixture below.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.pcode.PcodeOp;
import ghidra.program.model.pcode.Varnode;
import java.io.PrintWriter;
import java.nio.charset.StandardCharsets;
import java.util.HexFormat;

public class ExportFixturePcode extends GhidraScript {
    private Address symbol(String name) {
        var symbols = currentProgram.getSymbolTable().getAllSymbols(true);
        while (symbols.hasNext()) {
            var symbol = symbols.next();
            if (symbol.getName().equals(name) || symbol.getName().equals("_" + name)) {
                return symbol.getAddress();
            }
        }
        throw new IllegalStateException("Missing symbol " + name);
    }

    private String node(Varnode node) {
        if (node == null) return "-";
        var address = node.getAddress();
        var register = currentProgram.getRegister(address, node.getSize());
        return String.format("%s:%x:%d:%s", address.getAddressSpace().getName(),
            node.getOffset(), node.getSize(), register == null ? "-" : register.getName());
    }

    @Override
    public void run() throws Exception {
        Address entry = symbol("fixture_entry");
        Address thumb = symbol("fixture_thumb");
        Address end = symbol("fixture_end");
        if (end.subtract(entry) != 68 || thumb.subtract(entry) != 56) {
            throw new IllegalStateException("Unexpected fixture extent or Thumb entry");
        }
        try (PrintWriter out = new PrintWriter(getScriptArgs()[0], StandardCharsets.UTF_8)) {
            out.printf("meta\t%s\t%s\t%x\t%x\t%x\t%x%n", currentProgram.getExecutableFormat(),
                currentProgram.getLanguageID(), entry.getOffset(), thumb.getOffset(),
                end.getOffset(), entry.getAddressSpace().getSpaceID());
            var thumbMode = currentProgram.getRegister("TMode");
            for (Address address = entry; address.compareTo(end) < 0;) {
                var insn = currentProgram.getListing().getInstructionAt(address);
                if (insn == null) {
                    disassemble(address);
                    insn = currentProgram.getListing().getInstructionAt(address);
                }
                if (insn == null) throw new IllegalStateException("Undecoded instruction at " + address);
                var mode = currentProgram.getProgramContext().getValue(thumbMode, address, false);
                int expected = address.compareTo(thumb) < 0 ? 0 : 1;
                if (mode == null || mode.intValue() != expected) {
                    throw new IllegalStateException("Wrong ARM/Thumb mode at " + address + ": " + mode);
                }
                out.printf("insn\t%x\t%d\t%s\t%s%n", address.getOffset(), expected,
                    HexFormat.of().formatHex(insn.getBytes()), insn.getMnemonicString());
                for (PcodeOp op : insn.getPcode()) {
                    out.printf("op\t%s\t%s", op.getMnemonic(), node(op.getOutput()));
                    for (Varnode input : op.getInputs()) out.printf("\t%s", node(input));
                    if (op.getOpcode() == PcodeOp.CALLOTHER) {
                        out.printf("\tuser=%s", currentProgram.getLanguage().getUserDefinedOpName((int) op.getInput(0).getOffset()));
                    }
                    out.println();
                }
                address = address.add(insn.getLength());
            }
            var relocs = currentProgram.getRelocationTable().getRelocations();
            while (relocs.hasNext()) {
                var reloc = relocs.next();
                out.printf("reloc\t%x\t%d\t%s%n", reloc.getAddress().getOffset(), reloc.getType(), reloc.getStatus());
            }
            if (out.checkError()) throw new IllegalStateException("Could not write P-code export");
        }
    }
}
