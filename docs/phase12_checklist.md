# Checklist Fase 1 + 2 — Rob Run rebase (23/12/2026, sera)

Sessione live **read-only**: driver SMX + ESP in sola lettura. `rr_hide_my_process()`
è già commentato (build hide-patched del 23/12/2026 14:13). Nessun dump rigenerato,
nessun header riscritto. Regola d'oro da `rebase\live_test_plan.md`: **il driver si
mappa PRIMA del gioco; reboot tra una sessione e l'altra; maicfg force-on**.

---

## 0. Pre-flight (offline, già fatto il 23/12 — solo da ricontrollare)

| # | Verifica | Stato atteso |
|---|---|---|
| 0.1 | `dir bin\RobRun.exe` | 21.839.872 B, data **23/12/2026 14:13** (build hide-patched; vedi `rebase\build_log.txt`) |
| 0.2 | `findstr /n "REBASE_PHASE2" src\client\main.c` | riga ~1153: `// (void)rr_hide_my_process(); // REBASE_PHASE2` (unlink disattivato) |
| 0.3 | `dir bin\RobRunDriver.sys` | presente accanto al mapper (il mapper lo legge dalla propria dir) |
| 0.4 | `dir bin\assets` | **vuoto/assente** → spawn/inject dormiente, nessun file caricato al boot |
| 0.5 | `dir bin\RobRun.cfg` e `dir bin\configs` | **assenti** (o `bin\RobRun.cfg` assente) → al boot valgono i soli default `BR_SETTINGS` |
| 0.6 | `dir "%USERPROFILE%\Desktop\RobRun.cfg"` | nessun cfg spurio sul Desktop |

