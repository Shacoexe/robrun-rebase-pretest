# Hardening notes — SMX payload: protect RX al posto di RWX (proposta, NON implementata)

**Stato: solo proposta scritta** (task E della sessione pre-test 23/12/2026).
Nessuna modifica al codice. Da valutare DOPO la Fase 2, con il repo fermo.

## Contesto

Superfici EAC/anti-cheat rilevate (da `rebase\live_test_plan.md`):

| Superficie | Rischio |
|---|---|
| RWX + hook nel processo di gioco | **ALTO** |
| Process unlink (hide) | ALTO (ora disattivato: REBASE_PHASE2) |
| BYOVD `\\.\BiosToolCommonDriver` | MEDIO |
| SMX manual-map payload | BASSO |

Il payload SMX (sezione `RobRunDriver.sys` mappata dal mapper) e le allocazioni
remote del client sono la parte "BASSO" del profilo: tenerla il più pulita possibile
vale più di qualunque altro affinamento, perché è ciò che resta residente 24/7 nel
processo protetto.

## Stato attuale nel codice (dove nasce RWX)

- `src\driver\smx_drv.c:242` — `AllocateInTarget()` valida già tre protect:
  `PAGE_READWRITE`, `PAGE_EXECUTE_READ`, **`PAGE_EXECUTE_READWRITE`**. Il canale
  ACCETTA dunque già l'RX: la whitelist lato driver non va toccata per questa proposta.
- `src\mapper\workspace\framework\mapper\mapper.cxx:209` — il mapper fa
  `mm_set_page_protection(sec_addr, sec_size, prot)` sulle sezioni dopo il copy:
  è il punto naturale dove scegliere la protect finale della sezione payload.
- `src\driver\smx_drv.c:692` - `SMX_OP_REGION` riemette `mbi.Protect`, quindi una
  protect RX è anche **osservabile** (dal client e da un eventuale region-walk di
  scansione): va scelta bene, non solo per "fare meno brutto".

## Proposta

**Dopo la fase di write/mapping, commutare la protect della sezione (e delle
allocazioni remote di lavoro) da `PAGE_EXECUTE_READWRITE` a `PAGE_EXECUTE_READ`;
riaprire W solo per la finestra di patch.**

1. **Mapper (`kernel_mapper.cxx` / framework):** dopo il copy delle sezioni e la
   risoluzione relocation/import, chiamare `mm_set_page_protection(payload_base,
   payload_size, PAGE_EXECUTE_READ)` invece di lasciare RWX. Il mapper già possiede
   la primitiva (driver.cxx:616, pattern `PAGELK` → `MmSetPageProtection` con KFC).
2. **Finestra di write controllata:** se serve scrivere nel payload (self-patch,
   update channel), sequenza `RX → RWX → write → RX` in un'unica op del driver
   (nuovo `SMX_OP_PROTECT` con protect in `chan.address`, oppure estendere
   `SMX_OP_PROTECT` esistente), invece di tenere RWX permanente.
3. **Allocazioni remote client (`rr_mem.c` / `rr_drv_alloc_remote`):** dove oggi si
   passa `PAGE_EXECUTE_READWRITE`, usare `PAGE_EXECUTE_READ` per buffer di shellcode
  / trampoline e `PAGE_READWRITE` per dati puri; la whitelist del driver le accetta
   già entrambe.

## Beneficio

- **Meno regions RWX nel processo** → un region-walk EAC (o scansione memoria per
  entropia/protect) vede `EXECUTE_READ` su memoria mappata dal driver: firma molto
  più debole di "commit RWX anonimo/section-image sconosciuta".
- WORM: il payload non ha più bisogno di scriversi da sé → meno self-modifica
  osservabile, meno COW/paging strano.
- Coerenza con la filosofia già presente: il driver già distingue NONE/READ/WRITE/
  BASE/PEB/REGION/BATCH/HIDE/ALLOC/CONTEXT; aggiungere la semantica "write only
  through the driver, execute-read at rest" è naturale.

## Rischi / cose da verificare PRIMA di implementare

| Rischio | Mitigazione |
|---|---|
| Write su pagina RX → access violation nel kernel | La finestra RX→RWX deve essere atomica rispetto all'uso: mai flip per pagine parzialmente in uso (allineare ai confini di sezione, non di pagina) |
| Il codice payload scrive nel proprio .data a runtime (canale, counters) | Audit del payload: se il channel-block è in .data, separare **section data RX (code) / RW (canale)** in due protezioni distinte — il canale è già una sezione dedicata in `Global\`, può avere protect propria |
| `SMX_OP_REGION` espone la protect → firma diversa ma anche più leggibile per un analyser | Neutro/positivo; documentare il valore atteso nei test |
| KFC/KVPT anti-tamper sul flip | Il flip usa la stessa `mm_set_page_protection` già usata dal mapper → stessa superficie, nessun nuovo pattern |
| Regressione funzionale | Test: map → probe (`smx_probe.py` BASE/PEB/READ) → client attach in lobby (Fase 1/2 della checklist) con protect RX; poi solo la finestra di patch |

## Piano di test (quando si implementa)

1. Build mapper con flip RX post-mapping.
2. Reboot → `bin\RobRunMapper.exe --auto` → `python tools\smx_probe.py` (deve restare
   tutto OK: la protect non deve disturbare READ/BASE).
3. `dir`/region-walk del payload (con `--read` o tool proprio) → confermare
   `EXECUTE_READ` e nessun RWX residuo sul payload.
4. Fase 2 completa della checklist (lobby read-only) prima di riattivare hide.

## Riferimenti

- `src\driver\smx_drv.c:239-264` (AllocateInTarget, whitelist protect), `:692` (REGION)
- `src\mapper\workspace\framework\mapper\mapper.cxx:209` (mm_set_page_protection sulle sezioni)
- `src\mapper\workspace\intel\driver\driver.cxx:616-656` (primitiva + pattern PAGELK)
- `src\client\rr_mem.c:187-191` (rr_drv_alloc_remote, protect via canale)
- `rebase\live_test_plan.md` (tabella superfici anti-ban)