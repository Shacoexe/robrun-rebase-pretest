import re, struct, collections, bisect, mmap

DUMP = r'C:\Users\norum\Desktop\Rob run\rebase\dump.cs'
GA = r'C:\Users\norum\Desktop\Rob run\rebase\GameAssembly.dll'
META = r'C:\Users\norum\Desktop\Rob run\rebase\global-metadata.dat'
OUT = r'C:\Users\norum\Desktop\Rob run\rebase\_explore_out.txt'
AGENTLOG = r'C:\Users\norum\Desktop\Rob run\rebase\agent_log.txt'

CODE_LO, CODE_HI = 0x708000, 0x708000 + 0x564185F
DATA_LO, DATA_HI = 0x7279000, 0x7279000 + 0x92A600

out = open(OUT, 'w', encoding='utf-8')
def P(*a):
    out.write(' '.join(str(x) for x in a) + '\n')

# ================= 0. PE =================
f = open(GA, 'rb')
mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
e_lfanew = struct.unpack_from('<I', mm, 0x3C)[0]
nsec = struct.unpack_from('<H', mm, e_lfanew + 6)[0]
optsize = struct.unpack_from('<H', mm, e_lfanew + 20)[0]
soff = e_lfanew + 24 + optsize
secs = []
for i in range(nsec):
    o = soff + 40 * i
    vs, va, rs, rp = struct.unpack_from('<IIII', mm, o + 8)
    secs.append((va, max(vs, rs), rp))
def rva2off(rva):
    for va, size, rp in secs:
        if va <= rva < va + size:
            return rp + (rva - va)
    return None

fm = open(META, 'rb')
md = mmap.mmap(fm.fileno(), 0, access=mmap.ACCESS_READ)
NMD = len(md)
mv = memoryview(md)
up = struct.unpack_from

def occurrences(pat, cap=48):
    res = []
    s = 0
    while len(res) < cap:
        i = md.find(pat, s)
        if i < 0:
            break
        res.append(i)
        s = i + 1
    return res

def mdstr_at(foff, n=56):
    if foff is None or not (0 <= foff < NMD):
        return None
    b = md[foff:foff + n].split(b'\0')[0]
    return b.decode('latin1') if b and all(32 <= c < 127 for c in b) else None

# ================= 1. header =================
P('######## 1. metadata header ########')
hdr = up('<32I', md, 0)
P('  magic=0x%08X version=%d  filesize=%d' % (hdr[0], hdr[1], NMD))
for i in range(32):
    P('    u32[%02d] @0x%02X = 0x%-10X %d' % (i, 4 * i, hdr[i], hdr[i]))

# ================= 2. brute-force table base T =================
P('')
P('######## 2. brute-force string-table base T ########')
PAIRS = [('InventorySlotDescription', 0x21299), ('UseEntityCommandDescription', 0x2A929),
         ('WorldEntitiesModel', 0x9E3F), ('InventorySlot', 0x2128B), ('BattleCameraModel', 0x1925B),
         ('GameModels', 0x1C10D), ('BattleCharacterModel', 0x37A37), ('BattleCharacterModel', 0x20CB5),
         ('BattleCharacterModel', 0x337E1), ('WorldModel', 0x193C1), ('WorldModel', 0x2B779),
         ('WorldModel', 0x24CDB), ('WorldModel', 0x2029F)]
PREF = {'InventorySlotDescription': b'Inven', 'UseEntityCommandDescription': b'UseEn',
        'WorldEntitiesModel': b'WorlE', 'InventorySlot': b'Inven', 'BattleCameraModel': b'Battl',
        'GameModels': b'GameM', 'BattleCharacterModel': b'Battl', 'WorldModel': b'World'}
occs = {}
for name, idx in PAIRS:
    if name not in occs:
        occs[name] = occurrences(name.encode() + b'\0', 24)
    P('  %-30s idx 0x%-7X occs=%s' % (name, idx, [hex(x) for x in occs[name][:10]]))
ISD_set = set(occs['InventorySlotDescription'])
UECD_set = set(occs['UseEntityCommandDescription'])
WEM_set = set(occs['WorldEntitiesModel'])
ISD_l = occs['InventorySlotDescription']

