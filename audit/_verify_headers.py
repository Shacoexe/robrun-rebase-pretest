# -*- coding: ascii -*-
# Round 13: in-file verification of the FINAL header patch values, before
# writing them into the three headers.
#  1) GameAssembly SHA-256 (expected ba1f6c3e...)
#  2) RR_SF cells: ScriptMetadata name + token sanity (usage=1)
#  3) RR_NATIVE_MOVE_CLASS_REF: code site 0x937450 = 48 8B 0D, disp -> cell
#     0x74DD6D8 (MoveItemAction)
#  4) RR_NATIVE_REPLICATION_CLASS: cell 0x74BD9B8 (ReplicationUtil)
#  5) RR_NATIVE_INVENTORY_SLOT_GET: armor_static 160B window at 0x3C7B930
#     must contain a RIP-relative load of ISD cell 0x7456698; old window
#     0x74B7898 must NOT (negative control)
#  6) RR_NATIVE_NULL_COST: bytes at 0x741930 == 33 C0 C3
import re, struct, hashlib, time

BASE = r"C:\Users\norum\Desktop\Rob run"
GA   = BASE + r"\rebase\GameAssembly.dll"
SJ   = BASE + r"\rebase\script.json"
OUT  = BASE + r"\rebase\_verify_out.txt"
LOG  = BASE + r"\rebase\agent_log.txt"
GA_SHA_EXPECT = "ba1f6c3e1ce673a6339699d5db6721707b1417937dc07992e5f889a75f784e22"

ISD_CELL   = 0x7456698
MIA_CELL   = 0x74DD6D8
RU_CELL    = 0x74BD9B8
MOVE_SITE  = 0x937450
ISD_WINDOW = 0x3C7B930
OLD_WINDOW = 0x74B7898
NULL_COST  = 0x741930

SF_CELLS = {
    0x74A22E8: "Models.References.Input.UseEntityCommandDescription_TypeInfo",
    0x7456240: "Models.Models.InventorySlot.InventorySlot_TypeInfo",
    0x74B8118: "Models.Models.GameModels_TypeInfo",
    0x7458440: "Game.Battle.Entities.Player.Camera.BattleCameraModel_TypeInfo",
    0x74DAAE8: "Models.Models.WorldEntities.WorldEntitiesModel_TypeInfo",
    0x745BBF0: "Models.Models.BattleCharacter.BattleCharacterModel_TypeInfo",
}

L = []
def log(s=""):
    print(s)
    L.append(s)

t0 = time.time()
data = open(GA, "rb").read()

# ---- PE -------------------------------------------------------------------
e = struct.unpack_from("<I", data, 0x3C)[0]
nsec = struct.unpack_from("<H", data, e+6)[0]
szopt = struct.unpack_from("<H", data, e+20)[0]
sections = []
for i in range(nsec):
    o = e + 24 + szopt + 40*i
    name = data[o:o+8].rstrip(b"\x00").decode("ascii", "replace")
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

# ---- ScriptMetadata addr -> name -------------------------------------------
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
            pending = int(m.group(1)); continue
        m = name_re.search(line)
        if m and pending is not None:
            addr2name[pending] = m.group(1)
            pending = None
log("== round 13: header patch verification ==")
log("ScriptMetadata entries=%s" % format(len(addr2name), ","))

# ---- 1) SHA-256 --------------------------------------------------------------
h = hashlib.sha256()
with open(GA, "rb") as f:
    for chunk in iter(lambda: f.read(1 << 22), b""):
        h.update(chunk)
sha = h.hexdigest()
log("")
log("== 1) GameAssembly SHA-256 ==")
log("  %s  %s" % (sha, "OK" if sha == GA_SHA_EXPECT else "!! MISMATCH"))

# ---- 2) RR_SF cells ----------------------------------------------------------
log("")
log("== 2) RR_SF cells (ScriptMetadata name + token sanity) ==")
sf_ok = 0
for rva, expect in sorted(SF_CELLS.items()):
    o = rva2off(rva)
    tok = struct.unpack_from("<Q", data, o)[0]
    usage = (tok & 0xE0000000) >> 29
    idxv = (tok & 0x1FFFFFFE) >> 1
    valid = (tok < 0xFFFFFFFF and 1 <= usage <= 6
             and tok == ((usage << 29) | (idxv << 1)) + 1)
    nm = addr2name.get(rva)
    ok = (nm == expect) and valid and usage == 1
    sf_ok += ok
    log("  0x%-9X %-72s tok=%016X usage=%d %s" % (
        rva, nm or "(no ScriptMetadata name)", tok, usage, "OK" if ok else "!!"))
    if nm and nm != expect:
        log("             expected: %s" % expect)
