# Consumer audit — RR_SF_* / RR_NATIVE_* / RR_OFF kept-old vs src/client

Data: 2026-12-23 · Audit statico pre-test (Task A handoff 23/12)
Metodo: lettura dei consumer in `src\client` + riverifica indipendente dei byte
pattern contro `rebase\GameAssembly.dll` (script `rebase\_audit_verify.py`,
output `rebase\_audit_verify_out.txt`), cross-riferimento `rebase\_verify_out.txt`
(rounds 10-13) e `rebase\rebase_report.md`.

Esiti: **OK** = consumer soddisfatto · **OK (nota)** = funziona, imprecisione
solo documentale · **DEGRADA** = degradazione dichiarata e confermata ·
**MORTO** = zero consumer.

---

## 1. RR_NATIVE_* (rr_native_offsets.h)

### RR_NATIVE_MOVE_CLASS_REF = 0x937450 — OK
- **Natura attesa dal consumer:** code site, legge 7 byte, si aspetta
  `48 8B 0D` + disp RIP-relative, risolve la cella e verifica
  `rr_al_class(klass,"MoveItemAction")`.
- **Consumer:** `rr_game.c:4510-4511` in `armor_prepare_move()` (unico consumer
  repo-wide; il handoff ipotizzava rr_chain/rr_freecam/rr_silent, invece è il
  path auto-armor: il klass risolto finisce in `use->armor_class` per il command
  di move). `rr_chain.c` / `rr_freecam_*` / `rr_silent_*` NON leggono questo define.
- **Byte verificati:** `48 8b 0d 81 62 ba 06` → disp `0x6BA6281` → cella
  `0x74DD6D8`, qword `0x20023723` usage=1 → `Game.Battle.Inventory.MoveItemAction_TypeInfo`
  (_verify_out.txt §3).
- **Esito:** pattern esatto, cella MoveItemAction, gate `u_is`/`rr_al_class`
  identico alla natura dichiarata. **OK**

### RR_NATIVE_REPLICATION_CLASS = 0x74BD9B8 — OK
- **Natura attesa dal consumer:** data cell, qword read della cella →
  `Il2CppClass*` → `u_class_name == "ReplicationUtil"` → static field
  `minimum` (int64) usato per lo stato downed.
- **Consumer:** `rr_game.c:827` in `read_character_life()` (ESP/knockout state,
  non solo aim).
- **Byte verificati:** qword cella = `0x20026D0F` = token
  `Models.Replication.ReplicationUtil_TypeInfo` (_verify_out.txt §4).
- **Esito:** cella data conforme (non code). **OK**

### RR_NATIVE_INVENTORY_SLOT_GET = 0x3C7B930 — OK (nota)
- **Natura attesa dal consumer:** `armor_static(rva,name)` (`rr_game.c:4466`)
  legge una finestra di 160 B e cerca il PRIMO sito `48 8B` RIP-relative il cui
  target risolve a una classe col nome atteso; poi `rr_game.c:4542` la usa con
  nome `"InventorySlotDescription"` (sorgente vest per auto-armor) e consuma
  `rr_u64(sf)` come lista (`rr_al_list`, count ≤ 4096, entry ISD).
- **Byte verificati:** finestra 160 B → siti MOV strict (`48 8B`) a **+0x70** e
  **+0x88**, entrambi → cella ISD `0x7456698` (qword `0x20021299` =
  `InventorySlotDescription_TypeInfo`).
- **Nota documentale:** il sito **+0x12** contato in _verify_out.txt è un
  `48 8D` (LEA rcx,[rip+..] → stessa cella ISD), che lo scanner loose del verify
  include ma il consumer (`code[i]==0x48 && code[i+1]==0x8B`) **no**. Il primo
  hit del consumer è quindi +0x70 invece di +0x12 — stessa cella, stesso
  `rr_al_class` gate, comportamento identico. Il commento in
  `rr_native_offsets.h` ("loaded at site +0x12") è impreciso di grado ma
  innocuo (header NON toccato: idempotenza rebase > cosine).
