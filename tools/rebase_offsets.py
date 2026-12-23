#!/usr/bin/env python3
"""Rebase the Rob Run RR offset headers onto the new Il2CppDumper dump.

Stdlib only, re-runnable. Parses the three generated headers in src/client,
stream-parses rebase/dump.cs, matches every RR_OFF_* by its qualified
Namespace.Class.Field comment, recovers RR_SF_* class cells and the four
RR_NATIVE_* values (class cells / code site / method RVA) by scanning
GameAssembly.dll, then rewrites the headers in place, backs them up and
writes rebase/rebase_report.md.
"""
import re
import os
import sys
import struct
import hashlib
import shutil
import datetime
from collections import Counter

ROOT = r'C:\Users\norum\Desktop\Rob run'
REBASE = os.path.join(ROOT, 'rebase')
CLIENT = os.path.join(ROOT, 'src', 'client')
DUMP = os.path.join(REBASE, 'dump.cs')
GAMEASM = os.path.join(REBASE, 'GameAssembly.dll')
NEW_GA_SHA = 'ba1f6c3e1ce673a6339699d5db6721707b1417937dc07992e5f889a75f784e22'
STEAM_BUILD = '27598886'
OLD_BUILD = '26866884'
REBASE_DATE = '2026-12-23'
BACKUP_DIR = os.path.join(REBASE, 'backup_headers')
REPORT = os.path.join(REBASE, 'rebase_report.md')
LOG = os.path.join(REBASE, 'agent_log.txt')

HDR_MAIN = os.path.join(CLIENT, 'robrun_offsets.h')
HDR_SDK = os.path.join(CLIENT, 'robrun_sdk_offsets.h')
HDR_NATIVE = os.path.join(CLIENT, 'rr_native_offsets.h')

# Class whose Il2CppClass* data cell backs each RR_SF_* / RR_NATIVE_* define.
SF_TYPES = {
    'RR_SF_USEENTITYCOMMANDDESCRIPTION': 'UseEntityCommandDescription',
    'RR_SF_INVENTORYSLOT': 'InventorySlot',
    'RR_SF_GAMEMODELS': 'GameModels',
    'RR_SF_WORLDMODEL': 'WorldModel',
    'RR_SF_BATTLECAMERAMODEL': 'BattleCameraModel',
    'RR_SF_WORLDENTITIESMODEL': 'WorldEntitiesModel',
    'RR_SF_BATTLECHARACTERMODEL': 'BattleCharacterModel',
}
NATIVE_CELLS = {
    'RR_NATIVE_REPLICATION_CLASS': 'ReplicationUtil',
    'RR_NATIVE_INVENTORY_SLOT_GET': 'InventorySlotDescription',
    'RR_NATIVE_MOVE_CLASS_REF': 'MoveItemAction',   # cell; code site found separately
}

# --- Final verified values (rebase rounds 10-13; rebase/_verify_out.txt) ---
# The heuristic cell/site scans below are kept as history/fallback; these
# ScriptMetadata-verified values win when present.
# RR_SF_*: define -> (rva, script.json ScriptMetadata name / reason)
VERIFIED_SF = {
    'RR_SF_USEENTITYCOMMANDDESCRIPTION': (0x74A22E8, 'Models.References.Input.UseEntityCommandDescription_TypeInfo'),
    'RR_SF_INVENTORYSLOT': (0x7456240, 'Models.Models.InventorySlot.InventorySlot_TypeInfo'),
    'RR_SF_GAMEMODELS': (0x74B8118, 'Models.Models.GameModels_TypeInfo'),
    'RR_SF_BATTLECAMERAMODEL': (0x7458440, 'Game.Battle.Entities.Player.Camera.BattleCameraModel_TypeInfo'),
    'RR_SF_WORLDENTITIESMODEL': (0x74DAAE8, 'Models.Models.WorldEntities.WorldEntitiesModel_TypeInfo'),
    'RR_SF_BATTLECHARACTERMODEL': (0x745BBF0, 'Models.Models.BattleCharacter.BattleCharacterModel_TypeInfo'),
}
# Old value intentionally kept (no cell / zero consumers); proof: _probe_reg4_out.txt
VERIFIED_KEEP_OLD = {
    'RR_SF_WORLDMODEL': (0x8206828, 'nessuna cella nel nuovo binario (probe 4: 0/2 slot types[] con token); zero consumer nel repo'),
}
# RR_NATIVE_*: consumer contracts verified in src/client (rr_game.c, rr_autoloot_read.h)
VERIFIED_NATIVE = {
    'RR_NATIVE_MOVE_CLASS_REF': (0x937450, 'code 48 8B 0D disp=0x6BA6281 -> cella MoveItemAction 0x74DD6D8'),
    'RR_NATIVE_REPLICATION_CLASS': (0x74BD9B8, 'data cell Models.Replication.ReplicationUtil_TypeInfo'),
    'RR_NATIVE_INVENTORY_SLOT_GET': (0x3C7B930, 'finestra armor_static 160B: cella ISD 0x7456698 caricata al sito +0x12'),
    'RR_NATIVE_NULL_COST': (0x741930, 'metodo null-return, corpo 33 C0 C3'),
}
# RR_OFF_* defines whose dump.cs field was removed/renamed upstream; the old
# value is kept on purpose (rationale in the header comments).
KEEP_OLD_SDK = {
    'RR_OFF_FC_BRAIN_ACTIVE': 'mActiveCameraPreviousFrame rimosso da CinemachineBrain; il consumer freecam degrada tramite i check u_is()',
    'RR_OFF_FC_BLEND_STATE': 'CinemachineBlendListCamera assente dal dump nuovo; nessun consumer del define',
    'RR_OFF_VOICE_HIDE_ID': 'HideObjectEntityId rimosso da VoiceChatBattleParticipantModel (campi terminano a 0x60); rr_hiding.h legge 0x64 (padding adiacente)',
    'RR_OFF_SLOT_NICKNAME': 'Nickname rinominato ClanTag: stesso offset 0x30, stesso contratto IPrimitiveData<string>',
}

