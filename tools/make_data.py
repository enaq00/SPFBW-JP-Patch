"""Make ja_data.bin for the patcher: only id / x / hash of the English line / Japanese text (no English text).

usage: make_data.py <project dir> <out file>
The Japanese text already has the line-break spaces (wrapprep "space" mode) applied.
"""
import sys, os, json, zlib, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wrapprep

def h(s):
    return hashlib.sha1(s.encode("utf-8")).hexdigest()[:12]

proj, out = sys.argv[1:3]
data = {"version": 1}
for name in ("menus", "subtitles"):
    rows = [json.loads(l) for l in open(os.path.join(proj, f"{name}.jsonl"), encoding="utf-8")]
    data[name] = [[r["id"], r["x"], h(r["en"]), wrapprep.prep(r["ja"], "space")]
                  for r in rows if r.get("ja") and r["ja"] != r["en"]]
    print(name, len(data[name]))
raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
open(out, "wb").write(zlib.compress(raw, 9))
print("bytes", len(raw), "->", os.path.getsize(out))
