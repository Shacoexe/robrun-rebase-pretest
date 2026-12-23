# -*- coding: ascii -*-
# Probe 3: why does resolve_type fail?
#  script.json says cell 0x7457BE0 = DebugRenderSetup_TypeInfo (TeleportWorldModel
#  is at +8). Token there = idx 59334, but types[59334] datapoint = 0x5924 (tiny).
#  Tests:
#   a) hexdump types[] head + entry 59334 target
#   b) md name scan: typedef index of DebugRenderSetup / *WorldModel names;
#      name at typedef[22820] (0x5924)
#   c) scan Data sections for expected typeHandles IB+tdOff+td*82 (and *76)
#   d) for each handle hit: is the hit VA present in types[]? at which index?
import struct, time

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
MD   = BASE + r"\rebase\global-metadata.dat"
OUT  = BASE + r"\rebase\_probe_reg3_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"

IB_REG   = 0x186BCCB610          # registration VA from round-12 run 3
TD_OFF   = 0x1667988
TD_SIZE  = 0x2B7288
TD_STRIDE = 82
TYPES_CNT = 118104
TYPES_PTR = 0x186C91F60
CELL_RVA  = 0x7457BE0            # script.json: DebugRenderSetup_TypeInfo

NAMES = {"DebugRenderSetup", "WorldModel", "TeleportWorldModel",
         "EventWorldModel", "VehiclesWorldModel", "SafeZoneWorldModel"}

L = []
def log(s=""):
    print(s)
    L.append(s)

ga = open(GA, "rb").read()
md = open(MD, "rb").read()
pe = struct.unpack_from("<I", ga, 0x3C)[0]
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

DATA_CHARS = (0x40000040, 0xC0000040)
data_secs = [s for s in sections if s[5] in DATA_CHARS]

def map_va(va):
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        if vaddr <= addr <= vaddr + vsize:
            return rawptr + (addr - vaddr)
    return 0

def rva_to_file(rva):
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            d = rva - vaddr
            if d < rawsize:
                return rawptr + d
    return None

log("== PE ==")
log("  magic=%04x ImageBase=%012x" % (magic, IB))

stringOffset, stringSize = 0x1149B4, 0x51FD84
def get_str(i):
    if i >= stringSize: return None
    p = stringOffset + i
    e = md.find(b"\x00", p)
    if e < 0 or e - p > 512: return None
    return md[p:e].decode("utf-8", "replace")

# ---------------- b) md name scan ----------------
tdArrayCnt = TD_SIZE // TD_STRIDE
name2td = {}
log("")
log("== md typedef name scan (%d entries, stride %d) ==" % (tdArrayCnt, TD_STRIDE))
for i in range(tdArrayCnt):
    o = TD_OFF + i*TD_STRIDE
    ni, nsi = struct.unpack_from("<II", md, o)
    if ni < stringSize:
        nm = get_str(ni)
        if nm in NAMES:
            ns = get_str(nsi) if nsi < stringSize else None
            name2td[nm] = i
            log("  td[%d] name=%s ns=%s" % (i, nm, ns))
# what is at typedef 0x5924 = 22820 ?
for probe_td in (0x5924,):
    o = TD_OFF + probe_td*TD_STRIDE
    ni, nsi = struct.unpack_from("<II", md, o)
    log("  td[%d] (0x%x) name=%s ns=%s" % (probe_td, probe_td, get_str(ni), get_str(nsi) if nsi < stringSize else None))
    # also stride 76 interpretation
    o2 = TD_OFF + probe_td*76
    ni2, nsi2 = struct.unpack_from("<II", md, o2)
    log("  td76[%d] name=%s ns=%s" % (probe_td, get_str(ni2), get_str(nsi2) if nsi2 < stringSize else None))

# ---------------- a) types[] head + entry 59334 ----------------
typesFoff = map_va(TYPES_PTR)
log("")
log("== types[] @ va=%012x foff=%08x ==" % (TYPES_PTR, typesFoff))
head = struct.unpack_from("<16Q", ga, typesFoff)
log("  first 16 ptrs: %s" % " ".join("%011x" % p for p in head))
IDX = 59334
p59334 = struct.unpack_from("<Q", ga, typesFoff + IDX*8)[0]
log("  typePtrs[%d] = %012x -> foff %08x" % (IDX, p59334, map_va(p59334)))
o = map_va(p59334)
if o:
    raw = ga[o:o+32]
    log("  32 bytes @entry: %s" % " ".join("%02x" % b for b in raw))
    dp, bits = struct.unpack_from("<QI", ga, o)
    log("  as <QI: datapoint=%012x bits=%08x tenum=%02x" % (dp, bits, (bits >> 16) & 0xFF))

# ---------------- c) scan for expected typeHandles ----------------
log("")
log("== scan Data sections for expected Il2CppType handles ==")
handle_tds = {}
for nm in ("DebugRenderSetup", "WorldModel", "TeleportWorldModel",
           "EventWorldModel", "VehiclesWorldModel", "SafeZoneWorldModel"):
    if nm in name2td:
        td = name2td[nm]
        for stride in (82, 76):
            h = IB + TD_OFF + td*stride
            handle_tds[(nm, stride)] = (td, h)

typePtrSet = {}
for i in range(TYPES_CNT):
    p = struct.unpack_from("<Q", ga, typesFoff + i*8)[0]
    typePtrSet.setdefault(p, i)

for (nm, stride), (td, h) in sorted(handle_tds.items()):
    pat = struct.pack("<Q", h)
    log("")
    log("  %s td=%d stride=%d handle=%012x" % (nm, td, stride, h))
    found = 0
    for sname, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        buf = ga[rawptr:rawptr+rawsize]
        pos = buf.find(pat)
        while pos >= 0:
            found += 1
            va = pos - rawptr + vaddr + IB
            nxt = ga[rawptr+pos+8:rawptr+pos+16]
            bits = struct.unpack_from("<I", nxt, 0)[0] if len(nxt) >= 4 else 0
            attrs = struct.unpack_from("<I", nxt, 4)[0] if len(nxt) >= 8 else 0
            tenum = (bits >> 16) & 0xFF
            idx_in_types = typePtrSet.get(va, -1)
            log("    hit %-8s va=%012x rva=%08x bits=%08x attrs=%08x tenum=%02x inTypes[%d]=%d" %
                (sname, va, va - IB, bits, attrs, tenum, idx_in_types >= 0, idx_in_types))
            pos = buf.find(pat, pos+8)
    if not found:
        log("    (no hits in Data sections)")

# ---------------- token re-check at cell ----------------
log("")
log("== token at cell rva %08x ==" % CELL_RVA)
co = rva_to_file(CELL_RVA)
tok = struct.unpack_from("<Q", ga, co)[0]
usage = (tok & 0xE0000000) >> 29
idxv = (tok & 0x1FFFFFFE) >> 1
log("  token=%016x usage=%d idx=%d" % (tok, usage, idxv))
# neighbor +8 (TeleportWorldModel per script.json)
tok2 = struct.unpack_from("<Q", ga, co+8)[0]
u2 = (tok2 & 0xE0000000) >> 29
i2 = (tok2 & 0x1FFFFFFE) >> 1
log("  +8: token=%016x usage=%d idx=%d" % (tok2, u2, i2))

log("")
with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")
with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 12d probe3 - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("Resolver debug: types[] head/entry hexdump, md name scan (DebugRenderSetup,\n"
            "WorldModels, td[0x5924]), Data-section scan for expected typeHandles,\n"
            "handle-hit VA -> types[] index lookup.\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)