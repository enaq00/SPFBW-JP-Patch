"""Insert line-break opportunities into Japanese text (the game only wraps at break characters).

mode "zwsp":  U+200B between CJK characters (font must map U+200B; see font_zwsp.py)
mode "space": U+0020 after 、。！？ only
Tags <...>, {n} placeholders and runs of ASCII words are never split.
Kinsoku: no break before closing punctuation / small kana / long vowel, none after opening brackets.
"""
import re

NO_BEFORE = set("、。，．,.！？!?」』）)】〕〉》’”ー～…‥・：；:;ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ々ゝゞヽヾ%％")
NO_AFTER = set("「『（(【〔〈《‘“")
_TOKEN = re.compile(r"<[^>]*>|\{[^}]*\}|\[[^\]]*\]|[A-Za-z0-9_'\-+.#$]+|\s+|.", re.S)
ZW = "​"

def _cjk(ch):
    o = ord(ch)
    return o >= 0x2E80 or o in (0x2026, 0x2025, 0x201C, 0x201D, 0x2018, 0x2019)

def prep(s, mode="zwsp"):
    if not s or not any(_cjk(c) for c in s): return s
    if mode == "space":
        s = s.replace("　", " ")  # ideographic space is not a wrap point in game; use ASCII space
        # also break before an opening tag (button icon, colour), but not before <br> or a closing tag
        return re.sub(r"([、。！？])(?=[^\s<」』）】\n]|<(?!br|/))", r"\1 ", s, flags=re.I)
    toks = _TOKEN.findall(s); out = []
    prev = None  # previous visible token
    for t in toks:
        if t.startswith("<") or t.startswith("{") or t.isspace():
            out.append(t)
            if t.isspace() or t.lower().startswith("<br"): prev = None
            continue
        if prev is not None:
            a, b = prev[-1], t[0]
            if (_cjk(a) or _cjk(b)) and a not in NO_AFTER and b not in NO_BEFORE:
                # find insertion point before any tags that directly precede t
                out.append(ZW)
        out.append(t); prev = t
    return "".join(out)
