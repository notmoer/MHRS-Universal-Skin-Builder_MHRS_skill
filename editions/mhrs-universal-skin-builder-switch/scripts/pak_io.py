#!/usr/bin/env python3
"""v3: PAK v4 I/O for MHRS Switch, Murmur3-64 path hash (two halves)."""
import struct


def _rotl(v, n):
    return ((v << n) | (v >> (32 - n))) & 0xFFFFFFFF


def _murmur(s):
    b = s.encode("utf-16-le")
    h = 0xFFFFFFFF
    i = 0
    while i + 4 <= len(b):
        k = struct.unpack_from("<I", b, i)[0]
        h ^= (_rotl((k * 0xCC9E2D51) & 0xFFFFFFFF, 15) * 0x1B873593) & 0xFFFFFFFF
        h = (_rotl(h, 13) * 5 + 0xE6546B64) & 0xFFFFFFFF
        i += 4
    if i < len(b):
        k = struct.unpack_from("<H", b, i)[0]
        h ^= (_rotl((k * 0xCC9E2D51) & 0xFFFFFFFF, 15) * 0x1B873593) & 0xFFFFFFFF
    h ^= len(b)
    h = ((h ^ (h >> 16)) * 0x85EBCA6B) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 0xC2B2AE35) & 0xFFFFFFFF
    return (h ^ (h >> 16)) & 0xFFFFFFFF


def path_hash(path):
    upper = _murmur(path.upper())
    if upper & 0x80000000:
        upper -= 0x100000000
    return ((upper << 32) & 0xFFFFFFFFFFFFFFFF) | _murmur(path.lower())


def write_pak(path, files):
    files = list(files)
    rows = []
    for name, blob in files:
        h = path_hash(name)
        rows.append((h, name, blob))
    rows.sort(key=lambda x: x[0])
    seen = set()
    for h, name, _ in rows:
        if h in seen:
            raise ValueError("hash collision: %s" % name)
        seen.add(h)
    off = 16 + 48 * len(rows)
    with open(path, "wb") as f:
        f.write(b"KPKA" + struct.pack("<III", 4, len(rows), 0))
        for h, _n, blob in rows:
            f.write(struct.pack("<QQQQQQ", h, off, len(blob), len(blob), 0, 0))
            off += len(blob)
        for _h, _n, blob in rows:
            f.write(blob)
    return rows


def read_pak(path):
    with open(path, "rb") as f:
        head = f.read(16)
        if head[:4] != b"KPKA":
            raise ValueError("not pak")
        version, count, _ = struct.unpack_from("<III", head, 4)
        raw = f.read(count * 48)
        out = []
        for i in range(count):
            h, off, comp, size, flags, _ = struct.unpack_from("<QQQQQQ", raw, i * 48)
            f.seek(off)
            out.append(dict(hash=h, offset=off, comp=comp, size=size, flags=flags, data=f.read(comp)))
    return version, out