log("  cells OK: %d/%d" % (sf_ok, len(SF_CELLS)))

# ---- 3) MOVE_CLASS_REF -------------------------------------------------------
log("")
log("== 3) RR_NATIVE_MOVE_CLASS_REF = 0x%X (code site) ==" % MOVE_SITE)
o = rva2off(MOVE_SITE)
ref = data[o:o+7]
log("  bytes: %s" % ref.hex(" "))
if ref[:3] == bytes((0x48, 0x8B, 0x0D)):
    disp = struct.unpack_from("<i", ref, 3)[0]
    tgt = MOVE_SITE + 7 + disp
    nm = addr2name.get(tgt)
    log("  48 8B 0D disp=%+d (0x%X) -> target 0x%X  name=%s  %s" % (
        disp, disp & 0xFFFFFFFF, tgt, nm,
        "OK" if tgt == MIA_CELL else "!! expected 0x%X" % MIA_CELL))
else:
    log("  !! not a 48 8B 0D site")

# ---- 4) REPLICATION_CLASS ----------------------------------------------------
log("")
log("== 4) RR_NATIVE_REPLICATION_CLASS = 0x%X (data cell) ==" % RU_CELL)
o = rva2off(RU_CELL)
tok = struct.unpack_from("<Q", data, o)[0]
nm = addr2name.get(RU_CELL)
log("  tok=%016X name=%s  %s" % (tok, nm,
    "OK" if nm == "Models.Replication.ReplicationUtil_TypeInfo" else "!!"))

# ---- 5) INVENTORY_SLOT_GET armor_static window ------------------------------
def window_scan(rva, label):
    o = rva2off(rva)
    sites = []
    for i in range(160 - 7):
        j = o + i
        if data[j] == 0x48 and data[j+1] in (0x8B, 0x8D) and (data[j+2] & 0xC7) == 5:
            disp = struct.unpack_from("<i", data, j+3)[0]
            sites.append((rva + i, rva + i + 7 + disp))
    log("  -- %s (0x%X, 160B): %d RIP-relative site(s)" % (label, rva, len(sites)))
    isd_first = None
    for site, tgt in sites:
        nm = addr2name.get(tgt) or ""
        hit = "InventorySlotDescription" in nm
        if hit and isd_first is None:
            isd_first = site
        log("     site 0x%-9X -> 0x%-9X %s%s" % (site, tgt, nm or "-",
            "   <== ISD" if hit else ""))
    return isd_first

log("")
log("== 5) RR_NATIVE_INVENTORY_SLOT_GET window ==")
new_first = window_scan(ISD_WINDOW, "NEW 0x3C7B930")
log("  verdict NEW:  %s" % ("OK" if new_first else "!! no ISD load in window"))
old_first = window_scan(OLD_WINDOW, "OLD 0x74B7898 (negative control)")
log("  verdict OLD:  %s" % ("!! ISD found (control broken)" if old_first else "OK (no ISD, as expected)"))

# ---- 6) NULL_COST -------------------------------------------------------------
log("")
log("== 6) RR_NATIVE_NULL_COST = 0x%X (33 C0 C3) ==" % NULL_COST)
o = rva2off(NULL_COST)
code = data[o:o+3]
log("  bytes: %s  name=%s  %s" % (code.hex(" "),
    addr2name.get(NULL_COST) or "-",
    "OK" if code == bytes((0x33, 0xC0, 0xC3)) else "!! expected 33 C0 C3"))

log("")
log("elapsed %.1fs" % (time.time() - t0))

with open(OUT, "w", encoding="ascii") as f:
    f.write("\n".join(L) + "\n")
with open(LOG, "a", encoding="ascii") as f:
    f.write("\n=== ROUND 13 verify - %s ===\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
    f.write("In-file verification of FINAL header patch values (SF cells, native\n"
            "code sites/cells, armor_static windows, NULL_COST body, SHA-256).\n")
    f.write("\n".join(L) + "\n")
print("[written: %s + agent_log append]" % OUT)