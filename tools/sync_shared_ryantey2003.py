#!/usr/bin/env python3
"""ryantey2003 · copy the blocks the three libraries share from the knowledge library's index.html into this one.

    python3 tools/sync_shared_ryantey2003.py <ryanzzy-research folder>

RZMAP (光伏 / 储能 / 电力 / AIDC and their 环节, plus rzCurve / rzThin, the way a line is drawn) and RZFIND (quick find, 常用, 最近看过) are
written once, in the knowledge library; the trade library gets them through its assemble script, this one through here. Never edit them here.
"""
import os
import sys

BLOCKS = [("/* ---------- the shared map of the three libraries ---------- */", "/* ---------- end of the shared map ---------- */"),
          ("/* ---------- quick find and trail", "/* ryantey2003 · what the quick find can jump to in this library")]


def cut(t, a, b):
    i = t.index(a)
    return i, t.index(b, i)


def main():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "index.html")
    with open(os.path.join(sys.argv[1], "index.html"), encoding="utf-8") as f:
        src = f.read()
    with open(here, encoding="utf-8") as f:
        t = f.read()
    for a, b in BLOCKS:
        i, j = cut(src, a, b)
        x, y = cut(t, a, b)
        t = t[:x] + src[i:j] + t[y:]
    with open(here, "w", encoding="utf-8") as f:
        f.write(t)
    print("shared blocks copied:", len(BLOCKS))


if __name__ == "__main__":
    main()
