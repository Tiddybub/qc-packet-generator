#!/usr/bin/env python3
"""Take whole cuts out of a program (parts the user does not want cut), nothing else.

User (2026-12-03, 75bam-148extRB): marked the two big panels with a tick and crossed out the 15
small parts nested in the panel's opening. So those parts, and everything cut on them (labels,
holes, pockets, outlines), come out; the panels and the opening stay.

    python3 -I dropcuts.py IN.MMG OUT.MMG --inside X0,Y0,X1,Y1 [--keep 73,108]
    python3 -I dropcuts.py IN.MMG OUT.MMG --ids 8,9,10

--inside drops every cut lying wholly inside that box (mm, program coordinates), except the ids in
--keep. Each dropped cut goes with the rapid that moved the bit to it and the retract after it; an
operation comment left with no cuts goes too.

Check (always, exits 1 on a problem): the new program is the old one with only those lines taken
out (every other line the same, in the same order); every kept cut is line for line the same; no
rapid moves sideways below the clearance height; it starts and ends like the old one.
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcode

NW = re.compile(r'^N\d+')
XW = re.compile(r'[XY]-?\d')
ZW = re.compile(r'Z(-?\d+\.?\d*)')


def _body(l):
    return NW.sub('', l)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--inside', help='X0,Y0,X1,Y1 in mm: drop every cut wholly inside')
    ap.add_argument('--keep', default='', help='ids never dropped (e.g. the opening the parts sit in)')
    ap.add_argument('--ids', default='', help='ids to drop')
    a = ap.parse_args()
    lines = gcode.read_lines(a.src)
    feats, clear = gcode.parse(lines)
    keep = {int(x) for x in a.keep.split(',') if x.strip()}
    drop_ids = {int(x) for x in a.ids.split(',') if x.strip()}
    if a.inside:
        x0, y0, x1, y1 = (float(v) for v in a.inside.split(','))
        drop_ids |= {f['id'] for f in feats if f['id'] not in keep and f['bbox'][0] >= x0 and f['bbox'][1] >= y0
                     and f['bbox'][2] <= x1 and f['bbox'][3] <= y1}
    if not drop_ids:
        sys.exit('dropcuts: nothing to drop - nothing written')
    gone = set()
    for f in feats:
        if f['id'] not in drop_ids:
            continue
        s, e = f['start'], f['end']
        # the rapids that brought the bit over this cut - but never the retract of the cut before it
        while s - 1 >= 0 and _body(lines[s - 1]).startswith('G0'):
            prev = lines[s - 2] if s - 2 >= 0 else ''
            if not XW.search(lines[s - 1]) and not (prev.startswith('(') or _body(prev).startswith('G0')):
                break
            s -= 1
        while e + 1 < len(lines) and _body(lines[e + 1]).startswith('G0') and not XW.search(lines[e + 1]):
            e += 1                                    # its retract(s)
        gone.update(range(s, e + 1))
    # an operation comment with nothing left under it
    heads = [i for i, l in enumerate(lines) if l.startswith('(')]
    for n, i in enumerate(heads):
        nxt = heads[n + 1] if n + 1 < len(heads) else len(lines)
        if all(k in gone or not lines[k].strip() or lines[k] == '%' or _body(lines[k]).startswith(('M05', 'M30'))
               or (_body(lines[k]).startswith('G0') and not XW.search(lines[k])) for k in range(i + 1, nxt)):
            if any(k in gone for k in range(i + 1, nxt)):
                gone.add(i)
    out = [l for k, l in enumerate(lines) if k not in gone]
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
    if [_body(l) for l in nb] != kept:
        bad.append('the lines left are not the old lines in order')
    fb, _ = gcode.parse(nb)
    fa = [f for f in feats if f['id'] not in drop_ids]
    if len(fa) != len(fb):
        bad.append(f'{len(fb)} cuts left, wanted {len(fa)}')
    else:
        for A, B in zip(fa, fb):
            if [_body(lines[k]) for k in range(A['start'], A['end'] + 1)] != [_body(nb[k]) for k in range(B['start'], B['end'] + 1)]:
                bad.append(f'cut {A["id"]} changed')
    z = None
    for k, l in enumerate(nb):
        b = _body(l)
        m = ZW.search(b)
        if b.startswith('G0') and XW.search(b) and (m is None) and z is not None and z < clear - 0.01:
            bad.append(f'line {k + 1}: rapid sideways at Z{z}')
        if m:
            z = float(m.group(1))
    if _body(nb[0]) != _body(lines[0]) or nb[-1] != lines[-1]:
        bad.append('start or end of the program changed')
    ok = not bad
    print(f'dropcuts: {len(drop_ids)} cuts taken out ({len(gone)} lines), {len(fb)} left; check: every other line the same, '
          f'no rapid below the clearance Z{clear:.2f}{"" if ok else " - " + "; ".join(bad[:6])}  -> {"OK" if ok else "FAIL"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
