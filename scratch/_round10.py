# Round 10 — FASE 3 authoritative recovery via script.json ScriptMetadata.
# The Kyouzo dumper scans .data for encoded metadata-usage tokens and emits
# {Address: RVA-of-cell, Name: "<Qualified.Type>_TypeInfo"} for every cell.
# That is exactly the cell->class map the RR_SF_* / RR_NATIVE_* defines need.
import re, os, struct, hashlib, time
from collections import defaultdict

ROOT   = r"C:\Users\norum\Desktop\Rob run"
REBASE = os.path.join(ROOT, "rebase")
GA     = os.path.join(REBASE, "GameAssembly.dll")
SJ     = os.path.join(REBASE, "script.json")
OUT    = os.path.join(REBASE, "_round10_out.txt")
LOG    = os.path.join(REBASE, "agent_log.txt")
GA_SHA_EXPECT = "ba1f6c3e1ce673a6339699d5db6721707b1417937dc07992e5f889a75f784e22"

out_lines = []
def P(s=""):
    print(s)
    out_lines.append(s)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()

t0 = time.time()
P("[round10] start %s" % time.strftime("%Y-%m-%d %H:%M:%S"))
ga_sha = sha256(GA)
P("GameAssembly SHA-256: %s  (%s)" % (ga_sha, "OK" if ga_sha == GA_SHA_EXPECT else "MISMATCH"))

# ---- PE sections --------------------------------------------------------
data = open(GA, "rb").read()
P("GA size %s" % format(len(data), ","))
e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
assert data[e_lfanew:e_lfanew+4] == b"PE\x00\x00", "PE sig"
nsec  = struct.unpack_from("<H", data, e_lfanew+6)[0]
szopt = struct.unpack_from("<H", data, e_lfanew+20)[0]
secoff = e_lfanew + 24 + szopt
sections = []
for i in range(nsec):
    o = secoff + 40*i
    name = data[o:o+8].rstrip(b"\x00").decode("latin1")
    vs, va, rs, pr = struct.unpack_from("<IIII", data, o+8)
    sections.append((name, va, vs, pr, rs))
    P("  sec %-8s va=0x%-8X vsize=0x%-8X praw=0x%-8X rawsize=0x%X" % (name, va, vs, pr, rs))

def off2rva(off):
    for name, va, vs, pr, rs in sections:
        if pr <= off < pr + rs:
            return va + (off - pr)
    return None

def rva2off(rva):
    for name, va, vs, pr, rs in sections:
        if va <= rva < va + max(vs, rs):
            return pr + (rva - va)
    return None