- **Esito:** finestra contiene la cella ISD, consumer la raggiunge. **OK (nota)**

### RR_NATIVE_NULL_COST = 0x741930 — OK
- **Natura attesa dal consumer:** `rr_al_cost_is_free()` (`rr_autoloot_read.h:92-97`):
  delegate `Func`1`, `rr_u64(func+0x10) == module+RVA` E corpo `33 C0 C3`
  (doppia verifica identità + body).
- **Byte verificati:** `33 c0 c3` esatti.
- **Nota:** commento stantio "Build 26726105 uses the shared null-return
  delegate" — il valore è stato riverificato sulla build nuova; il consumer si
  auto-guarda comunque (body check). **OK**

---

## 2. RR_SF_* (robrun_offsets.h) — contratto rr_al_static

`rr_al_static(module, hint, name)` (`rr_autoloot_read.h:13`): qword read a
`module+hint` → `Il2CppClass*`, gate `u_class_name(klass,name)`, ritorna
`klass+U_CLASS_STATIC`. Il nome passato nel codice DEVE corrispondere alla
classe della cella.

| Define | Cella | Consumer (file:riga) | Nome nel consumer | Token cella | Esito |
|---|---|---|---|---|---|
| RR_SF_INVENTORYSLOT 0x7456240 | InventorySlot_TypeInfo | rr_autoloot_read.h:42 (`rr_al_inventory`) | "InventorySlot" | 0x2002128B ✓ | **OK** |
| RR_SF_GAMEMODELS 0x74B8118 | GameModels_TypeInfo | rr_autoloot_read.h:48 + rr_skin_runtime.h:56 (`skin_load_descriptors`) | "GameModels" (entrambi) | 0x2001EB7D ✓ | **OK** |
| RR_SF_USEENTITYCOMMANDDESCRIPTION 0x74A22E8 | UseEntityCommandDescription_TypeInfo | rr_autoloot_read.h:78 (`rr_al_commands`) | "UseEntityCommandDescription" | 0x2002A929 ✓ | **OK** |
| RR_SF_BATTLECAMERAMODEL 0x7458440 | BattleCameraModel_TypeInfo | **nessuno** (solo define) | — | 0x2001925B ✓ | **MORTO** |
| RR_SF_BATTLECHARACTERMODEL 0x745BBF0 | BattleCharacterModel_TypeInfo | **nessuno** (solo define) | — | 0x20019309 ✓ | **MORTO** |
| RR_SF_WORLDENTITIESMODEL 0x74DAAE8 | WorldEntitiesModel_TypeInfo | **nessuno** (solo define) | — | 0x2002B779 ✓ | **MORTO** |
| RR_SF_WORLDMODEL 0x8206828 (kept-old) | nessuna cella nel bin nuovo | **nessuno** (solo define) | — | RVA fuori da tutte le section (file 0x0-0x7F1FC00) | **MORTO** |

Note:
- I 3 consumer live consumano i static fields in modo self-guarded
  (shift/mask con range check per InventorySlot; `u_is(refs,"References")` per
  GameModels; `u_is(start/stop,"UseEntityCommandDescription")` per UECD) →
  una cella sbagliata darebbe `sf==0` e bail, non letture spurie.
- I 4 define morti: le celle (dove esistono) sono comunque corrette per token;
  nessun rischio runtime finché restano senza consumer. RR_SF_WORLDMODEL è
  l'unico con valore stale (vecchio build) ma zero reference repo-wide.
- **Esito:** 3/3 live conformi, 4/4 morti innocui. **OK**

---

## 3. RR_OFF kept-old (robrun_sdk_offsets.h)

### RR_OFF_FC_BRAIN_ACTIVE = 0xA0 — DEGRADA (confermata, self-gating)
- **Consumer:** `rr_game.c:2872` e `:2891` in `game_freecam_source()`:
  `out->model=rr_u64(brain+0xA0)`, gate `u_is` ∈ {MixingCamera,
  CinemachineMixingCamera, CinemachineVirtualCamera, CinemachineBlendListCamera}
  + re-check finale `rr_u64(brain+0xA0)==out->model`.
- **Degrado:** `mActiveCameraPreviousFrame` rimosso da CinemachineBrain → a 0xA0
  c'è con ogni probabilità altro campo/padding; se il qword non è una delle 4
  classi camera il source ritorna 0 → **freecam si disabilita da solo**
  (nessuna lettura spuria usata). L'unica via di recupero è che il campo al
  nuovo offset 0xA0 capiti su un camera pointer (improbabile ma non dannoso).
- **Esito:** degradazione dichiarata nel report = degrado reale nei consumer. **DEGRADA** (atteso: freecam source offline finché non si trova il nuovo offset — non blocca Fase 1/2, è superficie Fase 4)

### RR_OFF_FC_BLEND_STATE = 0xE0 — MORTO
- **Consumer:** nessuno (grep repo: solo il define; `CinemachineBlendListCamera`
  compare solo come nome in `u_is` a rr_game.c:2874, non come offset). **MORTO** ✓

### RR_OFF_VOICE_HIDE_ID = 0x64 — DEGRADA (confermata)
- **Consumer:** `rr_hiding.h:128,138` in `rr_hide_voice_read()`: `rr_read(p+0x64,
  &hide,4)`, gate `hide>=-1`, double-read di stabilità (`again!=hide` → bail).
- **Degrado:** il campo `<HideObjectEntityId>k__BackingField` è rimosso (campi
  terminano a 0x60) → si leggono 4 byte di padding adiacente dentro l'allocazione
  GC (overread 4 B, nessun fault realistico). Il valore sarà 0/padding:
  `voice_known` resta coerente (doppio read stabile) ma il mapping
  participant→hide-object perde significato. **DEGRADA** (cosmetico: feature
  voice-hide mostra hide-id falsi/0, niente crash, niente write)

### RR_OFF_SLOT_NICKNAME = 0x30 — OK (cambio semantico)
- **Consumer:** `rr_hiding.h:100`: `u64(data+0x30)` → `u_string(value+0x18)` →
  `item->name` (roster hide-slots).
- **Contratto:** `Nickname` → `ClanTag`: stesso offset 0x30, stesso contratto
  `IPrimitiveData<string>` → funziona. Semantica: il "nome" nel roster è ora il
  clan tag; se vuoto `u_string` fallisce e `name` resta `""` (gestito). **OK**

---

## 4. RR_OFF invariati (222/222)

Report: 222/222 match, 0 not-found; tutte le voci "unchanged" hanno valore
identico vecchio/nuovo → nessun consumer può aver cambiato aspettativa.
Nessun action item.

---

## Verdetto complessivo

| Gruppo | Define | Esiti |
|---|---|---|
| RR_NATIVE_* | 4 | 3 OK + 1 OK (nota commento +0x12/+0x70) |
| RR_SF_* live | 3 | 3 OK (nome consumer = classe cella) |
| RR_SF_* morti | 4 | 4 MORTO (nessun rischio runtime) |
| kept-old sdk | 4 | 1 DEGRADA self-gated (freecam), 1 DEGRADA cosmetico (voice), 1 MORTO, 1 OK semantico |

**Nessun mismatch consumer/header.** Due note cosmetiche (commento ISD site,
commento build stantia NULL_COST) documentate qui, header NON modificati.
Superficie Fase 2 (solo-read lobby): tutti i consumer live sono read-only con
gate `u_is`/`rr_al_class` → una cella sbagliata si manifesta come feature
disabilitata, non come lettura spuria.

Riverifica byte: `rebase\_audit_verify.py` → `rebase\_audit_verify_out.txt`
(tutti OK; decode cella: qword == token ScriptMetadata, usage=bit29,
typeIdx=(v>>1)&0x1FFFFFF).