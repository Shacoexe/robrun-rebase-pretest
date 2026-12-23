# hide_patch — restore istruzioni (Fase 2 live test)

## Cosa è stato patchato (23/12/2026 ~14:13)

`src\client\main.c` riga ~1153 (WinWin, dopo `rr_drv_open()`):

```c
    /* REBASE_PHASE2: hide unlink temporarily disabled for the lobby read-only
       test (rebase\live_test_plan.md Fase 2). Restore = uncomment the line
       below and rebuild (see rebase\hide_patch\README.md). */
    // (void)rr_hide_my_process(); // REBASE_PHASE2
```

Motivo: `rr_hide_my_process()` è UNCONDITIONAL (unlink ActiveProcessLinks del
cheat) — il singolo flag "economico" per EAC (handle cross-check vs lista
processi). In Fase 2 (solo-read lobby) niente unlink. Riferimento:
`rebase\live_test_plan.md` superficie #4.

`rr_spawn.c` / `rr_spawn.h` NON toccati (definizione e prototipo intatti);
unico chiamante nel repo era main.c:1153.

## Backup

- `main.c.orig` — copia byte-esatta di main.c PRE-patch (52.700 B, 28/11 20:59).
- `rebase\build_log_prehide.txt` — log del build verde 23/12 08:22 (pre-patch).
- `rebase\build_log.txt` — log del build post-patch (verde, 0 warning).

## Restore (dopo i test, o per sempre)

Opzione A (preferita, il marker c'è apposta):

1. In `src\client\main.c` togliere il commento:
   ```c
   (void)rr_hide_my_process(); // REBASE_PHASE2
   ```
   (ed eventualmente rimuovere il blocco `/* REBASE_PHASE2 ... */`.)
2. Rebuild:
   ```bat
   cd /d "C:\Users\norum\Desktop\Rob run"
   "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\MSBuild\Current\Bin\MSBuild.exe" RobRun.vcxproj /m /nologo /verbosity:minimal /p:Configuration=Release /p:Platform=x64 /p:VcpkgEnabled=false /p:VcpkgApplocalDeps=false /p:PlatformToolset=v145
   ```
   (oppure `BUILD.bat -Target Client` + override toolset v145.)

Opzione B (ripristino completo dal backup):

```bat
copy /y rebase\hide_patch\main.c.orig src\client\main.c
```
+ stesso rebuild.

## Verifica build post-restore

- `bin\RobRun.exe` con timestamp nuovo
- log MSBuild termina con `RobRun.vcxproj -> ...\bin\RobRun.exe`, 0 error
- (facoltativo) grep `REBASE_PHASE2` in src\client\main.c → assente