# ---- stream ScriptMetadata out of script.json ---------------------------
addr_re = re.compile(r'"Address":\s*(\d+)')
name_re = re.compile(r'"Name":\s*"((?:[^"\\]|\\.)*)"')
addr2name = {}
pending = None
in_block = False
n_lines = 0
with open(SJ, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        n_lines += 1
        if not in_block:
            if line.startswith('  "ScriptMetadata": ['):
                in_block = True
            continue
        if line.startswith('  "ScriptMetadataMethod"'):
            break
        m = addr_re.search(line)
        if m:
            pending = int(m.group(1))
            continue
        m = name_re.search(line)
        if m and pending is not None:
            addr2name[pending] = m.group(1)
            pending = None
P("script.json lines=%s  ScriptMetadata entries=%s" % (format(n_lines, ","), format(len(addr2name), ",")))

by_name = defaultdict(list)          # qualified TypeInfo name -> [cell RVA]
for a, n in addr2name.items():
    if n.endswith("_TypeInfo"):
        by_name[n].append(a)
P("distinct *_TypeInfo names: %s" % format(len(by_name), ","))

def qsimple(qname):
    q = qname[:-len("_TypeInfo")]
    return q.rsplit(".", 1)[-1]

TARGETS = [
    ("RR_SF_USEENTITYCOMMANDDESCRIPTION",  "UseEntityCommandDescription"),
    ("RR_SF_INVENTORYSLOT",                "InventorySlot"),
    ("RR_SF_GAMEMODELS",                   "GameModels"),
    ("RR_SF_WORLDMODEL",                   "WorldModel"),
    ("RR_SF_BATTLECAMERAMODEL",            "BattleCameraModel"),
    ("RR_SF_WORLDENTITIESMODEL",           "WorldEntitiesModel"),
    ("RR_SF_BATTLECHARACTERMODEL",         "BattleCharacterModel"),
    ("RR_NATIVE_REPLICATION_CLASS",        "ReplicationUtil"),
    ("RR_NATIVE_MOVE_CLASS_REF",           "MoveItemAction"),
]

P("")
P("== target cells ==")
cands = {}
for label, t in TARGETS:
    hits = []
    for n, lst in by_name.items():
        if qsimple(n) == t:
            for a in lst:
                hits.append((a, n))
    hits.sort()
    cands[label] = hits
    P("-- %s (%s): %d candidate(s)" % (label, t, len(hits)))
    for a, n in hits:
        P("     0x%-9X  %s" % (a, n))

# anchor sanity
anchor_name = addr2name.get(0x7456698)
P("")
P("anchor check: cell 0x7456698 -> %r (expect ...InventorySlotDescription_TypeInfo)" % anchor_name)
ISD_CELL = 0x7456698 if anchor_name and anchor_name.endswith("InventorySlotDescription_TypeInfo") else None
if ISD_CELL is None and anchor_name:
    for n, lst in by_name.items():
        if qsimple(n) == "InventorySlotDescription":
            ISD_CELL = lst[0]
            P("  (using first InventorySlotDescription TypeInfo cell 0x%X)" % ISD_CELL)
P("ISD cell = %s" % ("0x%X" % ISD_CELL if ISD_CELL else "??"))

# ---- cell content verification ------------------------------------------
def decode_cell(rva):
    o = rva2off(rva)
    if o is None:
        return "UNMAPPED"
    v = struct.unpack_from("<Q", data, o)[0]
    tok = v & 0xFFFFFFFF
    usage = (tok & 0xE0000000) >> 29
    idx   = (tok & 0x1FFFFFFE) >> 1
    ok = (tok == ((usage << 29) | (idx << 1)) + 1)
    return "raw=0x%016X tok=0x%08X usage=%d idx=0x%X valid=%s hi32=0x%X" % (v, tok, usage, idx, ok, v >> 32)

P("")
P("== cell content decode (file bytes at cell RVA) ==")
for label, _ in TARGETS:
    for a, n in cands[label]:
        P("  %s 0x%-9X  %s" % (label[:12].ljust(12), a, decode_cell(a)))

# ---- 48 8B 0D / 48 8B 05 site scan --------------------------------------
def scan_sites(target_rva, b2):
    pat = bytes([0x48, 0x8B, b2])
    hits = []
    j = data.find(pat)
    while j != -1:
        r = off2rva(j)
        if r is not None:
            disp = struct.unpack_from("<i", data, j+3)[0]
            if r + 7 + disp == target_rva:
                hits.append((r, disp))
        j = data.find(pat, j+1)
    return hits

P("")
P("== code sites targeting candidate cells ==")
for label in ("RR_NATIVE_MOVE_CLASS_REF", "RR_NATIVE_REPLICATION_CLASS"):
    for a, n in cands[label]:
        h0d = scan_sites(a, 0x0D)
        h05 = scan_sites(a, 0x05)
        P("  %s cell 0x%-9X (%s)" % (label, a, n))
        P("     48 8B 0D sites: %d %s" % (len(h0d), ["0x%X disp=0x%X" % h for h in h0d[:8]]))
        P("     48 8B 05 sites: %d %s" % (len(h05), ["0x%X disp=0x%X" % h for h in h05[:8]]))

# ---- INVENTORY_SLOT_GET window (armor_static contract) ------------------
def scan_window(rva, size):
    o = rva2off(rva)
    code = data[o:o+size]
    res = []
    for i in range(size - 7):
        if code[i] == 0x48 and code[i+1] == 0x8B and (code[i+2] & 0xC7) == 5:
            disp = struct.unpack_from("<i", code, i+3)[0]
            res.append(("mov", rva+i, code[i+2], rva+i+7+disp))
        elif code[i] == 0x48 and code[i+1] == 0x8D and (code[i+2] & 0xC7) == 5:
            disp = struct.unpack_from("<i", code, i+3)[0]
            res.append(("lea", rva+i, code[i+2], rva+i+7+disp))
    return res

P("")
P("== INVENTORY_SLOT_GET window 0x74B7898 (160B, armor_static mask) ==")
for kind, site, b2, tgt in scan_window(0x74B7898, 160):
    mark = "  <== ISD" if ISD_CELL and tgt == ISD_CELL else ""
    P("  %s 0x%-9X b2=0x%02X tgt=0x%-9X%s" % (kind, site, b2, tgt, mark))

# ---- stale-value cross checks --------------------------------------------
P("")
P("== stale cross-checks ==")
for label, rva in (("old RR_NATIVE_REPLICATION_CLASS", 0x78FD370),
                   ("old RR_NATIVE_MOVE_CLASS_REF",    0xA3094E),
                   ("old RR_SF_USEENTITYCOMMANDDESC",  0x81E76E8),
                   ("old RR_SF_INVENTORYSLOT",         0x8277570),
                   ("old RR_SF_GAMEMODELS",            0x81B8870),
                   ("old RR_SF_WORLDMODEL/BATTLECHAR", 0x8206828),
                   ("old RR_SF_BATTLECAMERAMODEL",     0x823C210),
                   ("old RR_SF_WORLDENTITIESMODEL",    0x82486C0)):
    nm = addr2name.get(rva)
    hx = data[rva2off(rva):rva2off(rva)+16].hex(" ") if rva2off(rva) is not None else "?"
    P("  %-34s 0x%-9X name=%r  bytes: %s" % (label, rva, nm, hx))

P("")
P("[round10] done in %s" % (time.strftime("%H:%M:%S", time.gmtime(time.time()-t0))))

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines) + "\n")

with open(LOG, "a", encoding="utf-8") as f:
    f.write("[round10-explore] ScriptMetadata stream-parse: %s entries; anchor 0x7456698=%r; "
            "target cells + site scans + window scan -> _round10_out.txt\n"
            % (format(len(addr2name), ","), anchor_name))
print("wrote", OUT)