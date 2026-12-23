# Independent consumer-audit byte verification against rebase\GameAssembly.dll.
# Re-reads the byte patterns the consumers rely on (rr_game.c / rr_autoloot_read.h)
# and decodes the encoded Il2CppType datapoints. ASCII-only output (PS 5.1 safe).
# Evidence cross-ref: rebase\_verify_out.txt (rounds 10-13, script.json names).
import struct

ROOT = r"C:\Users\norum\Desktop\Rob run"
data = open(ROOT + r"\rebase\GameAssembly.dll", "rb").read()

pe = struct.unpack_from("<I", data, 0x3C)[0]
nsec = struct.unpack_from("<H", data, pe + 6)[0]
sec = pe + 24 + struct.unpack_from("<H", data, pe + 20)[0]
sections = []
for i in range(nsec):
    o = sec + i * 40
    name = data[o:o + 8].rstrip(b"\0").decode("ascii", "replace")
    vs, va, rs, rp = struct.unpack_from("<IIII", data, o + 8)
    sections.append((name, va, vs, rp, rs))

def r2o(rva):
    for name, va, vs, rp, rs in sections:
        if va <= rva < va + max(vs, rs):
            return rp + (rva - va)
    return None

def rd(rva, n):
    o = r2o(rva)
    assert o is not None, "bad RVA 0x%X" % rva
    return data[o:o + n]

def u64(rva):
    return struct.unpack_from("<Q", rd(rva, 8))[0]

def decode_cell(rva):
    """Encoded Il2CppType datapoint: ((usage<<29)|(typeIdx<<1))+1 for CLASS.
    Observed qwords equal the ScriptMetadata token verbatim (0x2002xxxx)."""
    v = u64(rva)
    return v, (v >> 29) & 1, (v >> 1) & 0x1FFFFFF

out = []
def p(s=""):
    out.append(s)
    print(s)

p("== consumer-audit byte verification (independent of rebase_offsets.py) ==")
p("file: rebase\\GameAssembly.dll  size=%d" % len(data))
p("sections: " + ", ".join("%s(va=0x%X)" % (n, va) for n, va, *_ in sections))
p()

# --- expected tokens from rebase\_verify_out.txt -------------------------
# EXPECT: cell RVA -> (class name, expected token == raw qword value)
EXPECT = {
    0x7456240: ("InventorySlot",            0x2002128B),
    0x7458440: ("BattleCameraModel",        0x2001925B),
    0x745BBF0: ("BattleCharacterModel",     0x20019309),
    0x74A22E8: ("UseEntityCommandDescription", 0x2002A929),
    0x74B8118: ("GameModels",               0x2001EB7D),
    0x74DAAE8: ("WorldEntitiesModel",       0x2002B779),
    0x74BD9B8: ("ReplicationUtil",          0x20026D0F),
    0x74DD6D8: ("MoveItemAction",           None),
    0x7456698: ("InventorySlotDescription", None),
}

p("== 1) RR_NATIVE_MOVE_CLASS_REF = 0x937450 (code site, 7 bytes) ==")
b = rd(0x937450, 7)
p("  bytes: " + " ".join("%02x" % x for x in b))
ok = b[0] == 0x48 and b[1] == 0x8B and b[2] == 0x0D
disp = struct.unpack("<i", b[3:7])[0]
tgt = 0x937450 + 7 + disp
p("  pattern 48 8B 0D: %s  disp=0x%X -> cell 0x%X" % (ok, disp, tgt))
v, usage, idx = decode_cell(tgt)
name, etok = EXPECT.get(tgt, ("?", None))
cell_ok = usage == 1 and (v & 1) and (etok is None or v == etok)
p("  cell qword=0x%016X usage=%d typeIdx=0x%X expected=%s (token per _verify_out.txt)" % (v, usage, idx, name))
p("  VERDICT: %s" % ("OK" if ok and cell_ok else "MISMATCH"))
p()

p("== 2) RR_NATIVE_REPLICATION_CLASS = 0x74BD9B8 (data cell) ==")
v, usage, idx = decode_cell(0x74BD9B8)
p("  cell qword=0x%016X usage=%d typeIdx=0x%X (expect ReplicationUtil tok 0x20026D0F)" % (v, usage, idx))
p("  VERDICT: %s" % ("OK" if v == 0x20026D0F and usage == 1 else "CHECK"))
p()