IDX1, IDX2, IDX3 = 0x21299, 0x2A929, 0x9E3F
HEAPMAX = 0x1400000
TMAX = NMD - 4 * 0x37A37 - 16
hits = []
# forced diagnostics at T=0x17C (u32[02] guess)
for T0 in (0x17C,):
    P('  -- forced probe T=0x%X --' % T0)
    for name, idx in PAIRS[:6]:
        p = T0 + 4 * idx
        if p + 4 <= NMD:
            e = up('<I', mv, p)[0]
            P('    %-30s entry=0x%-8X rel->%r abs-in-md->%r' % (name, e, mdstr_at(e), mdstr_at(e)))

for T in range(0, TMAX, 4):
    e1 = up('<I', mv, T + 4 * IDX1)[0]
    if e1 >= HEAPMAX:
        continue
    # V2: absolute entries
    if e1 in ISD_set:
        e2 = up('<I', mv, T + 4 * IDX2)[0]
        e3 = up('<I', mv, T + 4 * IDX3)[0]
        if e2 in UECD_set and e3 in WEM_set:
            hits.append(('V2abs', T, 0))
            continue
    # V1: relative entries, D solved from an ISD occurrence
    p2 = T + 4 * IDX2
    p3 = T + 4 * IDX3
    if p2 + 4 > NMD or p3 + 4 > NMD:
        continue
    e2 = up('<I', mv, p2)[0]
    if e2 >= HEAPMAX:
        continue
    for S1 in ISD_l:
        D = S1 - e1
        if not (0x100 <= D < NMD):
            continue
        S2 = D + e2
        if not (0 <= S2 <= NMD - 5) or md[S2:S2 + 5] != b'UseEn':
            continue
        e3 = up('<I', mv, p3)[0]
        S3 = D + e3
        if 0 <= S3 <= NMD - 5 and md[S3:S3 + 5] == b'WorlE':
            hits.append(('V1rel', T, D))
P('  scan done: %d candidate hits' % len(hits))
for h in hits[:20]:
    P('    %s T=0x%X D=0x%X' % h)

# full 13-pair verification for each hit
def verify(T, D, variant):
    ok = 0
    det = []
    for name, idx in PAIRS:
        p = T + 4 * idx
        if p + 4 > NMD:
            det.append((name, idx, None, False))
            continue
        e = up('<I', mv, p)[0]
        S = e if variant == 'V2abs' else D + e
        good = 0 <= S <= NMD - len(name) - 1 and md[S:S + len(name) + 1] == name.encode() + b'\0'
        ok += good
        det.append((name, idx, S, good))
    return ok, det

best = None
for variant, T, D in hits:
    ok, det = verify(T, D, variant)
    P('  %s T=0x%X D=0x%X verified %d/%d' % (variant, T, D, ok, len(PAIRS)))
    if best is None or ok > best[0]:
        best = (ok, variant, T, D, det)
if best is None:
    P('  !! no hits at all')
    best = (0, 'V1rel', 0x17C, 0, [])
ok, VAR, T, D, det = best
P('')
P('  WINNER: %s T=0x%X D=0x%X score=%d/%d' % (VAR, T, D, ok, len(PAIRS)))
for name, idx, S, good in det:
    P('    %-30s idx 0x%-7X S=%s %s str=%r' % (name, idx, hex(S) if S is not None else '-', 'OK' if good else 'BAD', mdstr_at(S) if S is not None else None))

TBL = T
def soff(i):
    return up('<I', mv, TBL + 4 * i)[0] if VAR == 'V2abs' else D + up('<I', mv, TBL + 4 * i)[0]
_sn = {}
def sname(i, n=72):
    if i in _sn:
        return _sn[i]
    o = soff(i)
    r = None
    if 0 <= o < NMD:
        b = md[o:o + n].split(b'\0')[0]
        if b and all(32 <= c < 127 for c in b):
            r = b.decode('latin1')
    _sn[i] = r
    return r
P('  strings[0..15] = %r' % [sname(i) for i in range(16)])

