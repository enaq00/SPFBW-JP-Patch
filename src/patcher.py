"""South Park: The Fractured But Whole  日本語化ファイル作成ツール

ゲームフォルダからは読み取るだけ。作ったファイルは、このツールと同じ場所の「output」フォルダに出力する。
usage: SPFBW_JP_Patcher.exe [ゲームフォルダ]
"""
import sys, os, json, zlib, struct, hashlib, shutil, re, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdftrie, sdfextract, locpack

APP_VER = "1.0"
TEXT = (("menus", 197), ("subtitles", 198))
GENDER = ("female", "neutral")
FONT_IDX = 199
FONT_FILE = "BIZUDPGothic-Bold-80c.ttf"   # OFL 版 BIZ UDPゴシック Bold を 80% に縮小（tools/font_scale.py 0.8 center）
FONT_PATHS = [b"camel/baked/fonts/" + n for n in (
    b"ar_wgl_b.ttf", b"arialmtstd-bold.otf", b"arialn.ttf", b"arialnarrowmtstd.otf",
    b"liberationsans-bold.ttf", b"liberationsans-bolditalic.ttf", b"liberationsans-italic.ttf",
    b"liberationsans-regular.ttf", b"secretoriginsbb-italic.otf", b"southpark.ttf", b"thecrewsans-regular.otf")]
GAME_DIRNAME = "South Park The Fractured But Whole"
MY_IDX = (196, 197, 198, 199)


