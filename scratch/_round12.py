# -*- coding: ascii -*-
# Round 12: full replica of Il2CppDumper's metadata-registration discovery +
# data-section token scan, to locate the WorldModel_TypeInfo data cell
# (RR_SF_WORLDMODEL). Also self-tests the replica against a known
# script.json entry (TeleportWorldModel_TypeInfo @ 0x7457BE0).
import struct, re, sys, time

try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
MD   = BASE + r"\rebase\global-metadata.dat"
SRC  = BASE + r"\rebase\Il2CppDumper-master\Il2CppDumper\Il2Cpp\MetadataClass.cs"
OUT  = BASE + r"\rebase\_round12_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"

TD_STRIDE = 82          # empirical v39 typedef stride (2847368/82 == 34724 exactly)
REG_TYPES_OFF   = 56    # Il2CppMetadataRegistration.types
REG_TYPESCNT_OFF= 48    # Il2CppMetadataRegistration.typesCount

L = []
def log(s=""):
    print(s)
    L.append(s)

t0 = time.time()

# ---------------- PE ----------------
ga = open(GA, "rb").read()
pe = struct.unpack_from("<I", ga, 0x3C)[0]
assert ga[pe:pe+4] == b"PE\x00\x00"
nsec = struct.unpack_from("<H", ga, pe+6)[0]
optsz = struct.unpack_from("<H", ga, pe+20)[0]
magic = struct.unpack_from("<H", ga, pe+24)[0]
IB = struct.unpack_from("<Q", ga, pe+24+24)[0] if magic == 0x20b else struct.unpack_from("<I", ga, pe+24+28)[0]
sections = []
for i in range(nsec):
    o = pe + 24 + optsz + 40*i
    name = ga[o:o+8].rstrip(b"\x00").decode("ascii", "replace")
    vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", ga, o+8)
    chars = struct.unpack_from("<I", ga, o+36)[0]
    sections.append((name, vaddr, vsize, rawptr, rawsize, chars))

log("== PE sections ==")
log("  magic=%04x ImageBase=%012x" % (magic, IB))
for name, vaddr, vsize, rawptr, rawsize, chars in sections:
    tag = "DATA" if chars in (0x40000040, 0xC0000040) else ("EXEC" if chars == 0x60000020 else "?")
    log("  %-8s va=%08x vsz=%08x praw=%08x rsz=%08x chars=%08x  [%s]" %
        (name, vaddr, vsize, rawptr, rawsize, chars, tag))

DATA_CHARS = (0x40000040, 0xC0000040)
data_secs = [s for s in sections if s[5] in DATA_CHARS]

def rva_to_file(rva):
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            d = rva - vaddr
            if d < rawsize:
                return rawptr + d
    return None

def map_va(va):
    """dumper PE.MapVATR: full VA -> file offset (0 if unmapped)"""
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        if vaddr <= addr <= vaddr + vsize:
            return rawptr + (addr - vaddr)
    return 0

def in_data_ra(foff):
    if not foff:
        return False
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        if rawptr <= foff <= rawptr + rawsize:
            return True
    return False

def in_data_va(va):
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        if vaddr <= addr <= vaddr + vsize:
            return True
    return False

# ---------------- metadata header (v39) ----------------
src = open(SRC, encoding="utf-8-sig").read()
m = re.search(r"public class Il2CppGlobalMetadataHeader\s*\{(.*?)\n    \}", src, re.S)
body = m.group(1)
fields, pending = [], []
for line in body.splitlines():
    line = line.strip()
    if line.startswith("[Version("):
        pending.append(line)
        continue
    fm = re.match(r"public (uint|int) (\w+);", line)
    if fm:
        present = True
        for a in pending:
            mn = re.search(r"Min\s*=\s*([\d.]+)", a)
            mx = re.search(r"Max\s*=\s*([\d.]+)", a)
            if mn and float(mn.group(1)) > 39: present = False
            if mx and float(mx.group(1)) < 39: present = False
        if present:
            fields.append(fm.group(2))
        pending = []
    elif line and not line.startswith("//"):
        pending = []
fidx = {n: i for i, n in enumerate(fields)}

md = open(MD, "rb").read()
sanity, version = struct.unpack_from("<II", md, 0)
def hf(name):
    return struct.unpack_from("<I", md, fidx[name]*4)[0]

stringOffset = hf("stringOffset"); stringSize = hf("stringSize")
tdOff  = hf("typeDefinitionsOffset")
tdSize = hf("typeDefinitionsSize")
tdCnt  = hf("typeDefinitionsCountV39")
log("")
log("== metadata header ==")
log("  sanity=%08x version=%d  fields_parsed=%d" % (sanity, version, len(fields)))
log("  stringOffset=%08x stringSize=%08x" % (stringOffset, stringSize))
log("  typeDefinitions off=%08x size=%08x count=%d (stride check: %f)" %
    (tdOff, tdSize, tdCnt, tdSize / float(tdCnt)))