# ================= 3. dump parse =================
P('')
P('######## 3. dump parse ########')
RVA_RE = re.compile(r'//\s*RVA:\s*0x([0-9A-Fa-f]+)')
TDI_RE = re.compile(r'//\s*TypeDefIndex:\s*(\d+)')
DECL_RE = re.compile(r'(?:class|struct|interface|enum)\s+([\w.`+]+)')
NS_RE = re.compile(r'//\s*Namespace:\s*([\w.`<>, ]+)')
methods = []
rva_to_entries = collections.defaultdict(list)
cid_names = {}
cid_tdi = {}
name_to_cids = collections.defaultdict(list)
cid_line = {}
cur_ns = ''
cur_cid = -1
lines = open(DUMP, encoding='utf-8', errors='replace').readlines()
pending_rva = None
for i, line in enumerate(lines):
    if '// Namespace:' in line:
        m = NS_RE.search(line)
        if m:
            cur_ns = m.group(1).strip()
        continue
    if 'TypeDefIndex:' in line:
        m = TDI_RE.search(line)
        dm = DECL_RE.search(line)
        if m and dm:
            cur_cid = len(cid_names)
            cid_names[cur_cid] = (cur_ns, dm.group(1))
            cid_tdi[cur_cid] = int(m.group(1))
            name_to_cids[dm.group(1)].append(cur_cid)
            cid_line[cur_cid] = i
        pending_rva = None
        continue
    m = RVA_RE.search(line)
    if m:
        pending_rva = int(m.group(1), 16)
        continue
    if pending_rva is not None:
        rva = pending_rva
        pending_rva = None
        if line.strip().startswith('//') or line.strip().startswith('['):
            continue
        idx2 = len(methods)
        methods.append((rva, cur_cid))
        rva_to_entries[rva].append(idx2)
P('  methods=%d classes=%d' % (len(methods), len(cid_names)))
starts = sorted(rva_to_entries)
start_set = set(starts)
def owner(rva):
    j = bisect.bisect_right(starts, rva) - 1
    return methods[rva_to_entries[starts[j]][0]] if j >= 0 else None
def cname(cid):
    ns, nm = cid_names.get(cid, ('?', '?'))
    return '%s.%s' % (ns, nm)
def owner_name(rva):
    m = owner(rva)
    return cname(m[1]) if m else '?'
simple_names = set(nm for ns, nm in cid_names.values())
del lines

# ================= 4. token table =================
P('')
P('######## 4. token table + decode ########')
doff = rva2off(DATA_LO)
ncell = (DATA_HI - DATA_LO) // 8
tok = collections.defaultdict(list)
maxidx = 0
for i in range(ncell):
    v = up('<Q', mm, doff + 8 * i)[0]
    if v and v < (1 << 32):
        k, ix = v >> 28, v & 0xFFFFFFF
        tok[(k, ix)].append(DATA_LO + 8 * i)
        if ix > maxidx:
            maxidx = ix
kinds = collections.Counter()
for (k, i), cl in tok.items():
    kinds[k] += len(cl)
P('  token cells=%d distinct=%d kinds=%s maxidx=0x%X' % (sum(kinds.values()), len(tok), dict(sorted(kinds.items())), maxidx))

LIM = min(maxidx + 1, 8000000)
kind_tot = collections.Counter()
kind_dec = collections.Counter()
kind_cls = collections.Counter()
name_cells = collections.defaultdict(list)
for (k, idx), cells in tok.items():
    kind_tot[k] += len(cells)
    if idx >= LIM:
        continue
    nm = sname(idx)
    if nm is None:
        continue
    kind_dec[k] += len(cells)
    if nm in simple_names:
        kind_cls[k] += len(cells)
    name_cells[nm].extend((c, k) for c in cells)
for k in sorted(kind_tot):
    P('  kind 0x%-2X cells=%-7d decoded=%-7d classname=%-7d' % (k, kind_tot[k], kind_dec[k], kind_cls[k]))

# ================= 5. site rescan =================
P('')
P('######## 5. site rescan ########')
coff = rva2off(CODE_LO)
sec = mm[coff:coff + (CODE_HI - CODE_LO)]
def body(rva, n):
    if not (CODE_LO <= rva < CODE_HI):
        return b''
    return sec[rva - CODE_LO:rva - CODE_LO + n]
all_sites = []
rcx_sites = []
pos = 0
while True:
    j = sec.find(b'\x48\x8b', pos)
    if j < 0:
        break
    pos = j + 1
    if j + 7 > len(sec):
        break
    b2 = sec[j + 2]
    if (b2 & 0xC7) != 0x05:
        continue
    disp = up('<i', sec, j + 3)[0]
    tgt = (CODE_LO + j) + 7 + disp
    if not (DATA_LO <= tgt < DATA_HI) or tgt % 8:
        continue
    srva = CODE_LO + j
    all_sites.append((srva, tgt))
    if b2 == 0x0D:
        rcx_sites.append((srva, tgt))
cell_tot = collections.Counter()
cell_rcx = collections.Counter()
for srva, tgt in all_sites:
    cell_tot[tgt] += 1