def resource(name):
    if hasattr(sys, "_MEIPASS"):   # exe の中
        return os.path.join(sys._MEIPASS, name)
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (here, os.path.join(here, "..", "data"), os.path.join(here, "..", "fonts")):   # ソースから実行
        p = os.path.join(d, name)
        if os.path.isfile(p): return p
    raise FileNotFoundError(name)


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def steam_libraries():
    libs = []
    roots = [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for v in ("SteamPath", "InstallPath"):
                        try: roots.insert(0, winreg.QueryValueEx(k, v)[0].replace("/", "\\"))
                        except OSError: pass
            except OSError:
                pass
    except ImportError:
        pass
    for r in roots:
        libs.append(r)
        vdf = os.path.join(r, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf):
            for m in re.finditer(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf-8", errors="replace").read()):
                libs.append(m.group(1).replace("\\\\", "\\"))
    seen = []
    for l in libs:
        if l.lower() not in [s.lower() for s in seen]: seen.append(l)
    return seen


def data_dir_of(game):
    return os.path.join(game, "camel", "sdf", "pc", "data")


def find_game():
    if len(sys.argv) > 1:
        return sys.argv[1].strip().strip('"')
    for lib in steam_libraries():
        g = os.path.join(lib, "steamapps", "common", GAME_DIRNAME)
        if os.path.isfile(os.path.join(data_dir_of(g), "sdf.sdftoc")):
            return g
    return None


def load_toc(path):
    toc = open(path, "rb").read()
    dec, comp = struct.unpack_from("<II", toc, 8); st = len(toc) - 48 - comp
    body = zlib.decompress(toc[st:len(toc) - 48])
    if len(body) != dec: raise ValueError("sdf.sdftoc の形式が想定と違います")
    nodes = sdftrie.parse(body)
    return toc, st, nodes, sdftrie.leaves(nodes)


def chunk_compress(data):
    out = bytearray(); sizes = []
    for i in range(0, len(data), 0x10000):
        c = zlib.compress(data[i:i + 0x10000], 9)
        assert len(c) < 0x10000
        out += c; sizes.append(len(c))
    return bytes(out), sizes


def make_leaf(orig_leaf, dec, comp, idx, sizes, off=0):
    tbl = struct.pack(f"<{len(sizes)}H", *sizes) if len(sizes) > 1 else b""
    return (orig_leaf[:6] + bytes([0x33]) + struct.pack("<III", dec, comp, off) +
            struct.pack("<H", idx) + tbl + orig_leaf[-4:])


def h(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]


def read_pack(datadir, nodes, lv, path):
    info = sdfextract.parse_leaf(nodes[lv[path]].leaf)
    raw = sdfextract.read_entry(datadir, info)
    tmp = os.path.join(app_dir(), "_tmp.locpackbin")
    open(tmp, "wb").write(raw)
    try: return locpack.read(tmp)
    finally: os.remove(tmp)


def translate(rows, table):
    out = []; hit = 0; miss = 0
    for gid, x, s in rows:
        k = (gid, x, h(s))
        if k in table:
            out.append((gid, x, table[k])); hit += 1
        else:
            out.append((gid, x, s))
            if (gid, x) in table["_keys"]: miss += 1
    return out, hit, miss


def main():
    print(f"South Park: The Fractured But Whole 日本語化ファイル作成ツール v{APP_VER}")
    print("ゲームフォルダの中身は書き換えません（読み取るだけです）。\n")

    game = find_game()
    while not game or not os.path.isfile(os.path.join(data_dir_of(game), "sdf.sdftoc")):
        if game: print(f"ゲームのデータが見つかりません: {game}")
        print("ゲームフォルダ（「" + GAME_DIRNAME + "」フォルダ）をこのウィンドウにドラッグして Enter を押してください。")
        game = input("> ").strip().strip('"')
        if not game: return 1
    datadir = data_dir_of(game)
    print("ゲームフォルダ:", game)

    toc_path = os.environ.get("SPFBW_TEST_TOC") or os.path.join(datadir, "sdf.sdftoc")   # テスト用
    toc, st, nodes, lv = load_toc(toc_path)
    need = [f"camel/localization/packages/english/{n}.locpackbin".encode() for n, _ in TEXT]
    need += [f"camel/localization/packages/english_{g}/{n}.locpackbin".encode() for g in GENDER for n, _ in TEXT]
    for p in need + FONT_PATHS:
        if p not in lv:
            print("\n[エラー] 想定しているゲームのファイル構成と違います（" + p.decode() + " がありません）。")
            return 1
    for p in need[:2] + FONT_PATHS[:1]:
        if sdfextract.parse_leaf(nodes[lv[p]].leaf)["idx"] in MY_IDX:
            print("\n[エラー] すでに日本語化パッチ（または韓国語パッチなど）が入っている状態です。")
            print("先に元に戻してください（README の「元に戻す方法」を参照）。そのあと、もう一度このツールを実行してください。")
            return 1

    data = json.loads(zlib.decompress(open(resource("ja_data.bin"), "rb").read()))
    outdir = os.path.join(app_dir(), "output")
    if os.path.isdir(outdir): shutil.rmtree(outdir)
    os.makedirs(os.path.join(outdir, "backup"))
    shutil.copy2(toc_path, os.path.join(outdir, "backup", "sdf.sdftoc"))

    override = {}; total_miss = 0
    for name, idx in TEXT:
        table = {(gid, x, hh): ja for gid, x, hh, ja in data[name]}
        table["_keys"] = {(gid, x) for gid, x, hh, ja in data[name]}
        path = f"camel/localization/packages/english/{name}.locpackbin".encode()
        ver, rows = read_pack(datadir, nodes, lv, path)
        out, hit, miss = translate(rows, table); total_miss += miss
        tmp = os.path.join(outdir, "_tmp.locpackbin"); locpack.write(tmp, ver, out)
        raw = open(tmp, "rb").read(); c, sizes = chunk_compress(raw)
        blob = bytearray(c)
        override[lv[path]] = make_leaf(nodes[lv[path]].leaf, len(raw), len(c), idx, sizes)
        print(f"{name}: {len(rows)} 行中 {hit} 行を日本語化" + (f"（原文が違うため {miss} 行は英語のまま）" if miss else ""))
        base = {(gid, x): t for (gid, x, s), (_, _, t) in zip(rows, out)}
        base_id = {gid: t for (gid, x, s), (_, _, t) in zip(rows, out)}
        base_en = {gid: s for gid, x, s in rows}
        for g in GENDER:
            gp = f"camel/localization/packages/english_{g}/{name}.locpackbin".encode()
            gver, grows = read_pack(datadir, nodes, lv, gp)
            gout = []
            for gid, x, s in grows:
                if name == "subtitles":   # 英語が男性版と同じ行だけ同じ訳を使う
                    t = base.get((gid, x), base_id.get(gid)) if base_en.get(gid) == s else s
                else:                     # メニューは代名詞だけの違いなので、男性版の訳を使う
                    t = base.get((gid, x), base_id.get(gid, s))
                    if base_en.get(gid) == t: t = s
                gout.append((gid, x, t if t is not None else s))
            locpack.write(tmp, gver, gout)
            graw = open(tmp, "rb").read(); gc, gs = chunk_compress(graw)
            override[lv[gp]] = make_leaf(nodes[lv[gp]].leaf, len(graw), len(gc), idx, gs, len(blob))
            blob += gc
        os.remove(tmp)
        open(os.path.join(outdir, f"sdf-A-{idx:04d}.sdfdata"), "wb").write(bytes(blob))

    font = open(resource(FONT_FILE), "rb").read(); c, sizes = chunk_compress(font)
    open(os.path.join(outdir, f"sdf-A-{FONT_IDX:04d}.sdfdata"), "wb").write(c)
    for p in FONT_PATHS:
        override[lv[p]] = make_leaf(nodes[lv[p]].leaf, len(font), len(c), FONT_IDX, sizes)
    print("フォント: BIZ UDPゴシック Bold")

    nb = sdftrie.serialize(nodes, override)
    nn = sdftrie.parse(nb)
    if len(sdftrie.leaves(nn)) != len(lv): raise RuntimeError("sdf.sdftoc の作成に失敗しました")
    z = zlib.compress(nb, 9)
    hdr = bytearray(toc[:st]); struct.pack_into("<II", hdr, 8, len(nb), len(z))
    open(os.path.join(outdir, "sdf.sdftoc"), "wb").write(bytes(hdr) + z + toc[-48:])

    # 読み戻して確認
    nl = sdftrie.leaves(nn)
    for p in need + FONT_PATHS[:1]:
        info = sdfextract.parse_leaf(nn[nl[p]].leaf); d = sdfextract.read_entry(outdir, info)
        if len(d) != info["dec"]: raise RuntimeError("出力ファイルの確認に失敗しました: " + p.decode())

    print("\n完了しました。output フォルダにできた次の4つのファイルを、")
    print("  " + datadir)
    print("にコピー（上書き）してください。")
    for n in ("sdf.sdftoc", "sdf-A-0197.sdfdata", "sdf-A-0198.sdfdata", "sdf-A-0199.sdfdata"):
        print("   -", n)
    print("元の sdf.sdftoc は output\\backup に保存してあります。")
    if total_miss:
        print(f"\n※ ゲームのバージョン違いなどで、{total_miss} 行は英語のままになっています。")
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Exception:
        traceback.print_exc(); rc = 1
        print("\n[エラー] 予期しないエラーが起きました。上の内容を作者に伝えてください。")
    if getattr(sys, "frozen", False):
        input("\nEnter キーで閉じます...")
    sys.exit(rc)
