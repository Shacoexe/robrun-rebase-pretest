# -*- coding: ascii -*-
# Probe 4: airtight WorldModel absence/presence proof.
#  Forward scan (round12) found 0 WorldModel token cells but 13244/31077
#  usage=1 tokens were unnamed. This probe inverts the lookup:
#   1) linear-scan types[] for slots whose Il2CppType datapoint == td
#      (3349 WorldModel; 3350/3351/3353/3357 nested controls)
#   2) for every such slot idx, encode token ((1<<29)|(idx<<1))+1 and
#      search ALL sections' raw bytes for it.
#  Any hit = a usage=1 TypeInfo cell for that type, resolver-independent.
import struct, time

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
OUT  = BASE + r"\rebase\_probe_reg4_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"

TYPES_CNT  = 118104
TYPES_PTR  = 0x186C91F60
IB         = 0x180000000
TDS = {3349: "WorldModel", 3350: "VehiclesWorldModel",
       3351: "TeleportWorldModel", 3353: "SafeZoneWorldModel",
       3357: "EventWorldModel"}

L = []
def log(s=""):
    print(s)
    L.append(s)

ga = open(GA, "rb").read()
pe = struct.unpack_from("<I", ga, 0x3C)[0]
nsec = struct.unpack_from("<H", ga, pe+6)[0]
optsz = struct.unpack_from("<H", ga, pe+20)[0]
sections = []
for i in range(nsec):
    o = pe + 24 + optsz + 40*i
    name = ga[o:o+8].rstrip(b"\x00").decode("ascii", "replace")
    vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", ga, o+8)
    sections.append((name, vaddr, vsize, rawptr, rawsize))

def map_va(va):
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize in sections:
        if vaddr <= addr <= vaddr + vsize:
            return rawptr + (addr - vaddr)
    return 0

typesFoff = map_va(TYPES_PTR)
log("== types[] reverse scan (%d entries) ==" % TYPES_CNT)
slots = {td: [] for td in TDS}
for i in range(TYPES_CNT):
    p = struct.unpack_from("<Q", ga, typesFoff + i*8)[0]
    o = map_va(p)
    if not o:
        continue
    dp = struct.unpack_from("<Q", ga, o)[0]
    if dp in slots:
        slots[dp].append(i)
for td in sorted(TDS):
    log("  td %d (%s): %d slot(s) %s" % (td, TDS[td], len(slots[td]),
        ["%d" % i for i in slots[td][:12]]))

# token search across all sections
log("")
log("== token search (all sections) for usage=1 cells per slot ==")
for td in sorted(TDS):
    log("")
    log("-- td %d (%s)" % (td, TDS[td]))
    total = 0
    for i in slots[td]:
        tok = ((1 << 29) | (i << 1)) + 1
        pat = struct.pack("<Q", tok)
        found = []
        for name, vaddr, vsize, rawptr, rawsize in sections:
            buf = ga[rawptr:rawptr+rawsize]
            pos = buf.find(pat)
            while pos >= 0:
                found.append((name, pos - rawptr + vaddr))
                pos = buf.find(pat, pos+8)
        if found:
            total += 1
            log("   idx=%d tok=%016x -> %s" % (i, tok,
                ", ".join("%s@%08x" % (s, r) for s, r in found)))
    log("   slots with cells: %d/%d" % (total, len(slots[td])))

log("")
with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")
with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 12e probe4 - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("Airtight WorldModel cell proof: reverse types[] scan for datapoint==td\n"
            "(3349 + 4 nested controls), then whole-binary token search per slot.\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)