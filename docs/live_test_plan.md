# Rob Run — Live Test Plan (post-rebase, anti-ban protocol)

Data: 2026-12-23 · Rebase verificato (rebase_report.md) · Build verde in bin\

## Superficie di detection (inventory, verificato dal codice)

### Lato EAC ( nel processo di gioco )
| # | Superficie | Dove | Rischio |
|---|---|---|---|
| 1 | RWX alloc nel gioco + shellcode gate blob | rr_freecam.c, rr_freecam_targets.c, rr_silent.c, rr_norecoil.c, rr_materials.c (`rr_drv_alloc_remote` PAGE_EXECUTE_READWRITE 0x2000/0x20000) | ALTO — EAC scansiona RWX anomale nel target |
| 2 | Hook su slot Il2Cpp (ptr slot → remote RWX) | stesso set: `rr_write(slot,&entry,8)` | ALTO — method pointer che punta fuori dai moduli del gioco |
| 3 | Data write diretti | rr_instant_loot.h (slot+0x80), rr_skin_data.h | MEDIO — EAC non scansiona data, ma server-side sì |
| 4 | Process-list unlink (ActiveProcessLinks) del CHEAT | main.c WinMain → rr_hide_my_process() UNCONDITIONAL | ALTO — EAC cross-check handle vs lista processi: PID sparito = flag |

### Lato kernel / mapper
| # | Superficie | Dettaglio | Rischio |
|---|---|---|---|
| 5 | BYOVD `\\.\BiosToolCommonDriver` | mapper: open device name pubblico (famiglia nota a EAC handle-monitoring); resident fino a reboot | MEDIO — mitigabile col timing (map PRIMA del gioco) |
| 6 | SMX driver manual-map | no device object, no DOS link, no registry, nomi sezione/eventi random per boot (bootId^salt), pool tag 'sFtN', invisibile in PsLoadedModuleList | BASSO |
| 7 | MAPPER_LOG | solo std::cout, nessun file su disco | ~NULL |
| 8 | Transport RPC | MmCopyVirtualMemory, section+event in \BaseNamedObjects, nome 8-hex | BASSO |

### Lato client / host
| # | Superficie | Dettaglio |
|---|---|---|
| 9 | RobRun.exe 21 MB su Desktop, config RobRun.cfg | nome generico, ok |
| 10 | Overlay D3D11+DComp layered/click-through/tool-window | finestra propria, no DXGI hook nel gioco |
| 11 | WH_KEYBOARD_LL hook + RawInput + SendInput mouse (aim) | LL hook da processo sconosciuto: EAC lo nota ma è ubiquitario nei cheat |
| 12 | Mutex Local\RobRunSingleInstance, window class RobRunOverlay | innocui |
| 13 | rr_spawn_and_inject_dll (LoadLibraryA remoto) | DORMANT: bin\assets vuoto, nessun chiamante in main.c |

**Gioco**: EAC-EOS installato (product 7bac88ee...), launch via start_protected_game.exe.

**Conclusione chiave**: il ban risk non dipende dagli offset (i read kernel sono il costo già pagato per ANY feature). Le variabili sono: (a) driver/mapper visibilità, (b) hide unlink, (c) RWX+hook, (d) comportamento server-side.

---

## Protocollo a gradini

### Fase 0 — Statica ✅ FATTA
SHA GameAssembly, verifica in-file valori, build verde. (rebase_report.md, _verify_out.txt)

### Fase 1 — Driver probe, ZERO gioco (rischio ~0)
1. **Reboot** (bootId nuovo, BYOVD resident azzerato, niente residui)
2. Avvia `bin\RobRunMapper.exe` (admin) → mappa SMX via BiosToolCommonDriver
3. `python tools\smx_probe.py` (admin) → verifica canale: SMX_OP_BASE sul proprio PID deve restituire l'image base. Nessun gioco, nessun EAC.
- ✅ se il probe fallisce → debug mapper/driver QUI, fuori da EAC.

### Fase 2 — Solo-read live (rischio basso: EAC on, zero write)
0. **Patch temporanea**: commentare `(void)rr_hide_my_process();` in main.c:1153 + rebuild MSBuild (1 min). Niente unlink in questa fase — è il singolo flag più "economico" per EAC.
1. Steam → gioco (EAC parte normale) → menu/lobby, NON in raid
2. RobRun.exe → attach → ESP on, tutto OFF
3. Verifica live: roster解析, posizioni, camera, health → valida i 222 RR_OFF + 7 RR_SF cells sul processo vivo (game_snapshot + rr_al_static name-check)
4. Esci. Se i dati resolvesono = rebase OK in vivo.

### Fase 3 — Data-write-only (rischio basso-medio)
In lobby: instant_loot (write slot+0x80), skin data. Niente hook, niente RWX.

### Fase 4 — Hook, uno per volta (rischio medio, ancora in lobby/training)
Ordine: freecam (F6) → norecoil → silent/mb. Ognuno: install + restore pulito (telem_stati). Osserva se il hook si reinstalla da solo a ogni scene change.
- Qui si validano i 4 RR_NATIVE_* (MOVE_CLASS_REF è letto dal consumer freecam/move).

### Fase 5 — Live raid, account alt
- Raid corti, feature gradualmente: ESP → freecam → loot → aim
- Watch server-side: rubberband, teleport detection, fire-rate
-材料/skins per ultimi (RWX 0x20000 il più grande)
- Re-enable hide (rr_hide_my_process) solo qui, o per sempre se decide che non serve (nome RobRun.exe generico + tool-window bastano)

---

## Regole igieniche
- Mappa il driver PRIMA del gioco (BYOVD touched solo pre-EAC; il client non tocca mai \\.\BiosToolCommonDriver)
- Un reboot tra sessioni di test (BYOVD resident + nome pubblico = fingerprint finché resident)
- Mai testare con il profilo cfg che accende tutto in load (il cfg force-freecam=0 già c'è, ok)
- Log EAC-side non visibile → l'unica telemetria è il proprio: g_status, telem_* nel menu, rr_stat_calls/bytes
- Se un hook crasha il gioco = restore path; se crasha a level-up/detection = alert EAC → stop immediato e reboot

## Hardening futuri (opzionali, non ora)
1. Hide: da unconditional a opt-in (config) — decide lui
2. RWX: alloc RW → write → flip RX (manca un op protect-change nel driver; si può aggiungere SMX_OP_PROTECT)
3. Slot hook: gli slot Il2Cpp puntano a memoria RWX fuori modulo — un domani gate indiretto via cella già usata dal gioco