DEF_RE = re.compile(r'^#define\s+(RR_(?:OFF|SF|NATIVE)_\w+)\s+(0[xX][0-9A-Fa-f]+)(u?)\b(.*)$')
NS_RE = re.compile(r'^// Namespace:\s*(.*?)\s*$')
CLS_RE = re.compile(
    r'^(?:\s*(?:public|private|protected|internal|abstract|sealed|static|partial|ref)\s+)*'
    r'(?P<kw>class|struct|enum|interface)\s+(?P<name>\S+?)(?:\s*:\s*[^/]+?)?\s*//'
    r'\s*TypeDefIndex:\s*(?P<tdi>\d+)')
FLD_RE = re.compile(r'(?P<name>\S+)\s*;\s*//\s*0x(?P<off>[0-9A-Fa-f]+)\s*$')
RVA_RE = re.compile(r'^\s*// RVA: 0x(?P<rva>[0-9A-Fa-f]+)\s+Offset')
COMMENT_RE = re.compile(r'/\*\s*(.*?)\s*\*/')

_log_lines = []


def log(msg):
    ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    line = '%s | %s' % (ts, msg)
    _log_lines.append(line)
    print(line)


def flush_log():
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('\n'.join(_log_lines) + '\n')


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(1 << 22)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ---------------------------------------------------------------- PE parsing
def parse_pe(path):
    with open(path, 'rb') as f:
        head = f.read(4096)
    pe = struct.unpack('<I', head[0x3c:0x40])[0]
    nsec = struct.unpack('<H', head[pe + 6:pe + 8])[0]
    optsize = struct.unpack('<H', head[pe + 20:pe + 22])[0]
    secoff = pe + 24 + optsize
    sections = []
    for i in range(nsec):
        o = secoff + i * 40
        name = head[o:o + 8].rstrip(b'\0').decode()
        vs, va, rs, rp = struct.unpack('<IIII', head[o + 8:o + 24])
        sections.append({'name': name, 'va': va, 'vs': vs, 'rp': rp, 'rs': rs})
    return sections


def rva_to_off(sections, rva):
    for s in sections:
        if s['va'] <= rva < s['va'] + max(s['vs'], s['rs']):
            return s['rp'] + (rva - s['va'])
    return None


def section_of(sections, rva):
    for s in sections:
        if s['va'] <= rva < s['va'] + max(s['vs'], s['rs']):
            return s
    return None


# ------------------------------------------------------------ header parsing
def parse_header(path):
    entries = []
    with open(path, 'r', encoding='utf-8', errors='replace', newline='') as f:
        lines = f.read().split('\n')
    for idx, line in enumerate(lines):
        m = DEF_RE.match(line.rstrip('\r'))
        if m:
            name, raw, suffix, rest = m.groups()
            cm = COMMENT_RE.search(rest)
            entries.append({
                'name': name, 'raw': raw, 'val': int(raw, 16), 'suffix': suffix,
                'rest': rest, 'comment': cm.group(1) if cm else '', 'line': idx,
            })
    return lines, entries


