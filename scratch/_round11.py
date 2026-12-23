# Round 11 — FASE 3 deep pass:
#  A) mystery lea targets + 0x3C7B930 window/armor_static simulation
#  B) full ISD-cell site census with .pdata function boundaries
#  C) MOVE_CLASS_REF: 27 sites, function contexts, armor body verification
#  D) WorldModel hunt: global-metadata.dat typeDefinitions parse + token scan
import re, os, struct, hashlib, time, bisect
from collections import defaultdict

ROOT   = r"C:\Users\norum\Desktop\Rob run"
REBASE = os.path.join(ROOT, "rebase")
GA     = os.path.join(REBASE, "GameAssembly.dll")
SJ     = os.path.join(REBASE, "script.json")
MD     = os.path.join(REBASE, "global-metadata.dat")
ARMH   = os.path.join(ROOT, "src", "client", "rr_armor_native.h")
OUT    = os.path.join(REBASE, "_round11_out.txt")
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
P("[round11] start %s" % time.strftime("%Y-%m-%d %H:%M:%S"))

# ---- PE ------------------------------------------------------------------
data = open(GA, "rb").read()
e_lfanew = struct.unpack_from("<I", data, 0x3C)[0]
nsec  = struct.unpack_from("<H", data, e_lfanew+6)[0]
szopt = struct.unpack_from("<H", data, e_lfanew+20)[0]
secoff = e_lfanew + 24 + szopt
sections = []
for i in range(nsec):
    o = secoff + 40*i
    name = data[o:o+8].rstrip(b"\x00").decode("latin1")
    vs, va, rs, pr = struct.unpack_from("<IIII", data, o+8)
    sections.append((name, va, vs, pr, rs))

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

# ---- .pdata function table ------------------------------------------------
pdata = [s for s in sections if s[0] == ".pdata"][0]
_, pva, pvs, ppr, prs = pdata
pent = pvs // 12
begins = [0]*pent
ends = [0]*pent
for i in range(pent):
    b, e, u = struct.unpack_from("<III", data, ppr + 12*i)
    begins[i] = b
    ends[i] = e
# assumes sorted by begin (PE convention); verify cheaply
sorted_ok = all(begins[i] <= begins[i+1] for i in range(0, pent, 997))

def func_of(rva):
    i = bisect.bisect_right(begins, rva) - 1
    if i >= 0 and begins[i] <= rva < ends[i]:
        return (begins[i], ends[i])
    return None

P("PE: %d sections, .pdata entries=%d sorted~%s" % (len(sections), pent, sorted_ok))

