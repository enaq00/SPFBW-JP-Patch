"""Read/write locpackbin (u32 ver, u32 count, then [16B id][u32 x][u16 len][utf8]) and build EN/KO tables."""
import sys, os, struct, json

def read(path):
    b = open(path, "rb").read(); ver, cnt = struct.unpack_from("<II", b, 0); p = 8; rows = []
    for _ in range(cnt):
        gid = b[p:p + 16]; x, ln = struct.unpack_from("<IH", b, p + 16); p += 22
        rows.append((gid.hex(), x, b[p:p + ln].decode("utf-8"))); p += ln
    assert p == len(b)
    return ver, rows

def write(path, ver, rows):
    out = bytearray(struct.pack("<II", ver, len(rows)))
    for gid, x, s in rows:
        e = s.encode("utf-8"); assert len(e) < 0x10000
        out += bytes.fromhex(gid) + struct.pack("<IH", x, len(e)) + e
    open(path, "wb").write(out)

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    en_dir, ko_dec, outdir = sys.argv[1:4]
    os.makedirs(outdir, exist_ok=True)
    for name, ko in (("menus", "197.bin"), ("subtitles", "198.bin")):
        ver, en = read(os.path.join(en_dir, f"english__{name}.locpackbin"))
        _, kr = read(os.path.join(ko_dec, ko))
        kmap = {g: s for g, x, s in kr}
        # sanity: does the u32 field match between languages?
        kx = {g: x for g, x, s in kr}
        same_x = sum(1 for g, x, s in en if kx.get(g) == x)
        missing = [g for g, x, s in en if g not in kmap]
        empty_en = sum(1 for g, x, s in en if not s)
        with open(os.path.join(outdir, f"{name}.jsonl"), "w", encoding="utf-8") as f:
            for g, x, s in en:
                f.write(json.dumps({"id": g, "x": x, "en": s, "ko": kmap.get(g), "ja": None}, ensure_ascii=False) + "\n")
        chars = sum(len(s) for g, x, s in en)
        print(name, "ver", ver, "en", len(en), "ko", len(kr), "matched", len(en) - len(missing), "x-equal", same_x,
              "missing", len(missing), "empty-en", empty_en, "en chars", chars)
        for g, x, s in en[:3]: print("   ", g, x, repr(s[:70]), "|", repr((kmap.get(g) or "")[:40]))
        for g in missing[:5]: print("   missing:", g, repr(next(s for gg, x, s in en if gg == g)[:70]))
