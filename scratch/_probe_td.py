# -*- coding: ascii -*-
# Probe: correct stride/parse of the v39 typeDefinitions table.
import struct

MD = r"C:\Users\norum\Desktop\Rob run\rebase\global-metadata.dat"
md = open(MD, "rb").read()
stringOffset = 0x1149B4
stringSize = 0x51FD84
tdOff = 0x1667988
tdSize = 0x2B7288

def gs(x):
    if x >= stringSize: return b"<oob>"
    p = stringOffset + x
    e = md.find(b"\x00", p)
    if e < 0 or e - p > 200: return b"<bad>"
    return md[p:e]

print("first strings at blob 0..64:")
print(repr(md[stringOffset:stringOffset+64]))

# occurrences of the exact string "WorldModel" (NUL before and after)
idxs = set()
p = 0
while True:
    p = md.find(b"WorldModel\x00", p)
    if p < 0: break
    if p == stringOffset or md[p-1] == 0:
        idxs.add(p - stringOffset)
    p += 1
print("exact 'WorldModel' string indices:", len(idxs), sorted(idxs)[:10])

for stride in range(68, 100, 2):
    n = tdSize // stride
    hits = []
    for i in range(n):
        ni = struct.unpack_from("<I", md, tdOff + i*stride)[0]
        if ni in idxs:
            hits.append(i)
    if hits:
        print("stride=%d entries=%d hits=%s" % (stride, n, hits[:8]))

print()
print("first 8 entries @stride 76:")
for i in range(8):
    o = tdOff + i*76
    ni, nsi = struct.unpack_from("<II", md, o)
    print("  [%d] nameIdx=%d nsIdx=%d name=%r ns=%r" % (i, ni, nsi, gs(ni)[:28], gs(nsi)[:28]))

print()
print("first 8 entries @stride 82:")
for i in range(8):
    o = tdOff + i*82
    ni, nsi = struct.unpack_from("<II", md, o)
    print("  [%d] nameIdx=%d nsIdx=%d name=%r ns=%r" % (i, ni, nsi, gs(ni)[:28], gs(nsi)[:28]))