log("  fidx: stringOffset=%d tdOff=%d tdSize=%d tdCnt39=%d" %
    (fidx["stringOffset"], fidx["typeDefinitionsOffset"], fidx["typeDefinitionsSize"], fidx["typeDefinitionsCountV39"]))

def get_str(i):
    if i >= stringSize: return None
    p = stringOffset + i
    e = md.find(b"\x00", p)
    if e < 0 or e - p > 512: return None
    return md[p:e].decode("utf-8", "replace")

# ---------------- typedef targets ----------------
TARGET_NAMES = {"WorldModel", "TeleportWorldModel", "EventWorldModel",
                "VehiclesWorldModel", "SafeZoneWorldModel"}
target_td = {}   # typedef index -> (name, ns, decl)
tdArrayCnt = tdSize // TD_STRIDE   # dumper reads size/76 entries, not header count
log("")
log("== target typedefs (scanning %d entries) ==" % tdArrayCnt)
for i in range(tdArrayCnt):
    o = tdOff + i*TD_STRIDE
    ni, nsi = struct.unpack_from("<II", md, o)
    decl = struct.unpack_from("<h", md, o+10)[0]
    if ni < stringSize:
        nm = get_str(ni)
        if nm in TARGET_NAMES:
            ns = get_str(nsi) if nsi < stringSize else None
            target_td[i] = (nm, ns, decl)
log("")
log("== target typedefs found ==")
for i in sorted(target_td):
    nm, ns, decl = target_td[i]
    log("  typedef[%d] name=%s ns=%s decl=%d" % (i, nm, ns, decl))

