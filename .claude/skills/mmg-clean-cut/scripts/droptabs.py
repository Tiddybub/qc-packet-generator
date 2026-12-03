#!/usr/bin/env python3
"""Take tabs out of a cut (every lap of it), nothing else.

User (2026-12-03, 75bam-148extRB): "just leave that square blank. Just cut that square out, whole.
Maybe with 2 tabs, 4 tabs". The opening had 6 tabs (3 a side); the middle one on each side comes out.

A tab is three lines inside a through cut: a straight lift to the tab height, the flat over the tab,
the straight drop back to the cut depth. Taking those three lines out leaves the bit cutting straight
on along the same line, so the path is the same; only the bridge of wood is gone.

    python3 -I droptabs.py IN.MMG OUT.MMG --at X,Y[;X,Y...] [--near-mm 10]

--at is a point on each tab to take out (mm, program coordinates; the middle of the tab). Every tab
whose flat passes within --near-mm of a point goes, in every lap of the cut (pass 2 and the dust lap).

Check (always, exits 1 on a problem): only those lines are gone, every other line the same and in
order; every line left cuts at the same feed as before; the X/Y path of the cut is the same; the
deepest point of every cut is the same; each point took out at least one tab.
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcode

NW = re.compile(r'^N\d+')
FW = re.compile(r'F(-?\d+\.?\d*)')
ZW = re.compile(r'Z(-?\d+\.?\d*)')
XW = re.compile(r'X(-?\d+\.?\d*)')
YW = re.compile(r'Y(-?\d+\.?\d*)')


def _body(l):
    return NW.sub('', l)


def _only_z(l):
    b = _body(l)
    return b.startswith('G1') and ZW.search(b) and not XW.search(b) and not YW.search(b)


def _feeds(lines):
    out, cur = [], None
    for l in lines:
        m = FW.search(l)
        if m:
            cur = float(m.group(1))
        out.append(cur)
    return out


def _seg_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _xy_path(lines, feats):
    """per cut: the X/Y points it passes, with repeated points squeezed out"""
    res = []
    for f in feats:
        pts = []
        for m in f['moves']:
            p = (round(m[5], 3), round(m[6], 3))
            if m[1] != 0 and (not pts or pts[-1] != p):
                if len(pts) >= 2 and _collinear(pts[-2], pts[-1], p) and m[1] == 1:
                    pts[-1] = p
                else:
                    pts.append(p)
        res.append(pts)
    return res


def _collinear(a, b, c):
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-3 * max(1.0, math.dist(a, c))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--at', required=True, help='X,Y[;X,Y...] in mm: a point on each tab to take out')
    ap.add_argument('--near-mm', type=float, default=10.0)
    a = ap.parse_args()
    pts = [tuple(float(v) for v in p.split(',')) for p in a.at.split(';') if p.strip()]
    lines = gcode.read_lines(a.src)
    feats, clear = gcode.parse(lines)
    gone, used = set(), [0] * len(pts)
    for f in feats:
        mv = f['moves']
        for i in range(len(mv) - 2):
            up, flat, down = mv[i], mv[i + 1], mv[i + 2]
            if not (up[1] == 1 and flat[1] == 1 and down[1] == 1):
                continue
            if not (up[0] + 1 == flat[0] and flat[0] + 1 == down[0]):
                continue
            if not (_only_z(lines[up[0]]) and _only_z(lines[down[0]])):
                continue
            tab_z, low = up[7], up[4]
            if not (tab_z > low + 0.5 and abs(down[7] - low) < 1e-3 and abs(flat[4] - tab_z) < 1e-3
                    and abs(flat[7] - tab_z) < 1e-3 and tab_z < clear - 1):
                continue
            a0, b0 = (flat[2], flat[3]), (flat[5], flat[6])
            hit = [k for k, p in enumerate(pts) if _seg_dist(p, a0, b0) <= a.near_mm]
            if not hit:
                continue
            for k in hit:
                used[k] += 1
            gone.update((up[0], flat[0], down[0]))
    out = [l for k, l in enumerate(lines) if k not in gone]
    # a removed line may have carried the feed the next line relied on: put it on that line
    fa = _feeds(lines)
    kept_idx = [k for k in range(len(lines)) if k not in gone]
    fb = _feeds(out)
    for j, k in enumerate(kept_idx):
        if fb[j] != fa[k] and fa[k] is not None and _body(out[j]).startswith(('G1', 'G2', 'G3')):
            out[j] = out[j] + f'F{fa[k]:.1f}'
            fb = _feeds(out)
    n = 0
    for k, l in enumerate(out):
        if l and not l.startswith('(') and l != '%':
            n += 10
            out[k] = f'N{n}' + _body(l)
    gcode.write_lines(a.dst, out)
    # ---- check
    bad = []
    nb = gcode.read_lines(a.dst)
    kept = [_body(l) for k, l in enumerate(lines) if k not in gone]
    if [FW.sub('', _body(l)) for l in nb] != [FW.sub('', l) for l in kept]:
        bad.append('the lines left are not the old lines in order')
    fnb = _feeds(nb)
    for j, k in enumerate(kept_idx):
        if _body(nb[j]).startswith(('G1', 'G2', 'G3')) and fnb[j] != fa[k]:
            bad.append(f'line {j + 1}: feed {fnb[j]} was {fa[k]}')
            break
    fb2, _ = gcode.parse(nb)
    if len(fb2) != len(feats):
        bad.append('number of cuts changed')
    else:
        pa, pb = _xy_path(lines, feats), _xy_path(nb, fb2)
        for A, B, x, y in zip(feats, fb2, pa, pb):
            if x != y:
                bad.append(f'cut {A["id"]}: X/Y path changed')
            if abs(A['zmin'] - B['zmin']) > 1e-3:
                bad.append(f'cut {A["id"]}: deepest Z{B["zmin"]:.3f} was Z{A["zmin"]:.3f}')
    for k, u in enumerate(used):
        if not u:
            bad.append(f'no tab near X{pts[k][0]} Y{pts[k][1]}')
    ok = not bad
    print(f'droptabs: {len(gone) // 3} tab crossings taken out ({len(gone)} lines) at {len(pts)} point(s); check: '
          f'every other line the same, same feeds, same X/Y path, same depth'
          f'{"" if ok else " - " + "; ".join(bad[:6])}  -> {"OK" if ok else "FAIL"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