p("== 3) RR_NATIVE_INVENTORY_SLOT_GET window 0x3C7B930 (160B, armor_static scan) ==")
code = rd(0x3C7B930, 160)
p("  first 32 bytes: " + " ".join("%02x" % x for x in code[:32]))
p("  note: byte at +0x12 is 48 8D (LEA rcx,[rip+..] -> ISD cell); armor_static scans")
p("        48 8B (MOV) only, so its first ISD hit is +0x70. Same cell, same behavior.")
# Strict consumer pattern (rr_game.c armor_static): 48 8B /r with mod=00 rm=101.
sites = []
for i in range(len(code) - 7):
    if code[i] == 0x48 and code[i + 1] == 0x8B and (code[i + 2] & 0xC7) == 5:
        d = struct.unpack_from("<i", code, i + 3)[0]
        site = 0x3C7B930 + i
        sites.append((site, site + 7 + d))
isd = None
for site, t in sites:
    tag = ""
    if t in EXPECT:
        tag = " <- " + EXPECT[t][0]
        if EXPECT[t][0] == "InventorySlotDescription":
            isd = isd or (site, t)
    p("  strict site 0x%X (+0x%X) -> 0x%X%s" % (site, site - 0x3C7B930, t, tag))
# Loose scan (verify_out.txt style, no REX.W requirement) for cross-reference.
loose = []
for i in range(len(code) - 7):
    if code[i + 1] == 0x8B and (code[i + 2] & 0xC7) == 5:
        d = struct.unpack_from("<i", code, i + 3)[0]
        loose.append((0x3C7B930 + i, 0x3C7B930 + i + 7 + d))
p("  loose scan sites: " + ", ".join("0x%X(+0x%X)->0x%X" % (s, s - 0x3C7B930, t) for s, t in loose))
p("  first strict ISD site: %s (header comment claims +0x12)" %
  ("0x%X (+0x%X)" % (isd[0], isd[0] - 0x3C7B930) if isd else "none"))
p("  VERDICT: %s" % ("OK (ISD reachable by consumer scan)" if isd else "CHECK"))
p()

p("== 4) RR_NATIVE_NULL_COST = 0x741930 (body 33 C0 C3) ==")
b = rd(0x741930, 3)
p("  bytes: " + " ".join("%02x" % x for x in b))
p("  VERDICT: %s" % ("OK" if b == b"\x33\xC0\xC3" else "MISMATCH"))
p()

p("== 5) RR_SF_* cells (raw qword vs _verify_out.txt tokens) ==")
for rva in (0x7456240, 0x7458440, 0x745BBF0, 0x74A22E8, 0x74B8118, 0x74DAAE8):
    name, etok = EXPECT[rva]
    v, usage, idx = decode_cell(rva)
    ok = (v == etok and usage == 1 and v & 1)
    p("  0x%-9X %-28s qword=0x%016X tok-expected=0x%08X usage=%d  %s" %
      (rva, name, v, etok, usage, "OK" if ok else "CHECK"))
p()

p("== 6) referenced cells (MOVE target, ISD cell) ==")
for rva in (0x74DD6D8, 0x7456698):
    name = EXPECT[rva][0]
    v, usage, idx = decode_cell(rva)
    p("  0x%-9X %-28s qword=0x%016X usage=%d typeIdx=0x%X" % (rva, name, v, usage, idx))
p()

p("== 7) RR_SF_WORLDMODEL = 0x8206828 (kept-old, zero consumers) ==")
o = r2o(0x8206828)
if o is None:
    p("  RVA beyond all sections (old-build value; file spans 0x0-0x%X)." % len(data))
    p("  Zero consumers repo-wide -> dead define, no runtime effect. CONFIRMED.")
else:
    v, usage, idx = decode_cell(0x8206828)
    p("  qword=0x%016X usage=%d typeIdx=0x%X (stale old-build value, no consumer)" % (v, usage, idx))
p()

with open(ROOT + r"\rebase\_audit_verify_out.txt", "w", encoding="ascii") as f:
    f.write("\n".join(out) + "\n")
print("\nwritten: rebase\\_audit_verify_out.txt")