for srva, tgt in rcx_sites:
    cell_rcx[tgt] += 1
P('  sites rcx=%d any=%d' % (len(rcx_sites), len(all_sites)))

# ================= 6. targets =================
P('')
P('######## 6. target cells ########')
TARGETS = ['MoveItemAction', 'ReplicationUtil', 'GameModels', 'WorldModel', 'BattleCameraModel',
           'BattleCharacterModel', 'UseEntityCommandDescription', 'InventorySlot',
           'InventorySlotDescription', 'WorldEntitiesModel', 'CinemachineBrain',
           'VoiceChatBattleParticipantModel', 'BattleCharacterSlotData', 'HideObjectModel']
resolved = {}
for nm in TARGETS:
    cl = sorted(set((c, k) for c, k in name_cells.get(nm, [])))
    resolved[nm] = sorted(set(c for c, k in cl))
    P('  %-32s -> %s' % (nm, [(hex(c), k, cell_tot[c], cell_rcx[c]) for c, k in cl][:14]))

P('')
P('  -- anchor: cells 0x7456698 / 0x74315a0 / 0x74f7540 --')
for c in (0x7456698, 0x74315A0, 0x74F7540):
    for (k, ix), cl in tok.items():
        if c in cl:
            P('    cell 0x%-9X kind 0x%-2X idx 0x%-8X name=%r' % (c, k, ix, sname(ix)))

# ================= 7. MIA / RU detail =================
P('')
P('######## 7. MIA / RU site detail ########')
for nm in ('MoveItemAction', 'ReplicationUtil'):
    for c in resolved.get(nm, []):
        P('=== %s cell 0x%X total=%d rcx=%d' % (nm, c, cell_tot[c], cell_rcx[c]))
        n = 0
        for srva, tgt in rcx_sites:
            if tgt == c:
                n += 1
                if n <= 30:
                    P('  rcx 0x%-9X mstart=%-5s owner=%s' % (srva, srva in start_set, owner_name(srva)))
                    P('      hex: %s' % body(srva, 24).hex(' '))
        P('  total rcx=%d' % n)

# ================= 8. window scans (fixed) =================
P('')
P('######## 8. native window scans (fixed offsets) ########')
def scan_window(base, n, label):
    P('  -- %s @0x%X (%dB) --' % (label, base, n))
    w = body(base, n)
    P('  hex: %s' % w.hex(' '))
    for pat, pn in ((b'\x48\x8b', 'mov'), (b'\x48\x8d', 'lea')):
        j = 0
        while True:
            j = w.find(pat, j)
            if j < 0:
                break
            j2 = j + 1
            if j + 7 <= len(w):
                b2 = w[j + 2]
                if (b2 & 0xC7) == 0x05:
                    disp = up('<i', w, j + 3)[0]
                    tgt = (base + j) + 7 + disp
                    P('    %s 0x%-9X b2=0x%02X tgt=0x%-9X%s' %
                      (pn, base + j, b2, tgt, '  <== ISD 0x7456698' if tgt == 0x7456698 else ''))
            j = j2
scan_window(0x3C7B930, 160, 'INVENTORY_SLOT_GET')
P('  -- NULL_COST 0x741930: %s' % body(0x741930, 16).hex(' '))
P('  -- old MOVE 0xA3094E: %s' % body(0xA3094E, 16).hex(' '))

# ================= 9. summary =================
P('')
P('######## 9. summary ########')
P('  WINNER %s T=0x%X D=0x%X score=%d/%d LIM=%d' % (VAR, T, D, ok, len(PAIRS), LIM))
for nm in TARGETS:
    P('  %-32s cells=%s' % (nm, [(hex(c), cell_tot[c], cell_rcx[c]) for c in resolved.get(nm, [])][:8]))

out.close()
mm.close()
f.close()
md.close()
fm.close()

with open(AGENTLOG, 'a', encoding='utf-8') as al:
    al.write('[round9-explore] string-table %s T=0x%X D=0x%X score=%d/%d; kinds decoded=%s; '
             'MIA cells=%s; RU cells=%s -> _explore_out.txt\n'
             % (VAR, T, D, ok, len(PAIRS), dict(sorted(kind_dec.items())),
                [hex(c) for c in resolved.get('MoveItemAction', [])],
                [hex(c) for c in resolved.get('ReplicationUtil', [])]))
print('done -> %s' % OUT)