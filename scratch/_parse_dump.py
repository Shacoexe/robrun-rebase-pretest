# -*- coding: utf-8 -*-
# Minidump parser (stdlib only) for the RobRunMapper --scan crash dump.
# Usage: run via run_python with path substituted, or:
#   python _parse_dump.py <dump.dmp>
import struct, sys, datetime

def parse(path):
    data = open(path, 'rb').read()
    print("== %s  size=%d ==" % (path, len(data)))
    sig = data[:4]
    version, nstreams, dir_rva = struct.unpack_from("<III", data, 4)
    checksum, ts = struct.unpack_from("<II", data, 0x10)
    print("sig=%s version=0x%X streams=%d dir_rva=0x%X ts=0x%X" % (sig, version, nstreams, dir_rva, ts))
    try:
        t = datetime.datetime(1601,1,1) + datetime.timedelta(microseconds=ts/10)
        print("dump time (header ts, UTC):", t)
    except Exception:
        pass

    # Kernel dump header extension: dump first 0x40 bytes as qwords (bugcheck area)
    print("\n-- header qwords --")
    for off in range(0x00, 0x40, 8):
        q = struct.unpack_from("<Q", data, off)[0]
        print("  0x%02X: 0x%016X" % (off, q))

    streams = {}
    print("\n-- stream directory --")
    for i in range(nstreams):
        stype, drva, dsize = struct.unpack_from("<III", data, dir_rva + i*12)
        streams.setdefault(stype, (drva, dsize))
        print("  type=%-3d rva=0x%-8X size=%d" % (stype, drva, dsize))

    # ExceptionStream (type 6): ThreadId, pad, ExceptionRecord
    if 6 in streams:
        rva, size = streams[6]
        thread_id, _pad = struct.unpack_from("<II", data, rva)
        exc_rec, exc_addr, nparams, _align = struct.unpack_from("<QQII", data, rva + 8)
        params = struct.unpack_from("<15Q", data, rva + 8 + 16 + 8)
        print("\n== ExceptionStream ==")
        print(" thread=%d exception_record=0x%X exception_address=0x%X nparams=%d"
              % (thread_id, exc_rec, exc_addr, nparams))
        names = {0:"NAME_NOT_FOUND",1:"GUARDED_WRITE",2:"WRITE",5:"EXEC",
                 8:"DEMAND_READ",10:"READ",14:"WRITE",16:"TRAP",
                 24:"DEMAND_WRITE",26:"WRITE",28:"DEMAND_EXECUTE",30:"EXECUTE",
                 32:"EXECUTE",34:"EXECUTE"}
        for i in range(min(nparams, 15)):
            print("  Arg[%d] = 0x%016X" % (i, params[i]))
        if exc_addr:
            print(" ExceptionAddress = 0x%X" % exc_addr)
            print(" ExceptionRecord.ExceptionRecord = 0x%X" % exc_rec)

    # ThreadListStream (type 3)
    if 3 in streams:
        rva, size = streams[3]
        count = struct.unpack_from("<I", data, rva)[0]
        print("\n== ThreadList: %d thread(s) ==" % count)
        off = rva + 4
        for i in range(min(count, 64)):
            tid, suspend, prio, affinity, wow = struct.unpack_from("<IIIIQ", data, off)
            start = struct.unpack_from("<Q", data, off + 24)[0] if False else 0
            # MINIDUMP_THREAD: ThreadId(4) SuspendCount(4) Priority(4) Reserved(4)
            # Teb(8) Stack{Start(8) Bottom(8) Size(4)} StackRev(8) Backing(8) ContextDesc(8)
            teb = struct.unpack_from("<Q", data, off + 16)[0]
            stack_start, stack_bottom, stack_size = struct.unpack_from("<QQI", data, off + 24)
            back = struct.unpack_from("<Q", data, off + 52)[0]
            if i < 12 or back:
                print("  tid=%-6d stack=0x%012X..0x%012X size=0x%X backing=0x%X"
                      % (tid, stack_start, stack_bottom, stack_size, back))
            off += 48

    # ModuleListStream (type 4)
    if 4 in streams:
        rva, size = streams[4]
        count = struct.unpack_from("<I", data, rva)[0]
        print("\n== ModuleList: %d module(s) ==" % count)
        off = rva + 4
        mods = []
        for i in range(count):
            base, imgsize, chk, tds, name_rva = struct.unpack_from("<QIIII", data, off)
            # MINIDUMP_MODULE = 108 bytes
            mods.append((base, imgsize, name_rva))
            off += 108
        def mod_name(name_rva):
            ln = struct.unpack_from("<I", data, name_rva)[0]
            return data[name_rva+4:name_rva+4+ln].decode('utf-16-le', 'replace')
        mods.sort(key=lambda m: m[0])
        for base, imgsize, name_rva in mods:
            print("  0x%012X  size=0x%-8X  %s" % (base, imgsize, mod_name(name_rva)))

if __name__ == '__main__':
    parse(sys.argv[1])