# ---------------- metadata registration (V21 pattern) ----------------
reg_candidates = []
t1 = time.time()
for patVal in (tdCnt, tdSize // 76):
    tdcount64 = struct.pack("<q", patVal)
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        buf = ga[rawptr:rawptr+rawsize]
        pos = buf.find(tdcount64)
        while pos >= 0:
            # dumper: ReadIntPtr@addr==N, skip 8, ReadIntPtr@addr+16==N, ReadUIntPtr@addr+24
            if pos + 32 <= len(buf) and buf[pos+16:pos+24] == tdcount64:
                ptr = struct.unpack_from("<Q", buf, pos+24)[0]
                foff = map_va(ptr)
                if in_data_ra(foff) and foff + patVal*8 <= len(ga):
                    ptrs = struct.unpack_from("<%dq" % patVal, ga, foff)
                    if all(in_data_va(p) for p in ptrs):
                        reg_candidates.append(((pos + vaddr + IB) - 80, patVal))
            pos = buf.find(tdcount64, pos+8)
    if reg_candidates:
        break
reg_candidates = [r for r, p in reg_candidates]
log("  (registration scan %.1fs)" % (time.time()-t1))
log("")
log("== metadata registration ==")
log("  candidates: %s" % ["%x" % r for r in reg_candidates])
reg_va = reg_candidates[0] if reg_candidates else None
if reg_va is None:
    log("  !! NO REGISTRATION FOUND")
    sys.exit(1)
regfoff = map_va(reg_va)
if not regfoff:
    log("  !! registration unmappable"); sys.exit(1)
gc_cnt, gc, gi_cnt, gi, gmt_cnt, gmt, typesCnt, typesRva = struct.unpack_from("<QQQQQQQQ", ga, regfoff)
log("  registration va=%012x rva=%08x" % (reg_va, reg_va - IB))
log("  genericClasses=%d/%012x genericInsts=%d/%012x genericMethodTable=%d/%012x" %
    (gc_cnt, gc, gi_cnt, gi, gmt_cnt, gmt))
log("  typesCount=%d types=%012x" % (typesCnt, typesRva))

typesFoff = map_va(typesRva)
if not typesFoff or typesFoff + typesCnt*8 > len(ga):
    log("  !! types array unreadable"); sys.exit(1)
typePtrs = struct.unpack_from("<%dQ" % typesCnt, ga, typesFoff)

# ---------------- type name resolver ----------------
def td_name(td):
    """md typeDefinitions name/namespace at typedef index td (stride 82)."""
    if td < 0 or td >= tdArrayCnt: return None, None
    o = tdOff + td*TD_STRIDE
    ni, nsi = struct.unpack_from("<II", md, o)
    return get_str(ni), (get_str(nsi) if nsi < stringSize else None)

def resolve_type(idx):
    """-> (tenum, datapoint, name, ns, decl, stride) or None.
    Probe3: types[] entries are 16-byte {u64 datapoint, u32 bits, u32 attrs};
    for CLASS/VALUETYPE the datapoint IS the typeDefinitions index directly
    (stride 82), NOT a typeHandle -- types[59334].datapoint = 22820 =
    DebugRenderSetup, matching script.json cell 122023520."""
    if idx >= typesCnt: return None
    o = map_va(typePtrs[idx])
    if not o: return None
    datapoint, bits = struct.unpack_from("<QI", ga, o)
    tenum = (bits >> 16) & 0xFF
    if tenum in (0x11, 0x12):   # VALUETYPE / CLASS
        td = int(datapoint)
        if 0 <= td < tdArrayCnt:
            nm, ns = td_name(td)
            if nm is not None:
                if td in target_td:
                    return (tenum, datapoint, nm, ns, target_td[td][2], TD_STRIDE)
                return (tenum, datapoint, nm, ns, None, TD_STRIDE)
    return (tenum, datapoint, None, None, None, None)

# ---------------- token scan over Data sections ----------------
usage_counts = [0]*8
type1_resolved = 0
name_resolved = 0
samples = []
hits = []
scan_total = 0
t2 = time.time()
for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
    buf = ga[rawptr:rawptr+rawsize]
    n = len(buf) - (len(buf) % 8)
    for pos in range(0, n-7, 8):
        tok = struct.unpack_from("<Q", buf, pos)[0]
        if tok >= 0xFFFFFFFF: continue
        usage = (tok & 0xE0000000) >> 29
        if usage < 1 or usage > 6: continue
        idxv = (tok & 0x1FFFFFFE) >> 1
        if tok != ((usage << 29) | (idxv << 1)) + 1: continue
        usage_counts[usage] += 1
        scan_total += 1
        if usage == 1:
            r = resolve_type(idxv)
            type1_resolved += 1
            if r and r[2] is not None:
                name_resolved += 1
                if len(samples) < 10:
                    samples.append((pos + vaddr, idxv, r[2], r[3]))
                if r[2] == "WorldModel" and r[3] == "Models.Models.WorldModel":
                    hits.append((pos + vaddr, idxv, tok, r))
log("")
log("== token scan (Data sections, %.1fs) ==" % (time.time()-t2))
log("  valid tokens by usage: %s (total=%d)" % (usage_counts[1:], scan_total))
log("  usage=1 tokens: %d, named: %d" % (type1_resolved, name_resolved))
log("  first named samples:")
for va, idxv, nm, ns in samples:
    log("    va=%08x idx=%d name=%s ns=%s" % (va, idxv, nm, ns))
log("  WorldModel hits: %d" % len(hits))
for va, idxv, tok, r in hits:
    log("    HIT va=%08x idx=%d tok=%016x tenum=%d datapoint=%012x stride=%s" % (va, idxv, tok, r[0], r[1], r[5]))

# ---------------- self-test ----------------
log("")
log("== self-test: script.json anchors 122023520/122023528 ==")
st_rva = 122023520   # script.json: DebugRenderSetup_TypeInfo; +8: TeleportWorldModel
st_off = rva_to_file(st_rva)
if st_off:
    for k, expect in ((0, "DebugRenderSetup"), (8, "TeleportWorldModel")):
        tok = struct.unpack_from("<Q", ga, st_off+k)[0]
        usage = (tok & 0xE0000000) >> 29
        idxv = (tok & 0x1FFFFFFE) >> 1
        valid = (tok < 0xFFFFFFFF and 1 <= usage <= 6 and tok == ((usage << 29) | (idxv << 1)) + 1)
        log("  +%d rva=%08x token=%016x usage=%d idx=%d valid=%s" % (k, st_rva+k, tok, usage, idxv, valid))
        if valid and usage == 1:
            r = resolve_type(idxv)
            ok = "OK" if r and r[2] == expect else "MISMATCH(expect %s)" % expect
            log("       resolve -> tenum=%s datapoint=%012x name=%s ns=%s  [%s]" %
                (hex(r[0]) if r else "?", r[1] if r else -1, r[2] if r else "?", r[3] if r else "?", ok))

# ---------------- extended scan if no hit ----------------
if not hits:
    log("")
    log("== EXTENDED SCAN: all sections (dumper-classified Data may have missed it) ==")
    ext_hits = []
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        buf = ga[rawptr:rawptr+rawsize]
        n = len(buf) - (len(buf) % 8)
        cnt = 0
        for pos in range(0, n-7, 8):
            tok = struct.unpack_from("<Q", buf, pos)[0]
            if tok >= 0xFFFFFFFF: continue
            usage = (tok & 0xE0000000) >> 29
            if usage != 1: continue
            idxv = (tok & 0x1FFFFFFE) >> 1
            if tok != ((1 << 29) | (idxv << 1)) + 1: continue
            cnt += 1
            r = resolve_type(idxv)
            if r and r[2] in TARGET_NAMES:
                ext_hits.append((name, pos + vaddr, idxv, tok, r))
        log("  section %-8s usage1 tokens=%d" % (name, cnt))
    log("  ext hits: %d" % len(ext_hits))
    for sec, va, idxv, tok, r in ext_hits:
        log("    EXT %-8s va=%08x idx=%d tok=%016x name=%s ns=%s decl=%d" %
            (sec, va, idxv, tok, r[2], r[3], r[4]))

log("")
log("elapsed %.1fs" % (time.time()-t0))

with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")

with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 12 - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("Goal: locate WorldModel_TypeInfo data cell (RR_SF_WORLDMODEL) via full\n"
            "replica of dumper registration discovery + data-section token scan.\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)