# ---- addr2name (ScriptMetadata) -------------------------------------------
addr_re = re.compile(r'"Address":\s*(\d+)')
name_re = re.compile(r'"Name":\s*"((?:[^"\\]|\\.)*)"')
addr2name = {}
pending = None
in_block = False
with open(SJ, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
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
P("ScriptMetadata entries=%s" % format(len(addr2name), ","))

CELLS = {
    0x74A22E8: "UseEntityCommandDescription",
    0x7456240: "InventorySlot",
    0x74B8118: "GameModels",
    0x7458440: "BattleCameraModel",
    0x74DAAE8: "WorldEntitiesModel",
    0x745BBF0: "BattleCharacterModel",
    0x74BD9B8: "ReplicationUtil",
    0x74DD6D8: "MoveItemAction",
    0x7456698: "InventorySlotDescription",
}

# ---- masked site scan (armor_static form) ---------------------------------
def masked_sites_in(off, size):
    """Yield (rva, b2, target_rva) for 48 8B/8D [rip+disp] in data[off:off+size]."""
    res = []
    for i in range(size - 7):
        j = off + i
        if data[j] == 0x48 and data[j+1] in (0x8B, 0x8D) and (data[j+2] & 0xC7) == 5:
            disp = struct.unpack_from("<i", data, j+3)[0]
            r = off2rva(j)
            if r is not None:
                res.append((r, data[j+2], r + 7 + disp))
    return res

# ---- A) mystery targets + 0x3C7B930 ---------------------------------------
P("")
P("== A) 0x3C7B930 window + mystery lea targets ==")
for rva in (0x7432168, 0x7432458, 0x74325D0):
    P("  cell 0x%-9X name=%r" % (rva, addr2name.get(rva)))
f = func_of(0x3C7B930)
P("  func_of(0x3C7B930) = %s" % ("0x%X-0x%X (begin=%s)" % (f[0], f[1], f[0] == 0x3C7B930) if f else "None"))
o = rva2off(0x3C7B930)
P("  first 32 bytes: %s" % data[o:o+32].hex(" "))
P("  armor_static simulation (160B from 0x3C7B930):")
first = None
for r, b2, tgt in masked_sites_in(o, 160):
    nm = CELLS.get(tgt) or addr2name.get(tgt) or ""
    mark = ""
    if first is None and nm == "InventorySlotDescription":
        first = (r, tgt)
        mark = "  <== FIRST ISD HIT (armor_static returns here)"
    P("    site 0x%-9X b2=0x%02X tgt=0x%-9X %s%s" % (r, b2, tgt, nm, mark))

# ---- B) full ISD site census ------------------------------------------------
P("")
P("== B) all sites targeting ISD cell 0x7456698 ==")
isd_sites = []
for b2 in (0x05, 0x0D):
    pat = bytes([0x48, 0x8B if b2 == 0x05 else 0x8B, b2])  # 48 8B xx only
    pat = bytes([0x48, 0x8B, b2])
    j = data.find(pat)
    while j != -1:
        r = off2rva(j)
        if r is not None:
            disp = struct.unpack_from("<i", data, j+3)[0]
            if r + 7 + disp == 0x7456698:
                isd_sites.append((r, b2))
        j = data.find(pat, j+1)
# also lea forms 48 8D 05/0D
for b2 in (0x05, 0x0D):
    pat = bytes([0x48, 0x8D, b2])
    j = data.find(pat)
    while j != -1:
        r = off2rva(j)
        if r is not None:
            disp = struct.unpack_from("<i", data, j+3)[0]
            if r + 7 + disp == 0x7456698:
                isd_sites.append((r, b2 | 0x80))  # mark lea with high bit
        j = data.find(pat, j+1)
isd_sites.sort()
byfunc = defaultdict(list)
for r, b2 in isd_sites:
    fr = func_of(r)
    key = fr if fr else (r & ~0xF, r & ~0xF)
    byfunc[key].append((r, b2))
P("  total sites=%d across %d functions" % (len(isd_sites), len(byfunc)))
for (fb, fe), lst in sorted(byfunc.items()):
    in160 = any(fb <= r < fb + 160 for r, _ in lst)
    P("  func 0x%-9X-0x%-9X sites=%d%s" % (fb, fe, len(lst),
        "  <== ISD load within first 160B" if in160 else ""))
    for r, b2 in lst[:6]:
        P("      site 0x%-9X %s" % (r, "lea" if b2 & 0x80 else "mov") + (" b2=0x%02X" % (b2 & 0x7F)))

# ---- C) MOVE_CLASS_REF sites + contexts -------------------------------------
P("")
P("== C) MOVE_CLASS_REF cell 0x74DD6D8 sites ==")
MIA = 0x74DD6D8
mia_sites = []
for b2 in (0x05, 0x0D):
    pat = bytes([0x48, 0x8B, b2])
    j = data.find(pat)
    while j != -1:
        r = off2rva(j)
        if r is not None:
            disp = struct.unpack_from("<i", data, j+3)[0]
            if r + 7 + disp == MIA:
                mia_sites.append((r, b2))
        j = data.find(pat, j+1)
mia_sites.sort()
P("  sites=%d (0D=%d 05=%d)" % (len(mia_sites),
    sum(1 for _, b in mia_sites if b == 0x0D), sum(1 for _, b in mia_sites if b == 0x05)))
OLD_MOVE = 0xA3094E
for r, b2 in mia_sites:
    fr = func_of(r)
    ctx = []
    if fr:
        fo = rva2off(fr[0])
        fsz = min(fr[1] - fr[0], 8192)
        for sr, sb2, tgt in masked_sites_in(fo, fsz):
            nm = CELLS.get(tgt)
            if nm and tgt != MIA:
                ctx.append("%s@0x%X" % (nm, sr))
    P("  site 0x%-9X b2=0x%02X func=%s dist_old=%+d ctx=%s" % (
        r, b2,
        ("0x%X-0x%X" % fr) if fr else "?",
        r - OLD_MOVE,
        ",".join(ctx[:6]) if ctx else "-"))

P("")
P("-- armor body verification (rr_armor_native.h, old build 26866884) --")
armh = open(ARMH, "r", encoding="utf-8", errors="replace").read()
for nm_, rva in (("rr_armor_check_body", 0xA31B70), ("rr_armor_box_body", 0x6DD3C0), ("rr_armor_set_body", 0x7EC730)):
    m = re.search(nm_ + r"\[\]\s*=\s*\{(.*?)\}", armh, re.S)
    if not m:
        P("  %s: NOT PARSED" % nm_)
        continue
    body = bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", m.group(1)))
    o = rva2off(rva)
    cur = data[o:o+len(body)]
    diff = next((i for i in range(min(len(body), len(cur))) if body[i] != cur[i]), None)
    P("  %-22s rva=0x%-8X len=%d  %s%s" % (nm_, rva, len(body),
        "MATCH" if diff is None else "diff@%d (0x%02X vs 0x%02X)" % (diff, body[diff], cur[diff]),
        "  head=%s" % cur[:12].hex(" ")))

# ---- D) WorldModel hunt ------------------------------------------------------
P("")
P("== D) WorldModel hunt via global-metadata.dat ==")
md = open(MD, "rb").read()
u32 = lambda i: struct.unpack_from("<I", md, 4*i)[0]
P("  magic=0x%08X version=%d filesize=%d" % (u32(0), struct.unpack_from("<i", md, 4)[0], len(md)))
# triples: index of first u32 of each section (after sanity+version)
TRIPLE = {  # name -> u32 index of offset field
    "strings": 8, "methods": 17, "fields": 35, "typeDefinitions": 59,
    "events": 11, "properties": 14,
}
for nm_, idx in TRIPLE.items():
    P("  %-16s off=0x%-8X size=0x%-8X count=%d" % (nm_, u32(idx), u32(idx+1), u32(idx+2)))

S_OFF, S_SIZE, S_CNT = u32(8), u32(9), u32(10)
TD_OFF, TD_SIZE, TD_CNT = u32(59), u32(60), u32(61)
stride = TD_SIZE // TD_CNT
P("  typeDefinitions stride=%d (size=%d count=%d)" % (stride, TD_SIZE, TD_CNT))

def sget(i):
    if i >= S_CNT:
        return None
    e = struct.unpack_from("<I", md, S_OFF + 4*i)[0]
    for base in (S_OFF, 0):
        o = base + e
        if 0 <= o < len(md):
            z = md.find(b"\x00", o)
            if z != -1 and z - o < 200:
                s = md[o:z]
                if s and all(32 <= c < 127 for c in s):
                    return s.decode("ascii")
    return None

P("  strings probe rel/abs: %r %r %r" % (sget(0), sget(1), sget(2)))

def td_name(i):
    return sget(struct.unpack_from("<I", md, TD_OFF + i*stride)[0])

# verify idx space with known cells
P("  idx-space verification (cell token idx -> typedef name):")
VERIFY = [(0xC984, "BattleCharacterModel"), (0x10945, "InventorySlot"),
          (0x15494, "UseEntityCommandDescription"), (0xF5BE, "GameModels"),
          (0xC92D, "BattleCameraModel"), (0x15BBC, "WorldEntitiesModel"),
          (0x13687, "ReplicationUtil"), (0x11B91, "MoveItemAction")]
for idx, expect in VERIFY:
    got = td_name(idx)
    P("    idx 0x%-6X expect=%-28s got=%r %s" % (idx, expect, got, "OK" if got == expect else "!!"))
isd_tok = struct.unpack_from("<I", data, rva2off(0x7456698))[0]
isd_idx = (isd_tok & 0x1FFFFFFE) >> 1
P("    ISD cell tok=0x%08X idx=0x%-6X name=%r" % (isd_tok, isd_idx, td_name(isd_idx)))

# find WorldModel typedefs
P("  typedefs named WorldModel (any namespace):")
wm = []
for i in range(TD_CNT):
    if td_name(i) == "WorldModel":
        ns = sget(struct.unpack_from("<I", md, TD_OFF + i*stride + 4)[0])
        wm.append((i, ns))
        P("    idx 0x%-6X (%d) ns=%r" % (i, i, ns))
if not wm:
    P("    (none — listing names containing 'WorldModel')")
    seen = set()
    for i in range(TD_CNT):
        n = td_name(i)
        if n and "WorldModel" in n and n not in seen:
            seen.add(n)
            if len(seen) <= 20:
                P("      0x%-6X %s" % (i, n))

# token scan for WorldModel (+ control: known tokens)
def scan_token(tok, label):
    pat = struct.pack("<I", tok)
    hits = []
    for name, va, vs, pr, rs in sections:
        if name in (".pdata", ".reloc", ".tls", ".fptable"):
            continue
        j = data.find(pat, pr, pr + rs)
        while j != -1:
            hits.append((off2rva(j), name))
            j = data.find(pat, j + 1, pr + rs)
    P("  token 0x%08X %-28s hits: %s" % (tok, label,
        ", ".join("0x%X(%s)" % (r, s) for r, s in hits[:8]) or "NONE"))

P("")
P("-- token scans --")
for idx, ns in wm[:6]:
    scan_token((1 << 29) | (idx << 1) | 1, "WorldModel idx=0x%X ns=%s" % (idx, ns))
for addr, nm_ in CELLS.items():
    t = struct.unpack_from("<I", data, rva2off(addr))[0]
    scan_token(t, nm_ + " (control)")

# ---- done --------------------------------------------------------------------
P("")
ga_sha = sha256(GA)
P("final GameAssembly SHA-256: %s (%s)" % (ga_sha, "OK" if ga_sha == GA_SHA_EXPECT else "MISMATCH"))
P("[round11] done in %s" % (time.strftime("%H:%M:%S", time.gmtime(time.time()-t0))))

with open(OUT, "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines) + "\n")
with open(LOG, "a", encoding="utf-8") as f:
    f.write("[round11-explore] 0x3C7B930 window/armor_static sim + ISD site census + MIA 27-site contexts "
            "+ armor body verify + metadata typeDefinitions WorldModel hunt -> _round11_out.txt\n")
print("wrote", OUT)