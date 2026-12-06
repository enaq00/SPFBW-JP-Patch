"""Extract files from SDF archives using the parsed toc trie (chunked zlib entries)."""
import sys, os, struct, zlib, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdftrie

# type byte -> (size_len, offset_len); compressed entries carry dec+comp sizes, then offset, u16 file index, u16 chunk sizes
LAYOUT = {0x2e: (3, 3), 0x32: (3, 4), 0x33: (4, 4), 0x2d: (3, 3), 0x31: (3, 4)}

def parse_leaf(leaf):
    # type byte: bits0-1 = size width-1, bits2-4 = offset width, bit5 = compressed (adds comp size;
    # a chunk-size table follows only when there is more than one 64KB chunk)
    t = leaf[6]
    sl = (t & 3) + 1; ol = (t >> 2) & 7; compressed = bool(t & 0x20); p = 7
    if t & 0xC0 or ol == 0: raise ValueError(f"unknown type {t:#x}: {leaf.hex(' ')}")
    dec = int.from_bytes(leaf[p:p + sl], "little"); p += sl
    comp = dec
    if compressed: comp = int.from_bytes(leaf[p:p + sl], "little"); p += sl
    off = int.from_bytes(leaf[p:p + ol], "little"); p += ol
    idx = struct.unpack_from("<H", leaf, p)[0]; p += 2
    nch = (dec + 0xFFFF) // 0x10000
    if compressed and nch > 1:
        chunks = list(struct.unpack_from(f"<{nch}H", leaf, p)); p += 2 * nch
    elif compressed:
        chunks = [comp]
    else:
        chunks = None
    trailer = leaf[p:]
    if len(trailer) != 4: raise ValueError(f"bad leaf length for type {t:#x}: {leaf.hex(' ')}")
    return dict(type=t, dec=dec, comp=comp, off=off, idx=idx, chunks=chunks, trailer=trailer)

def datafile(datadir, idx):
    return os.path.join(datadir, f"sdf-{'ABC'[idx // 1000]}-{idx % 1000:04d}.sdfdata")

def read_entry(datadir, info):
    with open(datafile(datadir, info["idx"]), "rb") as f:
        f.seek(info["off"]); raw = f.read(info["comp"])
    if info["chunks"] is None: return raw
    out = bytearray(); p = 0
    for i, cs in enumerate(info["chunks"]):
        want = min(0x10000, info["dec"] - 0x10000 * i)
        size = cs if cs else 0x10000
        blk = raw[p:p + size]; p += size
        if size == want and len(blk) == want:
            try: out += zlib.decompress(blk); continue
            except zlib.error: out += blk; continue  # stored
        out += zlib.decompress(blk)
    assert len(out) == info["dec"], (len(out), info["dec"])
    return bytes(out)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    body, datadir, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
    nodes = sdftrie.parse(open(body, "rb").read()); lv = sdftrie.leaves(nodes)
    os.makedirs(outdir, exist_ok=True)
    for pth in sorted(lv):
        s = pth.decode()
        if not s.startswith("camel/localization/packages/english") or not s.endswith(".locpackbin"): continue
        leaf = nodes[lv[pth]].leaf
        try:
            info = parse_leaf(leaf); data = read_entry(datadir, info)
        except Exception as e:
            print("FAIL", s, e); continue
        name = s.split("packages/")[1].replace("/", "__")
        open(os.path.join(outdir, name), "wb").write(data)
        print("ok", s, "type", hex(info["type"]), "dec", info["dec"], "file", info["idx"], "count", struct.unpack_from("<I", data, 4)[0])
