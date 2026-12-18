"""Gerador mínimo de ficheiros Compound File (MS-CFB v3) só para testes dos leitores da Aurora (RVT/RFA/DGN v8/XLS).

Põe as partes com menos de 4096 bytes no mini-stream, como o Revit faz com BasicFileInfo, e aceita uma subpasta.
"""
import struct

END, FREE, FATSECT = 0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD
SS, MSS = 512, 64


def _pad(b, n): return b + b"\0" * ((-len(b)) % n)


def build(streams, storages=None):
    """streams: {"Nome": bytes}; storages: {"Pasta": {"Nome": bytes}}."""
    storages = storages or {}
    flat = list(streams.items()) + [(s + "/" + n, d) for s, ch in storages.items() for n, d in ch.items()]
    sectors, fat = [], []
    def alloc(data):
        if not data: return END
        start = len(sectors); chunks = [data[i:i + SS] for i in range(0, len(data), SS)]
        for i, c in enumerate(chunks):
            sectors.append(_pad(c, SS)); fat.append(start + i + 1 if i < len(chunks) - 1 else END)
        return start
    mini, minifat, place = b"", [], {}
    for name, data in flat:
        if len(data) < 4096:
            start = len(mini) // MSS; n = max(1, -(-len(data) // MSS))
            mini += _pad(data, MSS) if data else b"\0" * MSS
            minifat += [start + i + 1 if i < n - 1 else END for i in range(n)]
            place[name] = (start, len(data))
        else:
            place[name] = (alloc(data), len(data))
    mini_start = alloc(mini)
    minifat_start = alloc(b"".join(struct.pack("<I", x) for x in minifat)) if minifat else END
    n_minifat = -(-len(minifat) * 4 // SS)

    def key(n): return (len(n), n.upper())
    top = sorted(list(streams) + list(storages), key=key)
    entries = [("Root Entry", 5, mini_start if mini else END, len(mini))]
    index = {}
    for n in top:
        index[n] = len(entries)
        if n in storages: entries.append((n, 1, 0, 0))
        else: entries.append((n, 2) + place[n])
    kids = {}
    for s, ch in storages.items():
        kids[s] = []
        for n in sorted(ch, key=key):
            kids[s].append(len(entries)); entries.append((n, 2) + place[s + "/" + n])
    right = {}; child = {0: index[top[0]] if top else FREE}
    for a, b in zip(top, top[1:]): right[index[a]] = index[b]
    for s, ids in kids.items():
        child[index[s]] = ids[0]
        for a, b in zip(ids, ids[1:]): right[a] = b
    d = b""
    for i, (n, typ, start, size) in enumerate(entries):
        nm = (n.encode("utf-16-le") + b"\0\0")
        d += _pad(nm, 64)[:64] + struct.pack("<HBB", len(nm), typ, 1) + struct.pack("<III", FREE, right.get(i, FREE), child.get(i, FREE))
        d += b"\0" * 16 + b"\0" * 4 + b"\0" * 16 + struct.pack("<IQ", start if start is not None else END, size)
    dir_start = alloc(_pad(d, SS))
    # FAT sectors (cabe tudo em poucos setores)
    n_fat = 1
    while True:
        total = len(sectors) + n_fat
        if total <= n_fat * (SS // 4): break
        n_fat += 1
    fat_ids = list(range(len(sectors), len(sectors) + n_fat))
    fat += [FATSECT] * n_fat
    fat += [FREE] * (n_fat * (SS // 4) - len(fat))
    fat_bytes = b"".join(struct.pack("<I", x) for x in fat)
    for i in range(n_fat): sectors.append(fat_bytes[i * SS:(i + 1) * SS])
    hdr = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 16 + struct.pack("<HHHHH", 0x3E, 3, 0xFFFE, 9, 6) + b"\0" * 6
    hdr += struct.pack("<IIIIIIIII", 0, n_fat, dir_start, 0, 4096, minifat_start, n_minifat, END, 0)
    difat = fat_ids + [FREE] * (109 - len(fat_ids))
    hdr += b"".join(struct.pack("<I", x) for x in difat)
    return hdr + b"".join(sectors)
