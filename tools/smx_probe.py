#!/usr/bin/env python3
"""smx_probe.py - standalone SMX channel probe (no game needed).

Verifies the mapped SMX driver end-to-end BEFORE launching the game:
  1. reads BootId from registry (same as client/driver)
  2. computes the section/event names (same Xorshift as SmxToken)
  3. opens Global\\<token> section + request/reply events
  4. issues SMX_OP_BASE against the CURRENT pid and checks the image base
  5. optionally SMX_OP_READ of the DOS header (expect 'MZ')

Run as admin, with RobRunMapper having mapped the driver. Wire layout must
stay byte-compatible with src/client/rr_mem.c and src/driver/smx.h.

Usage:  python smx_probe.py [--pid N] [--read N]
"""
import ctypes, ctypes.wintypes as wt, sys, winreg

SMX_MAX_TRANSFER = 0x10000
SMX_BATCH_MAX    = 64
SMX_CHANNEL_SIZE = 0x11000
SMX_NAME_SALT    = 0x8F2A9C4B

OP = {"NONE":0, "READ":1, "WRITE":2, "BASE":3, "PEB":4, "REGION":5,
      "BATCH":6, "HIDE":7, "ALLOC":8, "CONTEXT":9}

class Channel(ctypes.LittleEndianStructure):
    _pack_ = 1
    _fields_ = [
        ("state",   wt.LONG),
        ("op",      wt.LONG),
        ("status",  wt.LONG),
        ("pid",     wt.UINT),
        ("size",    wt.UINT),
        ("count",   wt.UINT),
        ("total",   wt.UINT),
        ("address", ctypes.c_ulonglong),
        ("aux",     ctypes.c_ulonglong),
        ("result",  ctypes.c_ulonglong),
        ("items",   ctypes.c_ubyte * (SMX_BATCH_MAX * 24)),
        ("data",    ctypes.c_ubyte * SMX_MAX_TRANSFER),
        ("flags",   ctypes.c_ubyte * SMX_BATCH_MAX),
    ]

def xorshift(key):
    key &= 0xFFFFFFFF
    key ^= (key << 13) & 0xFFFFFFFF
    key ^= key >> 17
    key ^= (key << 5) & 0xFFFFFFFF
    return key & 0xFFFFFFFF

def token_of(boot_id):
    key = xorshift(boot_id ^ SMX_NAME_SALT)
    return key if key else 0xA5A5A5A5

def read_boot_id():
    k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
        r"SYSTEM\CurrentControlSet\Control\Session Manager"
        r"\Memory Management\PrefetchParameters")
    v, _ = winreg.QueryValueEx(k, "BootId")
    winreg.CloseKey(k)
    return v & 0xFFFFFFFF

def main():
    target_pid = 0
    read_n = 0
    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--pid":   target_pid = int(args[i+1], 0); i += 2
        elif args[i] == "--read": read_n = int(args[i+1], 0);     i += 2
        else: i += 1

    boot_id = read_boot_id()
    tok = token_of(boot_id)
    print(f"BootId=0x{boot_id:08X} token=0x{tok:08X}")

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    names = {
        "section": f"Global\\{tok:08X}",
        "request": f"Global\\{tok ^ 0x5A5A5A5A:08X}",
        "reply":   f"Global\\{tok ^ 0xA5A5A5A5:08X}",
    }
    for kind, name in names.items():
        print(f"  open {kind:8s} {name}")

    sec = kernel32.CreateFileMappingW(None, None, 0x1F0001, 0, 0, names["section"])
    if not sec or sec == -1:
        # CreateFileMapping on existing: use OpenFileMapping
        pass
    sec = kernel32.OpenFileMappingW(0x1F0001, False, names["section"])
    if not sec:
        sys.exit(f"[-] section open failed (err={ctypes.get_last_error()}) - driver mapped?")
    view = kernel32.MapViewOfFile(sec, 0x1F0001, 0, 0, SMX_CHANNEL_SIZE)
    if not view:
        sys.exit(f"[-] MapViewOfFile failed (err={ctypes.get_last_error()})")
    chan = ctypes.cast(view, ctypes.POINTER(Channel)).contents

    ev = {}
    for kind in ("request", "reply"):
        h = kernel32.OpenEventW(0x1F0001, False, names[kind])
        if not h:
            sys.exit(f"[-] {kind} open failed (err={ctypes.get_last_error()})")
        ev[kind] = h
    print("[+] channel open OK")

    def rpc(op, pid=None, address=0, size=0, aux=0):
        chan.op = op
        chan.status = 0
        chan.pid = pid if pid is not None else target_pid
        chan.address = address
        chan.size = size
        chan.count = 0
        chan.total = 0
        chan.aux = aux
        chan.result = 0
        ctypes.windll.kernel32.InterlockedExchange(ctypes.byref(chan.state), 1)
        kernel32.SetEvent(ev["request"])
        w = kernel32.WaitForSingleObject(ev["reply"], 3000)
        st = -1
        if w == 0 and chan.state == 2:
            st = chan.status
        ctypes.windll.kernel32.InterlockedExchange(ctypes.byref(chan.state), 0)
        return st

    if not target_pid:
        target_pid = __import__("os").getpid()
    print(f"[*] probe pid={target_pid}")

    # 1) BASE
    st = rpc(OP["BASE"])
    print(f"[{ 'OK' if st == 0 else '!!'}] SMX_OP_BASE status={st} image_base=0x{chan.result:X}")
    if st != 0 or not chan.result:
        sys.exit("[-] BASE failed - channel or pid wrong")

    # 2) PEB
    st = rpc(OP["PEB"])
    print(f"[{'OK' if st == 0 else '!!'}] SMX_OP_PEB  status={st} peb=0x{chan.result:X}")

    # 3) READ MZ
    st = rpc(OP["READ"], address=chan.result, size=2)
    mz = bytes(chan.data[:2])
    print(f"[{'OK' if st == 0 and mz == b'MZ' else '!!'}] SMX_OP_READ status={st} bytes={mz!r}")

    # 4) optional extra read
    if read_n:
        st = rpc(OP["READ"], address=read_n, size=64)
        print(f"[? ] SMX_OP_READ 0x{read_n:X} status={st} hex={bytes(chan.data[:32]).hex()}")

    print("[+] probe done")

if __name__ == "__main__":
    main()
