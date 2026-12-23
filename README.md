# robrun-rebase-pretest

**Rob Run — IL2CPP offset rebase (build 27598886) + sessione pre-test Fase 1/2**

Repository di documentazione ed evidenze della sessione offline del **23/12/2026**:
rebase degli offset su `GameAssembly.dll` del nuovo build, audit statico dei
consumatori, build di test con process-hide disattivato, checklist operativa per il
test live read-only in lobby, e proposal di hardening sul canale SMX.

Companion di [`robrun-external-reader`](https://github.com/Shacoexe/robrun-external-reader).

> Stato repo: **privato** — documentazione/strumenti, nessun binario del client.

---

## Numeri chiave

| Cosa | Valore |
|---|---|
| GameAssembly.dll | SHA-256 `ba1f6c3e…` · 133.299.200 B |
| dump.cs | SHA-256 `8d740ac6…` · 74.389.985 B |
| RR_OFF_* | 49 + 173 define · **222/222 match** sul PE nuovo · 4 kept-old (sdk) |
| RR_SF_* (classi) | 7 define · 6 celle vive verificate byte-per-byte · 4 morti |
| RR_NATIVE_* | 4 (MOVE_CLASS_REF, REPLICATION_CLASS, INVENTORY_SLOT_GET, NULL_COST) |
| Audit consumatori | **nessun mismatch** — ogni valore consumato dal code atteso |
| Idempotenza rebase | **PASS** — rerun `rebase_offsets.py` → header byte-identici (`fc /N` 3/3) |
| Build test | `RobRun.exe` 21.839.872 B, 23/12/2026 14:13, `rr_hide_my_process()` commentato (`REBASE_PHASE2`) |

---

## Struttura

```
├── docs/                       Documentazione principale
│   ├── consumer_audit.md       Task A — audit statico consumatori RR_SF/RR_NATIVE/kept-old
│   ├── phase12_checklist.md    Task D — checklist operativa test live Fase 1+2
│   ├── rebase_report.md        Report completo del rebase (valori, override, kept-old)
│   ├── live_test_plan.md       Protocollo Fasi 0-5 + superficie anti-ban
│   ├── scratch_manifest.md     Task E — inventario rebase\, spostamenti, esito idempotenza
│   └── hardening_notes.md      Task E — proposta SMX payload protect RX (non implementata)
├── audit/                      Evidenze byte sul PE
│   ├── _verify_headers.py      Script verifica round 10-13
│   ├── _verify_out.txt         Output: celle SF, MOVE, Replication, ISD, NULL_COST
│   ├── _audit_verify.py        Ri-verifica PE indipendente (task A)
│   └── _audit_verify_out.txt   Output: tutti i verdetto OK
├── headers/                    Snapshot header client
│   ├── pre_rebase/             3 header originali (build vecchio)
│   └── post_rebase/            3 header rebasati (build 27598886) — baseline idempotenza
├── build/                      Log e patch di build
│   ├── build_log.txt           Build hide-patched 23/12 14:13 (MSBuild v145)
│   ├── build_log_prehide.txt   Log build precedente (08:22)
│   └── hide_patch/             README restore + main.c.orig pre-patch
├── logs/
│   └── agent_log.txt           Log append-only della sessione (ground-truth: round, override, rerun)
├── tools/                      Strumenti
│   ├── rebase_offsets.py       Rebase offset da dump.cs + GameAssembly.dll (idempotente)
│   ├── smx_probe.py            Probe canale SMX (token Xorshift/BootId, op BASE/PEB/READ)
│   └── gh_publish/             Script usati per pubblicare questa repo (credential fill, create, stage, push)
└── scratch/                    Ricerca web + probe usa-e-getta (vedi scratch_manifest.md)
```

---

## Riassunto sessione 23/12/2026

| Task | Esito |
|---|---|
| **A** Audit consumatori | Ogni `RR_SF_*`/`RR_NATIVE_*` confrontato col consumatore reale (contratto `rr_al_static` 7-byte, `armor_static` finestra 160 B, celle qword). 3 RR_SF vivi OK, 4 morti (zero consumatori), kept-old: 1 degradazione self-gated (FC_BRAIN_ACTIVE), 1 cosmetica (VOICE_HIDE_ID), 1 contratto identico (SLOT_NICKNAME→ClanTag), 1 morta (FC_BLEND_STATE). **Nessun mismatch.** |
| **B** Build hide-patched | `(void)rr_hide_my_process();` commentato in `main.c:1153` con marker `REBASE_PHASE2`; rebuild Release x64 pulito; restore documentato in `build/hide_patch/`. |
| **C** Config al boot | Boot = `RobRun.cfg` nella dir dell'exe → assente → default `BR_SETTINGS`: ESP ON, **tutti gli hook/write a 0**. Profili RRProfiles lazy (solo UI). `bin\assets` vuoto. Fase 2 pronta senza toccare il cfg. |
| **D** Checklist Fase 1/2 | 12 passi: pre-flight → reboot → mapper (`--status`/`--auto`) → `smx_probe` → lobby → attach → telemetria → criteri di stop. |
| **E** Igiene + idempotenza + hardening | 20 file scratch in `scratch/` (nulla cancellato); rerun `rebase_offsets.py` → header byte-identici; proposta protect RX in `hardening_notes.md`. |

## Quick-start test live (dalla checklist completa)

```bat
:: 0. Reboot, poi CMD amministratore nella root del repo
bin\RobRunMapper.exe --status        :: report read-only pre-map
bin\RobRunMapper.exe --auto          :: map payload (idempotente)
bin\RobRunMapper.exe --status        :: riverifica: payload residente

:: 1. Probe canale SMX (admin)
python tools\smx_probe.py            :: attendere 3x [OK] + probe done

:: 2. Steam -> ROB RUN -> lobby, poi:
bin\RobRun.exe                       :: auto-attach su "ROB RUN.exe", ESP read-only

:: 3. Guardare roster/ESP + telem_targets / telem_game_pid / g_status
::    Criteri stop: crash/lock, kick EAC, roster vuoto -> documentare, reboot
```

---

## Note

- **Nomi file preservati** dagli originali in `rebase\` (prefisso `_` incluso) per
  tracciabilità: la tabella di corrispondenza è in `docs/scratch_manifest.md`.
- **Idempotenza**: `tools/rebase_offsets.py` è deterministico sui valori verificati
  (override table `VERIFIED_*`); il rerun del 23/12 ha prodotto header byte-identici.
- **Hide patch**: ripristino = decommentare `main.c:1156` + rebuild (o ricopiare
  `build/hide_patch/main.c.orig`); dettagli in `build/hide_patch/README.md`.
- Reboot obbligatorio tra sessioni live (payload SMX + token BootId).