def qual_of(comment):
    """Qualified comment -> (qual_string, want_static)."""
    c = comment.strip()
    want_static = False
    m = re.search(r'[;.]?\s*static\s*$', c)
    if m:
        want_static = True
        c = c[:m.start()].strip().rstrip(';. ').strip()
    c = c.split(';')[0].strip()
    if not c or ' ' in c and '.' not in c:
        return None, want_static          # e.g. "142/74 method refs"
    return c, want_static


# --------------------------------------------------------------- dump.cs parse
def parse_dump_clean(targets):
    """Stream-parse dump.cs.

    Returns (fields, name_only, methods_by_class, all_rvas).
    fields[(ns, cls)][fname] = (off, is_static)
    name_only[cls][fname]    = (off, is_static, ns)   (first wins)
    methods_by_class[cls]    = [rva, ...] for target classes
    all_rvas                 = [rva, ...] every method (for NULL_COST scan)
    """
    fields = {}
    name_only = {}
    methods_by_class = {t: [] for t in targets}
    all_rvas = []
    cur_ns = ''
    cur_cls = None
    pending_rva = None
    n_cls = n_fld = n_mth = 0
    with open(DUMP, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('// Namespace:'):
                m = NS_RE.match(line)
                cur_ns = m.group(1) if m else ''
                continue
            if 'TypeDefIndex:' in line:
                m = CLS_RE.match(line)
                if m:
                    cur_cls = m.group('name')
                    n_cls += 1
                    continue
            m = RVA_RE.match(line)
            if m:
                pending_rva = int(m.group('rva'), 16)
                continue
            if pending_rva is not None:
                rva = pending_rva
                pending_rva = None
                sig = line.strip()
                if sig and cur_cls is not None:
                    all_rvas.append(rva)
                    n_mth += 1
                    base = cur_cls.rsplit('.', 1)[-1]
                    for t in targets:
                        if cur_cls == t or base == t:
                            methods_by_class[t].append(rva)
                            break
                continue
            stripped = line.rstrip('\n')
            if '; // 0x' in stripped and 'RVA:' not in stripped:
                m = FLD_RE.search(stripped)
                if m and cur_cls is not None:
                    fname = m.group('name')
                    off = int(m.group('off'), 16)
                    st = re.search(r'\bstatic\b', line) is not None
                    fields.setdefault((cur_ns, cur_cls), {})[fname] = (off, st)
                    name_only.setdefault(cur_cls, {}).setdefault(fname, (off, st, cur_ns))
                    n_fld += 1
    log('dump.cs parsed: %d classes, %d fields, %d methods' % (n_cls, n_fld, n_mth))
    return fields, name_only, methods_by_class, all_rvas


# ------------------------------------------------------------- field matching
def field_variants(fld):
    vs = [fld]
    if fld.startswith('<') and '>' in fld:
        prop = fld[1:fld.index('>')]
        if prop:
            vs.append(prop)
    else:
        vs.append('<%s>k__BackingField' % fld)
    return vs


def resolve_field(qual, want_static, fields, name_only):
    """Try qualified splits: class = q[s:-1], ns = q[:s], s from tightest."""
    q = [p for p in qual.split('.') if p]
    if len(q) < 2:
        return None
    for s in range(len(q) - 2, -1, -1):
        cls = '.'.join(q[s:-1])
        ns = '.'.join(q[:s])
        flds = fields.get((ns, cls))
        how = 'exact'
        if flds is None:
            flds = name_only.get(cls)
            how = 'name-only'
        if not flds:
            continue
        best = None
        for v in field_variants(q[-1]):
            hit = flds.get(v)
            if not hit:
                continue
            off, st = hit[0], hit[1]
            if best is None:
                best = (off, st)
            elif want_static and st and not best[1]:
                best = (off, st)
            elif not want_static and not st and best[1]:
                best = (off, st)
        if best:
            return best[0], best[1], how, cls, ns
    return None


# ------------------------------------------------------------ cell recovery
def scan_cell(sections, f, cls_rvas, data_va, data_end, cap=0x10000):
    """Count rip-relative class-cell loads inside methods of one class."""
    counter = Counter()
    for rva in cls_rvas:
        off = rva_to_off(sections, rva)
        if off is None:
            continue
        f.seek(off)
        body = f.read(cap)
        seen = set()
        n = len(body) - 7
        i = 0
        while i < n:
            b0 = body[i]
            if 0x40 <= b0 <= 0x4f and body[i + 1] in (0x8b, 0x8d):
                modrm = body[i + 2]
                if (modrm & 0xc7) == 0x05:
                    disp = struct.unpack('<i', body[i + 3:i + 7])[0]
                    tgt = rva + i + 7 + disp
                    if tgt % 8 == 0 and data_va <= tgt < data_end:
                        seen.add(tgt)
                    i += 3
                    continue
            i += 1
        for t in seen:
            counter[t] += 1
    return counter


def scan_code_sites(sections, data, text_sec, cell_rva):
    """Find `48 8B 0D disp32` sites whose target == cell_rva."""
    hits = []
    va0, raw0, size = text_sec['va'], text_sec['rp'], text_sec['rs']
    blob = data[raw0:raw0 + size]
    pos = 0
    pat = b'\x48\x8b\x0d'
    while True:
        pos = blob.find(pat, pos)
        if pos < 0:
            break
        disp = struct.unpack('<i', blob[pos + 3:pos + 7])[0]
        site = va0 + pos
        tgt = site + 7 + disp
        if tgt == cell_rva:
            hits.append(site)
        pos += 1
    return hits


def scan_null_cost(sections, all_rvas, il2cpp_sec):
    """Method start RVAs whose body begins with 33 C0 C3 (xor eax,eax; ret)."""
    f = open(GAMEASM, 'rb')
    f.seek(il2cpp_sec['rp'])
    blob = f.read(il2cpp_sec['rs'])
    base = il2cpp_sec['va']
    cands = []
    for rva in all_rvas:
        o = rva - base
        if 0 <= o <= len(blob) - 3 and blob[o] == 0x33 and blob[o + 1] == 0xc0 and blob[o + 2] == 0xc3:
            cands.append(rva)
    f.close()
    return cands


def method_names_for(cands):
    """Second pass over dump.cs to name candidate RVAs."""
    want = set(cands)
    out = {}
    cur_cls = None
    pending = None
    with open(DUMP, 'r', encoding='utf-8', errors='replace') as f:
        for line in f:
            if 'TypeDefIndex:' in line:
                m = CLS_RE.match(line)
                if m:
                    cur_cls = m.group('name')
                pending = None
                continue
            m = RVA_RE.match(line)
            if m:
                pending = int(m.group('rva'), 16)
                if pending in want:
                    rva = pending
                    nxt = next(f, '')
                    nm = re.search(r'(\S+)\s*\(', nxt.strip())
                    out[rva] = (nm.group(1) if nm else '?', cur_cls or '?')
                continue
    return out


# ------------------------------------------------------------------- rewriting
def fmt_hex(val, old_raw):
    upper = any(c.isupper() for c in old_raw)
    return ('0x%X' if upper else '0x%x') % val


def rewrite_header(path, lines, entries, newvals, header_block):
    """Replace leading comment block + #define values. Returns change list."""
    out = list(lines)
    changes = []
    # leading block: everything before first '#ifndef'
    start = next((i for i, l in enumerate(out) if l.startswith('#ifndef')), None)
    crlf = any(l.endswith('\r') for l in out[:start if start else len(out)])
    block = header_block.split('\n')
    if crlf:
        block = [b + '\r' for b in block]
    if start is not None:
        # keep blank-line structure: replace [0:start] with block + blank
        out = block + [''] + out[start:]
        shift = len(block) + 1 - start
    else:
        shift = 0
    for e in entries:
        i = e['line'] + shift
        line = out[i].rstrip('\r')
        nl = '\r' if out[i].endswith('\r') else ''
        m = DEF_RE.match(line)
        if not m:
            continue
        name, raw, suffix, rest = m.groups()
        nv = newvals.get(name)
        if nv is None:
            # not found / not recovered: keep old value, add marker
            if 'REBASE: NOT FOUND' not in rest and 'NOT RECOVERED' not in rest:
                rest = rest + ' /* REBASE: NOT FOUND in new dump — verify manually */'
                out[i] = '#define %s %s%s%s%s' % (name, raw, suffix, rest, nl)
                changes.append((name, e['val'], None, 'not-found'))
            else:
                changes.append((name, e['val'], None, 'not-found(marked)'))
            continue
        newhex = fmt_hex(nv, raw)
        # strip a previous NOT FOUND marker when value is now known
        rest2 = re.sub(r'\s*/\* REBASE: NOT FOUND in new dump[^*]*\*/', '', rest)
        if nv == e['val']:
            status = 'unchanged'
        else:
            status = 'changed'
        out[i] = '#define %s %s%s%s%s' % (name, newhex, suffix, rest2, nl)
        changes.append((name, e['val'], nv, status))
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write('\n'.join(out))
    return changes


def main():
    t0 = datetime.datetime.now()
    log('PHASE 2 start: rebase_offsets.py running')

    # --- SHA-256 gate ---
    ga_sha = sha256_file(GAMEASM)
    log('GameAssembly SHA-256: %s (expect %s) %s' %
        (ga_sha, NEW_GA_SHA, 'OK' if ga_sha == NEW_GA_SHA else 'MISMATCH'))
    if ga_sha != NEW_GA_SHA:
        print('ABORT: GameAssembly.dll mismatch', file=sys.stderr)
        flush_log()
        return 1
    dump_sha = sha256_file(DUMP)
    log('dump.cs SHA-256: %s' % dump_sha)

    # --- backups ---
    os.makedirs(BACKUP_DIR, exist_ok=True)
    for p in (HDR_MAIN, HDR_SDK, HDR_NATIVE):
        dst = os.path.join(BACKUP_DIR, os.path.basename(p))
        if not os.path.exists(dst):
            shutil.copy2(p, dst)
    log('backups ensured in %s' % BACKUP_DIR)

    # --- parse headers ---
    m_lines, m_entries = parse_header(HDR_MAIN)
    s_lines, s_entries = parse_header(HDR_SDK)
    n_lines, n_entries = parse_header(HDR_NATIVE)
    log('headers parsed: main=%d defines, sdk=%d defines, native=%d defines' %
        (len(m_entries), len(s_entries), len(n_entries)))

    # --- PE ---
    sections = parse_pe(GAMEASM)
    sec = {s['name']: s for s in sections}
    data = sec['.data']
    text = sec['.text']
    il2cpp = sec['il2cpp']
    data_va, data_end = data['va'], data['va'] + data['vs']
    log('PE: .text %x-%x  il2cpp %x-%x  .data %x-%x' %
        (text['va'], text['va'] + text['vs'], il2cpp['va'], il2cpp['va'] + il2cpp['vs'],
         data_va, data_end))

    # --- parse dump.cs ---
    targets = set(SF_TYPES.values()) | set(NATIVE_CELLS.values())
    fields, name_only, methods_by_class, all_rvas = parse_dump_clean(targets)

    # --- RR_OFF matching ---
    report = {'main': [], 'sdk': [], 'native': []}
    newvals_main, newvals_sdk = {}, {}
    for tag, entries, store in (('main', m_entries, newvals_main), ('sdk', s_entries, newvals_sdk)):
        for e in entries:
            qual, want_static = qual_of(e['comment'])
            if e['name'].startswith('RR_SF_') or e['name'].startswith('RR_NATIVE_'):
                continue
            if qual is None:
                report[tag].append((e['name'], e['val'], None, 'no-comment'))
                continue
            r = resolve_field(qual, want_static, fields, name_only)
            if r is None:
                if e['name'] in KEEP_OLD_SDK:
                    store[e['name']] = e['val']
                    report[tag].append((e['name'], e['val'], e['val'], 'kept-old', qual,
                                        '', False, '', KEEP_OLD_SDK[e['name']]))
                else:
                    report[tag].append((e['name'], e['val'], None, 'NOT FOUND', qual))
            else:
                off, st, how, cls, ns = r
                store[e['name']] = off
                status = 'unchanged' if off == e['val'] else 'changed'
                report[tag].append((e['name'], e['val'], off, status, qual,
                                    how, st, cls, ns))
    n_ch = sum(1 for r in report['main'] + report['sdk'] if len(r) > 3 and r[3] == 'changed')
    n_un = sum(1 for r in report['main'] + report['sdk'] if len(r) > 3 and r[3] == 'unchanged')
    n_nf = sum(1 for r in report['main'] + report['sdk'] if len(r) > 3 and r[3] in ('NOT FOUND', 'no-comment'))
    log('RR_OFF match: %d changed, %d unchanged, %d not found' % (n_ch, n_un, n_nf))

    # --- RR_SF / RR_NATIVE cell recovery ---
    # Cells referenced by methods of several target classes are shared/runtime
    # cells, not class cells: filter by document frequency across targets.
    fg = open(GAMEASM, 'rb')
    all_cell_defines = dict(SF_TYPES)
    all_cell_defines.update(NATIVE_CELLS)
    old_cells = {}
    for e in m_entries + s_entries + n_entries:
        old_cells[e['name']] = e['val']
    counters = {}
    for define, cls in sorted(all_cell_defines.items()):
        rvas = methods_by_class.get(cls, [])
        counters[define] = (cls, rvas, scan_cell(sections, fg, rvas, data_va, data_end))
    fg.close()
    df = Counter()
    for cls, rvas, counter in counters.values():
        for c in counter:
            df[c] += 1
    cell_results = {}
    for define, (cls, rvas, counter) in counters.items():
        top = counter.most_common(5)
        best, dfbest = None, 0
        if counter:
            strong = [(c, n) for c, n in counter.items() if df[c] == 1]
            pool = strong if strong else list(counter.items())
            pool.sort(key=lambda t: (-t[1], df[t[0]]))
            best, dfbest = pool[0]
        cell_results[define] = (cls, len(rvas), top, best, dfbest)
        if best is not None:
            log('cell %s (%s): %d methods, best 0x%X x%d (df=%d) (top5: %s)' %
                (define, cls, len(rvas), best, counter[best], dfbest,
                 ', '.join('0x%X:%d' % t for t in top)))
        else:
            log('cell %s (%s): NO candidates (%d methods)' % (define, cls, len(rvas)))

    # sanity: deltas old->new should cluster
    deltas = []
    for define in cell_results:
        best = cell_results[define][3]
        if best is not None and define in old_cells:
            deltas.append((define, best - old_cells[define]))
    med = sorted(d for _, d in deltas)[len(deltas) // 2] if deltas else 0
    log('cell delta median %+d; per-define: %s' %
        (med, ', '.join('%s:%+d' % (k, d) for k, d in deltas)))

    # --- MOVE_CLASS_REF code site ---
    mia_cell = cell_results.get('RR_NATIVE_MOVE_CLASS_REF', (None, 0, [], None, 0))[3]
    move_site = None
    move_hits = []
    if mia_cell is not None:
        with open(GAMEASM, 'rb') as f:
            blob_all = f.read()
        move_hits = scan_code_sites(sections, blob_all, text, mia_cell)
        if not move_hits:
            move_hits = scan_code_sites(sections, blob_all, il2cpp, mia_cell)
        old = old_cells.get('RR_NATIVE_MOVE_CLASS_REF', 0)
        if move_hits:
            move_site = min(move_hits, key=lambda s: abs(s - old))
        log('MOVE_CLASS_REF: cell 0x%X, %d code sites, picked %s' %
            (mia_cell, len(move_hits), hex(move_site) if move_site else '-'))

    # --- NULL_COST ---
    null_cands = scan_null_cost(sections, all_rvas, il2cpp)
    null_names = method_names_for(null_cands) if null_cands else {}
    old_null = old_cells.get('RR_NATIVE_NULL_COST', 0)

    def null_score(rva):
        nm, cls = null_names.get(rva, ('?', '?'))
        score = 0
        low = (nm + ' ' + cls).lower()
        if 'b__' in nm or nm.startswith('<'):
            score += 4
        if '<>c' in cls or 'displayclass' in cls or '<>' in cls:
            score += 4
        if 'cost' in low:
            score += 6
        if 'loot' in low or 'reference' in low:
            score += 2
        return score

    null_ranked = sorted(null_cands, key=lambda r: (-null_score(r), abs(r - old_null)))
    null_pick = null_ranked[0] if null_ranked else None
    if null_pick is not None:
        nm, cls = null_names.get(null_pick, ('?', '?'))
        log('NULL_COST: %d candidates, picked 0x%X (%s::%s, score %d)' %
            (len(null_cands), null_pick, cls, nm, null_score(null_pick)))
    else:
        log('NULL_COST: no 33 C0 C3 method candidates')

    # --- assemble new native values ---
    newvals_native = {}
    for define in ('RR_NATIVE_MOVE_CLASS_REF', 'RR_NATIVE_REPLICATION_CLASS',
                   'RR_NATIVE_INVENTORY_SLOT_GET', 'RR_NATIVE_NULL_COST'):
        if define == 'RR_NATIVE_MOVE_CLASS_REF':
            if move_site is not None:
                newvals_native[define] = move_site
        elif define == 'RR_NATIVE_NULL_COST':
            if null_pick is not None:
                newvals_native[define] = null_pick
        else:
            top = cell_results.get(define, (None, 0, []))[2]
            if top:
                newvals_native[define] = top[0][0]

    # --- verified final values win over heuristics (rounds 10-13) ---
    sf_names = {e['name'] for e in m_entries}
    n_vsf = 0
    for name, (val, _ev) in list(VERIFIED_SF.items()) + list(VERIFIED_KEEP_OLD.items()):
        if name in sf_names:
            newvals_main[name] = val
            n_vsf += 1
    n_vnat = 0
    for define, (val, _ev) in VERIFIED_NATIVE.items():
        if newvals_native.get(define) != val:
            log('override %s: 0x%X -> 0x%X (verified)' % (
                define, newvals_native.get(define) or 0, val))
        newvals_native[define] = val
        n_vnat += 1
    log('verified values merged: %d RR_SF, %d RR_NATIVE' % (n_vsf, n_vnat))

    # --- header blocks ---
    blk_main = ('/* Rebased by tools/rebase_offsets.py from Steam build %s (old: %s).\n'
                ' * Source: rebase/dump.cs (Il2CppDumper Kyouzo fork, IL2CPP metadata v39,\n'
                ' * Windows x64). Matched by qualified Namespace.Class.Field comments.\n'
                ' * GameAssembly SHA-256: %s\n'
                ' * dump.cs SHA-256: %s\n'
                ' * Rebase date: %s */' %
                (STEAM_BUILD, OLD_BUILD, NEW_GA_SHA, dump_sha, REBASE_DATE))
    blk_sdk = blk_main
    blk_native = ('/* Rebased by tools/rebase_offsets.py; Steam build %s.\n'
                  ' * GameAssembly SHA-256: %s\n'
                  ' * Rebase date: %s */' % (STEAM_BUILD, NEW_GA_SHA, REBASE_DATE))

    # --- rewrite ---
    ch_main = rewrite_header(HDR_MAIN, m_lines, m_entries, newvals_main, blk_main)
    ch_sdk = rewrite_header(HDR_SDK, s_lines, s_entries, newvals_sdk, blk_sdk)
    ch_nat = rewrite_header(HDR_NATIVE, n_lines, n_entries, newvals_native, blk_native)
    log('headers rewritten: main=%d, sdk=%d, native=%d defines' %
        (len(ch_main), len(ch_sdk), len(ch_nat)))

    # --- report ---
    def table(rows):
        out = ['| Define | Vecchio | Nuovo | Stato |', '|---|---|---|---|']
        for r in rows:
            name, old = r[0], r[1]
            if len(r) > 3 and r[3] == 'changed':
                out.append('| %s | 0x%X | 0x%X | changed |' % (name, old, r[2]))
            elif len(r) > 3 and r[3] == 'unchanged':
                out.append('| %s | 0x%X | 0x%X | unchanged |' % (name, old, r[2]))
            elif len(r) > 3 and r[3] == 'kept-old':
                out.append('| %s | 0x%X | 0x%X | kept-old: %s |' % (
                    name, old, r[2], r[8] if len(r) > 8 else ''))
            else:
                st = r[3] if len(r) > 3 else '?'
                out.append('| %s | 0x%X | 0x%X (old kept) | %s |' % (name, old, old, st))
        return out

    rep = []
    rep.append('# Rebase report — Rob Run offsets\n')
    rep.append('- **Data:** Steam build %s (old %s), rebase date %s' % (STEAM_BUILD, OLD_BUILD, REBASE_DATE))
    rep.append('- **GameAssembly SHA-256:** `%s`' % NEW_GA_SHA)
    rep.append('- **dump.cs SHA-256:** `%s`' % dump_sha)
    rep.append('- **Tool:** `tools/rebase_offsets.py` (Il2CppDumper Kyouzo fork, metadata v39)\n')
    c1 = Counter(r[3] if len(r) > 3 else '?' for r in report['main'])
    c2 = Counter(r[3] if len(r) > 3 else '?' for r in report['sdk'])
    rep.append('## Counters\n')
    rep.append('| Header | defines | changed | unchanged | not found |')
    rep.append('|---|---|---|---|---|')
    rep.append('| robrun_offsets.h | %d | %d | %d | %d |' %
               (len(report['main']), c1['changed'], c1['unchanged'],
                c1['NOT FOUND'] + c1['no-comment']))
    rep.append('| robrun_sdk_offsets.h | %d | %d | %d | %d |' %
               (len(report['sdk']), c2['changed'], c2['unchanged'],
                c2['NOT FOUND'] + c2['no-comment']))
    rep.append('| rr_native_offsets.h | %d | recovered: %d |' % (len(n_entries), len(newvals_native)))
    rep.append('')
    rep.append('## Valori finali RR_SF_* / RR_NATIVE_* (rounds 10-13, verificati)\n')
    rep.append('Celle/celli risolti via types[] (voci Il2CppType da 16 byte; per CLASS/'
               'VALUETYPE il datapoint È l\'indice typeDefinitions con stride 82) e '
               'confermati contro script.json ScriptMetadata; verifica in-file in '
               '`rebase/_verify_out.txt`.\n')
    rep.append('| Define | Valore | Natura | Evidenza |')
    rep.append('|---|---|---|---|')
    for name, (val, ev) in sorted(list(VERIFIED_SF.items())
                                  + list(VERIFIED_KEEP_OLD.items())
                                  + list(VERIFIED_NATIVE.items())):
        nat = 'data cell' if name.startswith('RR_SF_') else 'nativo'
        rep.append('| %s | 0x%X | %s | %s |' % (name, val, nat, ev))
    rep.append('')
    rep.append('## robrun_offsets.h — RR_OFF_*\n')
    rep.extend(table(report['main']))
    rep.append('\n## robrun_sdk_offsets.h — RR_OFF_*\n')
    rep.extend(table(report['sdk']))
    rep.append('\n## RR_SF_* / RR_NATIVE_* — candidati euristici (storico, superseduti dai valori verificati)\n')
    rep.append('| Define | Classe | Metodi | Cella nuova | Riferimenti | df | Delta vs vecchia |')
    rep.append('|---|---|---|---|---|---|---|')
    for define in sorted(all_cell_defines):
        cls, nmeth, top, best, dfbest = cell_results.get(define, ('?', 0, [], None, 0))
        if define == 'RR_NATIVE_MOVE_CLASS_REF' and move_site is not None:
            rep.append('| %s | %s | %d | site 0x%X (cella 0x%X) | %d | %d | — |' %
                       (define, cls, nmeth, move_site, best or 0,
                        top[0][1] if top else 0, dfbest))
        elif define == 'RR_NATIVE_NULL_COST':
            rep.append('| %s | method RVA | — | %s | %d candidati | — | — |' %
                       (define, ('0x%X (%s::%s)' % (null_pick, null_names.get(null_pick, ('?', '?'))[1],
                          null_names.get(null_pick, ('?', '?'))[0])) if null_pick else 'non trovato',
                        len(null_cands)))
        elif best is not None:
            rep.append('| %s | %s | %d | 0x%X | %d | %d | %+d |' %
                       (define, cls, nmeth, best, top[0][1] if top else 0, dfbest,
                        best - old_cells.get(define, 0)))
        else:
            rep.append('| %s | %s | %d | **NON TROVATA** | — | — | — |' % (define, cls, nmeth))
    rep.append('\n### Candidati cella (top 5 per classe)\n')
    for define in sorted(cell_results):
        cls, nmeth, top, best, dfbest = cell_results[define]
        rep.append('- **%s** (%s, %d metodi): %s — scelta 0x%X (df=%d)' %
                   (define, cls, nmeth, ', '.join('0x%X ×%d' % t for t in top) or 'nessuno',
                    best or 0, dfbest))
    rep.append('\n### Candidati NULL_COST (33 C0 C3)\n')
    for rva in list(dict.fromkeys(null_ranked))[:20]:
        nm, cls = null_names.get(rva, ('?', '?'))
        rep.append('- 0x%X — `%s::%s` (score %d)' % (rva, cls, nm, null_score(rva)))
    if move_hits:
        rep.append('\n### Site `48 8B 0D` per MoveItemAction\n')
        for s in move_hits[:20]:
            rep.append('- RVA 0x%X' % s)
    nf_main = [r for r in report['main'] if len(r) > 3 and r[3] in ('NOT FOUND', 'no-comment')]
    nf_sdk = [r for r in report['sdk'] if len(r) > 3 and r[3] in ('NOT FOUND', 'no-comment')]
    if nf_main or nf_sdk:
        rep.append('\n## NOT FOUND (verifica manuale)\n')
        for r in nf_main + nf_sdk:
            rep.append('- **%s** (0x%X) qual: `%s`' % (r[0], r[1], r[4] if len(r) > 4 else '?'))
    kept = [r for r in report['main'] + report['sdk'] if len(r) > 3 and r[3] == 'kept-old']
    if kept:
        rep.append('\n## Valori tenuti (campo rimosso/rinominato upstream)\n')
        for r in kept:
            rep.append('- **%s** (0x%X): %s' % (r[0], r[1], r[8] if len(r) > 8 else ''))
    with open(REPORT, 'w', encoding='utf-8') as f:
        f.write('\n'.join(rep) + '\n')
    log('report written: %s' % REPORT)
    log('PHASE 2 done in %s' % (datetime.datetime.now() - t0))
    flush_log()
    return 0


if __name__ == '__main__':
    sys.exit(main())