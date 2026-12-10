#!/usr/bin/env python3
"""Validate the final packaged SFO, not merely the build command."""
import struct
import sys
import zipfile
with zipfile.ZipFile(sys.argv[1]) as archive:
    sfo = archive.read("sce_sys/param.sfo")
magic, version, keys, data, count = struct.unpack_from("<4s4I", sfo)
assert magic == b"\x00PSF", "Invalid SFO magic"
attrs = []
for i in range(count):
    ko, fmt, length, maxlen, off = struct.unpack_from("<HHIII", sfo, 20 + i*16)
    key = sfo[keys+ko:sfo.index(b"\x00", keys+ko)]
    if key == b"ATTRIBUTE2":
        assert fmt == 0x0404 and length == 4, "ATTRIBUTE2 must be uint32"
        attrs.append(struct.unpack_from("<I", sfo, data+off)[0])
assert attrs == [12], f"Extended memory missing or invalid: {attrs}"
print("Verified packaged ATTRIBUTE2=12 (requests +109 MiB user memory)")
