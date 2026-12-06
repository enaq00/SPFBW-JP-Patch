"""Parser / serializer for the Snowdrop sdftoc name trie (decompressed body).

Layout (inferred):
  root   = branches* child
  node   = u8 len, prefix[len], branches*, child
  branch = char(>=0x20, != 'B'), u32 absolute offset of target node (target prefix starts with char)
  child  = node (inline)  |  'B' leaf-blob
Leaf blobs are opaque; their length is derived from the next pending branch target.
"""
import struct, heapq, sys

class Node:
    __slots__ = ("pos", "prefix", "branches", "leaf", "path", "is_root")
    def __init__(s, pos, prefix, path, is_root=False):
        s.pos = pos; s.prefix = prefix; s.branches = []; s.leaf = None; s.path = path; s.is_root = is_root

def parse(b):
    n = len(b); nodes = []; heap = []; seen = set(); path_of_target = {}
    p = 0; cur_path = b""; root = True
    while p < n:
        if root or b[p] >= 0x20:  # fork node with empty prefix (no len byte)
            node = Node(p, b"", cur_path, True); q = p
        else:
            L = b[p]; prefix = b[p + 1:p + 1 + L]
            node = Node(p, prefix, cur_path + prefix); q = p + 1 + L
        nodes.append(node)
        while True:
            c = b[q]
            if 0x41 <= c <= 0x5A:  # leaf marker (B, C, ...)
                while heap and heap[0] <= q: heapq.heappop(heap)
                end = heap[0] if heap else n
                node.leaf = b[q:end]; p = end
                if heap:
                    tgt = heapq.heappop(heap); cur_path = path_of_target[tgt]; root = False
                break
            if c >= 0x20 and q + 5 <= n and b[q + 4] in (0, 1):
                t = struct.unpack_from("<I", b, q + 1)[0]
                if q < t < n:
                    node.branches.append((c, t))
                    if t not in seen:
                        seen.add(t); heapq.heappush(heap, t); path_of_target[t] = node.path
                    q += 5; continue
            # inline child node
            if c >= 0x20:
                raise ValueError(f"unparsable byte {c:#x} at {q:#x} (node {p:#x}, path {node.path[-60:]!r}) ctx {b[q-40:q+24].hex(' ')}")
            cur_path = node.path; p = q; root = False
            break
    return nodes

def serialize(nodes, leaf_override=None):
    leaf_override = leaf_override or {}
    # pass 1: sizes -> new positions
    newpos = {}; pos = 0
    for i, nd in enumerate(nodes):
        newpos[nd.pos] = pos
        size = (0 if nd.is_root else 1 + len(nd.prefix)) + 5 * len(nd.branches)
        if nd.leaf is not None: size += len(leaf_override.get(i, nd.leaf))
        pos += size
    out = bytearray()
    for i, nd in enumerate(nodes):
        if not nd.is_root: out.append(len(nd.prefix)); out += nd.prefix
        for c, t in nd.branches: out.append(c); out += struct.pack("<I", newpos[t])
        if nd.leaf is not None: out += leaf_override.get(i, nd.leaf)
    return bytes(out)

def leaves(nodes):
    return {nd.path: i for i, nd in enumerate(nodes) if nd.leaf is not None}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    base = sys.argv[1]
    bo = open(base + "_orig.bin", "rb").read(); bp = open(base + "_patch.bin", "rb").read()
    no = parse(bo); np_ = parse(bp)
    print("nodes orig", len(no), "patch", len(np_))
    lo = leaves(no); lp = leaves(np_)
    print("leaves orig", len(lo), "patch", len(lp), "same paths", set(lo) == set(lp))
    # sanity: every branch target is a node start
    starts = {nd.pos for nd in no}
    bad = sum(1 for nd in no for c, t in nd.branches if t not in starts)
    print("bad targets", bad)
    print("roundtrip orig", serialize(no) == bo, "roundtrip patch", serialize(np_) == bp)
    changed = [pth for pth in lo if pth in lp and no[lo[pth]].leaf != np_[lp[pth]].leaf]
    print("changed leaves", len(changed))
    for pth in changed: print("   ", pth.decode("latin1"), no[lo[pth]].leaf[:12].hex(" "), "->", np_[lp[pth]].leaf[:24].hex(" "))
    ov = {lo[pth]: np_[lp[pth]].leaf for pth in changed}
    print("orig + korean leaves == korean toc:", serialize(no, ov) == bp)
