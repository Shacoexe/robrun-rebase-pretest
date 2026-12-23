# Manifest inventario `rebase\` + test idempotenza — 23/12/2026 14:2x

Task E della sessione pre-test. **Nulla cancellato**: 20 file scratch spostati in
`rebase\scratch\`, tutto il resto al suo posto. In fondo: esito del rerun
idempotente di `tools\rebase_offsets.py`.

---

## 1. Spostamenti effectuati (in `rebase\scratch\`, 20 file)

Ricerca web + probe/round usa-e-getta del morning del 23/12. Nessun deliverable li
riferisce per path (le evidenze citate da `consumer_audit.md` e dalla checklist sono
`_verify_out.txt`, `_audit_verify*`, `rebase_report.md`, `agent_log.txt` — tutti
lasciati in `rebase\`).

| File | Cosa |
|---|---|
| `gh_search.json`, `gh_forks.json`, `gh_kyouzo_rel.json` | risposte API GitHub (ricerca fork/reference per il dump) |
| `kyouzo.zip` | archive fork kyouzo (116 KB) |
| `steamdb.html` | pagina SteamDB del build 27598886 (9,9 KB) |
| `_explore.py`, `_explore_out.txt` | esplorazione iniziale PE/dump |
| `_probe_reg.py` + `_probe_reg_out.txt` | probe registro (round 1) |
| `_probe_reg2.py`, `_probe_reg3.py` + `_probe_reg3_out.txt`, `_probe_reg4.py` + `_probe_reg4_out.txt` | probe registro round 2-4 |
| `_probe_td.py` | probe thread-data |
| `_round10.py` + `_round10_out.txt`, `_round11.py`, `_round12.py` + `_round12_out.txt` | round di verifica celle/SF (evidenza consolidata finita in `_verify_out.txt`) |

Nota operativa: durante il travaso il wrapper dei comandi ha rotto i `move`
multi-sorgente; un `mkdir` ripetuto da dentro `rebase\` aveva creato
`rebase\rebase\scratch\`. Tutti i 20 file sono stati recuperati in `rebase\scratch\`
e la dir annidata vuota rimossa (verificato: `rebase\rebase` non contiene che la
directory `scratch` vuota prima del `rmdir`).

## 2. `rebase\` — resto dell'inventario (39 file + 6 subdir)

### Input del rebase (ground-truth, non toccare)
| File | Dimensione | Ruolo |
|---|---|---|
| `GameAssembly.dll` | 133.299.200 B | PE nuovo build; SHA `ba1f6c3e…` (verificato anche dal rerun) |
| `dump.cs` | 74.389.985 B | dump Il2CppDumper; SHA `8d740ac6…` |
| `global-metadata.dat` | 30.177.304 B | metadata di input al dumper |
| `script.json` | 230.837.561 B | output grezzo Il2CppDumper |
| `stringliteral.json` | 2.842.084 B | output Il2CppDumper |
| `il2cpp.h` | 117.237.613 B | header generato dal dumper |

### Backup / snapshot header
| Path | Ruolo |
|---|---|
| `backup_headers\` (3 header) | header **originali pre-rebase** (build vecchio) — il loop di backup dello script è `if not exists` → protetti dal rerun |
| `backup_headers_prerun\` (3 header) | snapshot degli header rebasati preso prima del rerun idempotenza (baseline) |

### Evidenze di verifica (citate dai deliverable)
| File | Ruolo |
|---|---|
| `_verify_out.txt` | prove byte round 10-13 (celle SF, MOVE, Replication, ISD, NULL_COST) |
| `_verify_headers.py` | script che le ha prodotte |
| `_audit_verify.py`, `_audit_verify_out.txt` | ri-verifica PE indipendente del task A (citableda `consumer_audit.md`) |

### Log / report / documenti
| File | Ruolo |
|---|---|
| `rebase_report.md` | report rigenerato dal rerun 14:24 (stessi valori; override verified ribbinati) |
| `agent_log.txt` | log append-only; ora include il blocco rerun del 14:24:45-50 |
| `build_log.txt` | log build hide-patched (23/12 14:13) |
| `build_log_prehide.txt` | log build precedente (08:22) preservato |
| `live_test_plan.md` | protocollo Fasi 0-5 |
| `phase12_checklist.md` | checklist operativa Fase 1+2 (task D) |
| `consumer_audit.md` | audit consumatori (task A) |
| `scratch_manifest.md` | questo file |
| `hardening_notes.md` | proposta hardening SMX_OP_PROTECT RW→RX (task E, solo scritta) |

### Toolchain dump (conservata, referenziata da `run_dump.bat`)
`run_dump.bat`, `dump_log.txt`, `dump_log_new.txt`, `dumper_build_log.txt`,
`spawn_result.txt`, subdir `DummyDll\`, `dumper_new\`, `Il2CppDumper-master\`.

### Subdir operative
`hide_patch\` (`README.md` + `main.c.orig` — restore hide Fase>2), `scratch\` (sopra).

## 3. Test idempotenza `tools\rebase_offsets.py` — ✅ PASS

| Step | Esito |
|---|---|
| Backup logic check (script 449-454) | `shutil.copy2` solo `if not os.path.exists(dst)` → `backup_headers\` (originali) sovrascritto mai |
| Baseline pre-rerun | `fc /N` header correnti vs `backup_headers_prerun\` → **identici** (3/3) |
| Rerun | `python tools\rebase_offsets.py` → exit 0, 5,45 s; SHA GameAssembly OK; RR_OFF: 0 changed / 218 unchanged / 0 not-found; override verified ribbinati: 7 RR_SF, 4 RR_NATIVE; header riscritti main=56, sdk=173, native=4 |
| Post-rerun | `fc /N` header correnti vs `backup_headers_prerun\` → **byte-identici (3/3)** |

Effetti collaterali del rerun (attesi, benigni): `agent_log.txt` accresciuto di un
blocco; `rebase_report.md` rigenerato con gli stessi valori.