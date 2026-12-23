# -*- coding: ascii -*-
# Probe 2: true Il2CppMetadataRegistration base.
#  match rva=0xE82860 (count,count,ptr) -> dumper reg = match-80 = 0xE82810,
#  but fields there are garbage. The ptr array (0x7385DE0, 34724 data VAs)
#  looks like types[]. Find the true reg by locating (typesCount, typesPtr)
#  pair and by hexdumping the match region.
import struct, time

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
MD   = BASE + r"\rebase\global-metadata.dat"
OUT  = BASE + r"\rebase\_probe_reg2_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"

IB = 0x180000000
TD_OFF = 0x1667988
TD_STRIDE = 82
TDCNT = 34724
ARRAY_FOFF = 0x7385DE0        # from probe 1: map(0x187381DE0)
MATCH_RVA = 0xE82860
DUMPER_REG_RVA = 0xE82810

RDATA_VA, RDATA_PRAW, RDATA_RSZ = 0x5D4A000, 0x5D48E00, 0x152E200
DATA_VA, DATA_PRAW, DATA_RSZ = 0x7279000, 0x7277000, 0x658000
PDATA_VA, PDATA_PRAW, PDATA_RSZ = 0x7BA4000, 0x78CF000, 0x41B000

ga = open(GA, "rb").read()
md = open(MD, "rb").read()
stringOffset, stringSize = 0x1149B4, 0x51FD84

L = []
def log(s=""):
    print(s)
    L.append(s)

def rva_to_foff(rva):
    for va, praw, rsz in ((RDATA_VA, RDATA_PRAW, RDATA_RSZ),
                          (DATA_VA, DATA_PRAW, DATA_RSZ),
                          (PDATA_VA, PDATA_PRAW, PDATA_RSZ)):
        if va <= rva < va + rsz:
            return praw + (rva - va)
    return None

def map_va(va):
    return va and rva_to_foff(va - IB) or 0

def get_str(i):
    if i >= stringSize: return "<oob>"
    p = stringOffset + i
    e = md.find(b"\x00", p)
    if e < 0 or e - p > 200: return "<bad>"
    return md[p:e].decode("utf-8", "replace")

# ---------------- 1) hexdump match region ----------------
log("== hexdump rva 0xE827C0..0xE828D0 (foff base %08x) ==" % (rva_to_foff(0xE827C0)))
base_rva = 0xE827C0
foff0 = rva_to_foff(base_rva)
for k in range(0, 0x110, 8):
    rva = base_rva + k
    q = struct.unpack_from("<Q", ga, foff0 + k)[0]
    lo, hi = q & 0xFFFFFFFF, q >> 32
    mark = ""
    if rva == MATCH_RVA: mark = "  <== MATCH (count)"
    if rva == DUMPER_REG_RVA: mark = "  <== dumper reg-80"
    log("  rva=%08x  q=%016x  lo=%08x hi=%08x%s" % (rva, q, lo, hi, mark))

# ---------------- 2) array entries as Il2CppType ----------------
log("")
log("== first 12 entries of array @foff %08x as Il2CppType* ==" % ARRAY_FOFF)
ptrs = struct.unpack_from("<12Q", ga, ARRAY_FOFF)
for i, p in enumerate(ptrs):
    o = map_va(p)
    if not o:
        log("  [%d] ptr=%012x unmapped" % (i, p)); continue
    dp, bits = struct.unpack_from("<QI", ga, o)
    tenum = (bits >> 16) & 0xFF
    off = dp - IB - TD_OFF
    td = off // TD_STRIDE if off >= 0 else -1
    nm = "<td %d>" % td
    if 0 <= td < 40000:
        ni, nsi = struct.unpack_from("<II", md, TD_OFF + td*TD_STRIDE)
        nm = "%s ns=%s" % (get_str(ni), get_str(nsi))
    log("  [%d] ptr=%012x dp=%012x bits=%08x tenum=%02x td=%d %s" %
        (i, p, dp, bits, tenum, td, nm))

# ---------------- 3) scan for (34724, arrayPtr) pair = true reg typesCount/types ----------------
ARR_PTR = 0x187381DE0
log("")
log("== scan Data sections for qword==%012x (types array VA) ==" % ARR_PTR)
pat = struct.pack("<Q", ARR_PTR)
cnt64 = struct.pack("<q", TDCNT)
for sec, va, praw, rsz in ((".rdata", RDATA_VA, RDATA_PRAW, RDATA_RSZ),
                           (".data", DATA_VA, DATA_PRAW, DATA_RSZ),
                           (".pdata", PDATA_VA, PDATA_PRAW, PDATA_RSZ)):
    buf = ga[praw:praw+rsz]
    pos = buf.find(pat)
    while pos >= 0:
        rva = pos - praw + va
        prev = struct.unpack_from("<Q", ga, praw+pos-8)[0] if pos >= 8 else None
        nxt = struct.unpack_from("<Q", ga, praw+pos+8)[0] if pos+16 <= len(buf) else None
        log("  %-8s rva=%08x  prev=%s  next=%s  %s" %
            (sec, rva,
             ("%d" % prev) if prev is not None else "?",
             ("%012x" % nxt) if nxt is not None else "?",
             "<== typesCount/types pair! reg=%08x" % (rva-48) if prev == TDCNT else ""))
        pos = buf.find(pat, pos+8)

# ---------------- 4) also: qword==34724 followed by any ptr -> list contexts ----------------
log("")
log("== all qword==34724 in .rdata/.data with next qword ==")
for sec, va, praw, rsz in ((".rdata", RDATA_VA, RDATA_PRAW, RDATA_RSZ),
                           (".data", DATA_VA, DATA_PRAW, DATA_RSZ)):
    buf = ga[praw:praw+rsz]
    pos = buf.find(cnt64)
    while pos >= 0:
        rva = pos - praw + va
        nxt = struct.unpack_from("<Q", ga, praw+pos+8)[0] if pos+16 <= len(buf) else None
        log("  %-8s rva=%08x  next=%012x" % (sec, rva, nxt if nxt is not None else 0))
        pos = buf.find(cnt64, pos+8)

log("")
with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")
with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 12c probe2 - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("True registration base hunt: match-region hexdump, array entry\n"
            "resolution, (typesCount,typesPtr) pair scan.\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)