**Config al boot (verificato nel codice, task C)** — `WinMain` → `br_get()` (default
`BR_SETTINGS` via INIT_ONCE) → `br_config_load()` = `RobRun.cfg` **nella dir dell'exe**;
se assente → `_wfopen` fallisce → restano i default. I profili RRProfiles
(`bin\configs\` + `state.ini`) sono **lazy, solo UI del menu**: nessun autoload al boot.
I default sono già lo stato desiderato:

- ESP/sola-lettura **ON**: `enabled=1`, box/skeleton/name/armor/distance/weapon/head/
  clan/police=1, `radar_on=1`, `camera_esp=1`, `alarm_esp=1`, `watermark=1`
- Hook/write **OFF**: `skin_enabled`, `freecam`, `auto_loot`, `instant_loot`,
  `auto_armor`, `cham_on`, `aa_on`, `mb_on`, `no_recoil`, `cargo_esp`, `streamproof` = tutti 0
- `menu_open=1` → il menu si apre all'avvio di RobRun.exe
- Nessun profilo force-on esistente, nessuna chiave `force*`

→ **Fase 2 pronta senza toccare il cfg.** ⚠️ Durante la sessione: se si apre il menu,
**non salvare un profilo "tutto ON"** prima del test (un `bin\RobRun.cfg` scritto con
hook attivi verrebbe ricaricato al boot successivo).

---

## 1. Fase 1 — Reboot + driver + probe (fuori dal gioco)

> Tutto qui si fa **prima** di avviare ROB RUN. CMD **amministratore** in
> `C:\Users\norum\Desktop\Rob run`.

1. **Reboot del PC.** (Il payload SMX e il BYOVD restano resident solo fino al reboot;
   il token del canale dipende dal BootId. Reboot obbligatorio: è il punto di partenza
   pulito della sessione.)
2. **Apri CMD amministratore** nella root del repo:
   ```
   cd /d "C:\Users\norum\Desktop\Rob run"
   ```
3. **(Opzionale, read-only) Report pre-map** — stato driver senza toccare nulla:
   ```
   bin\RobRunMapper.exe --status
   ```
   Atteso *prima* del map: driver vulnerabile BYOVD non ancora caricato / nessun payload.
   (Utile anche *dopo* per riverificare: deve dire che il payload è residente e
   "safe to start the game".)
4. **Map del driver (da admin):**
   ```
   bin\RobRunMapper.exe --auto
   ```
   - `--auto` = nessuna pausa `cin` (usalo sempre in questo test).
   - Il mapper carica prima il driver vulnerabile BYOVD (`\\.\BiosToolCommonDriver`),
     poi mappa `RobRunDriver.sys` **dalla sua directory** (`bin\`) come payload.
   - È **idempotente**: se il payload è già mappato, salta senza fare niente.
   - Il payload resta residente **fino al reboot successivo**.
5. **Riverifica stato:**
   ```
   bin\RobRunMapper.exe --status
   ```
   Criterio OK: report dice payload residente / "safe to start the game".
6. **Probe del canale SMX** (CMD/Python **admin**, dalla root):
   ```
   python tools\smx_probe.py
   ```
   Cosa deve succedere (protocollo: token Xorshift dal BootId di registro, salt
   0x8F2A9C4B; sezione+eventi in `Global\`; probe sul **proprio pid**):
   ```
   [+] channel open OK
   [*] probe pid=<N>
   [OK] SMX_OP_BASE status=0 image_base=0x...      ← image base del pid python
   [OK] SMX_OP_PEB  status=0 peb=0x...
   [OK] SMX_OP_READ status=0 bytes=b'MZ'           ← DOS header leggibile
   [+] probe done
   ```
   Variante con read extra su un indirizzo:
   ```
   python tools\smx_probe.py --read 0x140000000
   ```
7. **Criteri di stop Fase 1:**
   - `channel open failed` / nessun `OK` su BASE → canale o payload sbagliati:
     **non** partire col gioco; rifare `--status`, al massimo reboot + map + probe.
   - BASE OK ma `SMX_OP_READ` senza `MZ` → READ rotto: documentare e fermarsi
     (il probe è la prova che la lettura kernel funziona).
   - ⚠️ Qualsiasi problema qui si risolve **offline/lobby vuota, mai in raid**.

---

## 2. Fase 2 — Gioco in lobby, attach, ESP read-only

8. **Avvia il gioco da Steam** → `ROB RUN.exe` (EAC parte normale) → entra in
   **lobby / hub non-raid**. Niente matchmaking, niente all-in.
9. **Avvia RobRun.exe** (doppio click o da CMD admin, **dopo** che il gioco è in lobby —
   l'attach è al processo già esistente):
   ```
   "C:\Users\norum\Desktop\Rob run\bin\RobRun.exe"
   ```
   Comportamento atteso (`WinMain`, main.c): mutex `Local\RobRunSingleInstance` →
   `rr_attach("ROB RUN.exe")` (retry interno) → `rr_drv_open()` (canale SMX) →
   *(hide saltato: riga commentata REBASE_PHASE2)* → `br_get`/`br_config_load`
   (cfg assente → default) → `br_start_menu` → finestra `RobRunOverlay`, menu aperto.
   Errori da riconoscere:
   - *"ROB RUN is not running"* → gioco non avviato (o attach troppo presto):
     chiudere RobRun.exe, aspettare la lobby, riavviare.
   - *"kernel backend unavailable"* → canale SMX assente → tornare al punto 6.
10. **Cosa guardare (tutto read-only):**
    - **Roster/ESP**: box, name, armor, distance, weapon, head, clan/police su altri
      player in lobby → è la prova che la lettura il2cpp (`RR_OFF_*`/`RR_SF_*` rebasati)
      funziona su build 27598886.
    - **Camera/health**: `camera_esp`, vita letta correttamente sui player visti.
    - **Menu → telemetria** (i campi `telem_*` di `BR_Config`, vedi menu.cpp):
      `telem_targets` (target risolti), `telem_game_pid` (pid agganciato ≠ 0),
      `telem_cham_n`, `telem_los_state`, `telem_mb_state`,
      `telem_overlay_capture_error` / `telem_menu_capture_error` (devono restare
      assenti/zero).
    - **`g_status`** nella status bar: deve passare da *"starting - discovering
      world..."* a world risolta (nessun errore di cella/classa → conferma indiretta
      del `consumer_audit.md`: le 6 celle SF vive + MOVE_CLASS_REF + REPLICATION +
      ISD si comportano come atteso).
11. **Criteri di stop Fase 2:**
    - **Crash/lock del gioco o del PC** → uscire dal gioco; alla prossima sessione
      reboot + nota nel log (indizio: superficie RWX/hook o attach).
    - **Kick/error EAC** → stop immediato, uscire, **reboot**, documentare.
    - **Attach OK ma roster vuoto** → world-resolution non risolta: guardare
      `telem_targets`/`g_status`, documentare, stop (non è un problema di write:
      in Fase 2 non c'è nessuna write).
    - **Nessun write atteso**: `skin/freecam/auto_loot/instant_loot/auto_armor/
      cham/aa/mb/no_recoil/cargo_esp/streamproof` sono tutti a 0 nei default.
      Se qualcosa si accende da solo → fermarsi e confrontare il cfg caricato
      (`bin\RobRun.cfg` creato per sbaglio?) con la tabella 0.x.
12. **Chiusura sessione:** uscire da gioco + RobRun.exe. Il payload resta residente
    fino al reboot → **reboot obbligatorio prima della sessione successiva**
    (regola del plan: mai map/stato incerto tra sessioni).

---

## 3. Promemoria ripristino hide (dopo i test, non durante la Fase 2)

Ripristino di `(void)rr_hide_my_process();` quando si torna alla hide:
vedi `rebase\hide_patch\README.md` — Opzione A: decommentare la riga in
`src\client\main.c` + rebuild MSBuild Release x64; Opzione B: ricopiare
`rebase\hide_patch\main.c.orig` sopra `src\client\main.c` + rebuild.

## 4. Riferimenti rapidi

| Cosa | Dove |
|---|---|
| Protocollo Fasi 0-5 completo | `rebase\live_test_plan.md` |
| Valori rebasati verificati | `rebase\rebase_report.md` |
| Prove byte sul PE | `rebase\_verify_out.txt`, `rebase\_audit_verify_out.txt` |
| Audit consumatori (task A) | `rebase\consumer_audit.md` |
| Restore hide | `rebase\hide_patch\README.md` (+ `main.c.orig`) |
| Log build hide-patched | `rebase\build_log.txt` |
| Probe canale SMX | `tools\smx_probe.py` |
| Mapper CLI | `src\mapper\kernel_mapper.cxx` (76-190) |
| Default config / telemetria | `src\client\menu_bridge.h`, `src\client\menu.cpp` |