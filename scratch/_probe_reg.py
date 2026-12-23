# -*- coding: ascii -*-
# Probe: why did the V21 registration scan find nothing?
#  1) parse PE ImageBase; MapVATR = VA -> rva -> file offset (dumper semantics)
#  2) scan Data sections for qword == N (N=34724 tdCnt@82, N=37465 tdSize//76)
#     with dumper context: count@pos, count@pos+16, ptr@pos+24 -> array check
#  3) locate Il2CppType datapoint encoding for TeleportWorldModel (typedef 3351)
#     under stride-82 / stride-76 / low32 hypotheses
import struct, time

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
MD   = BASE + r"\rebase\global-metadata.dat"
OUT  = BASE + r"\rebase\_probe_reg_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"

TD_STRIDE82 = 82
TD_OFF = 0x1667988
TD_SIZE = 0x2B7288
TDCNT82 = TD_SIZE // TD_STRIDE82        # 34724
TDCNT76 = TD_SIZE // 76                 # 37465
TD_TELEPORT = 3351                      # TeleportWorldModel @ stride 82

L = []
def log(s=""):
    print(s)
    L.append(s)

ga = open(GA, "rb").read()
pe = struct.unpack_from("<I", ga, 0x3C)[0]
nsec = struct.unpack_from("<H", ga, pe+6)[0]
optsz = struct.unpack_from("<H", ga, pe+20)[0]
magic = struct.unpack_from("<H", ga, pe+24)[0]
IB = struct.unpack_from("<Q", ga, pe+24+32)[0] if magic == 0x20b else struct.unpack_from("<I", ga, pe+24+28)[0]
sections = []
for i in range(nsec):
    o = pe + 24 + optsz + 40*i
    name = ga[o:o+8].rstrip(b"\x00").decode("ascii", "replace")
    vsize, vaddr, rawsize, rawptr = struct.unpack_from("<IIII", ga, o+8)
    chars = struct.unpack_from("<I", ga, o+36)[0]
    sections.append([name, vaddr, vsize, rawptr, rawsize, chars])

log("== PE ==")
log("  magic=%04x ImageBase=%016x nsec=%d" % (magic, IB, nsec))

DATA_CHARS = (0x40000040, 0xC0000040)
data_secs = [s for s in sections if s[5] in DATA_CHARS]

def map_va(va):
    """dumper PE.MapVATR: full VA -> file offset (0 if unmapped)"""
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize, chars in sections:
        if vaddr <= addr <= vaddr + vsize:
            return rawptr + (addr - vaddr)
    return 0

def in_data_va(va):
    addr = va - IB
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        if vaddr <= addr <= vaddr + vsize:
            return True
    return False

def in_data_ra(foff):
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        if rawptr <= foff <= rawptr + rawsize:
            return True
    return False

# ---------------- 2) count-qword occurrence scan ----------------
for N in (TDCNT82, TDCNT76):
    pat = struct.pack("<q", N)
    log("")
    log("== qword == %d (%04x) occurrences in Data sections ==" % (N, N))
    total = 0
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        buf = ga[rawptr:rawptr+rawsize]
        pos = buf.find(pat)
        while pos >= 0:
            total += 1
            va = pos - rawptr + vaddr + IB
            q16 = struct.unpack_from("<q", buf, pos+16)[0] if pos+24 <= len(buf) else None
            line = "  %-8s va=%012x  +16=%s" % (name, va, q16)
            if q16 == N:
                ptr = struct.unpack_from("<Q", buf, pos+24)[0]
                foff = map_va(ptr)
                line += "  ptr=%012x -> foff=%08x datRa=%s" % (ptr, foff, in_data_ra(foff))
                if foff and foff + 8*N <= len(ga):
                    ptrs = struct.unpack_from("<%dq" % N, ga, foff)
                    n_in = sum(1 for p in ptrs if in_data_va(p))
                    line += "  arr[%d]: inDataVa=%d/%d" % (N, n_in, N)
            log(line)
            pos = buf.find(pat, pos+8)
    log("  total occurrences: %d" % total)

# ---------------- 3) TeleportWorldModel Il2CppType datapoint encoding ----------------
md = open(MD, "rb").read()   # only for string sanity check
cands = {
    "h82 = IB+tdOff+3351*82":  IB + TD_OFF + TD_TELEPORT*TD_STRIDE82,
    "h76 = IB+tdOff+3351*76":  IB + TD_OFF + TD_TELEPORT*76,
    "r82 = tdOff+3351*82":     TD_OFF + TD_TELEPORT*TD_STRIDE82,
    "r76 = tdOff+3351*76":     TD_OFF + TD_TELEPORT*76,
}
log("")
log("== Il2CppType datapoint candidates for TeleportWorldModel (td 3351) ==")
for label, val in cands.items():
    pat = struct.pack("<Q", val)
    log("  %s = %012x" % (label, val))
    found = 0
    for name, vaddr, vsize, rawptr, rawsize, chars in data_secs:
        buf = ga[rawptr:rawptr+rawsize]
        pos = buf.find(pat)
        while pos >= 0:
            va = pos - rawptr + vaddr + IB
            nxt = struct.unpack_from("<I", ga, rawptr+pos+8)[0] if pos+12 <= len(buf) else 0
            tenum = (nxt >> 16) & 0xFF
            log("    hit %-8s va=%012x  next_u32=%08x tenum=%02x%s" %
                (name, va, nxt, tenum, "  [CLASS]" if tenum == 0x12 else ""))
            found += 1
            pos = buf.find(pat, pos+8)
    if not found:
        log("    (no hits)")

log("")
with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")
with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 12b probe - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("Registration-scan debug: ImageBase/MapVATR semantics, count-qword\n"
            "occurrences (34724 vs 37465), TeleportWorldModel datapoint encoding.\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)