#!/usr/bin/env python3
"""Give the operations of a program the names the skill knows, nothing else.

The skill tells a part outline, a hole and a label apart by the operation comment the CAM writes
before each toolpath: (OUTER CUTS ...), (ROUGHING ...), (POCKET ...), (HOLES ...), (SLOTS ...).
Some files carry the programmer's own toolpath names instead (AFR-75bam-21x15y, 2026-12-03:
(AFJ-5BAM-15X21Y) = the AFR label, (...Y2) = 4 blind holes, (...Y3) = the part outline), so
nothing was recognised and nothing got cleaned. This renames those comment lines; the machine
ignores comments, so the cut is the same.

    python3 -I opnames.py IN.MMG OUT.MMG --map "AFJ-5BAM-15X21Y=POCKET;AFJ-5BAM-15X21Y2=HOLES;..."

Each OLD is the whole text inside the brackets (exact match). NEW must start with one of the names
above. Look at the feature map (analyze.py) to decide which is which; never guess - ask the user
if a toolpath could be either.

Check (always, exits 1 on a problem): every line that is not one of those comments is byte for
byte the same, the number of lines is the same, and every OLD was found.
"""
import argparse
import sys

KNOWN = ('OUTER', 'ROUGH', 'POCKET', 'HOLE', 'SLOT')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src'); ap.add_argument('dst')
    ap.add_argument('--map', required=True, help='OLD=NEW;OLD2=NEW2 (text inside the brackets)')
    a = ap.parse_args()
    mp = {}
    for pair in a.map.split(';'):
        if not pair.strip():
            continue
        old, new = (s.strip() for s in pair.split('=', 1))
        if not new.upper().startswith(KNOWN):
            sys.exit(f'opnames: {new!r} is not a name the skill knows ({", ".join(KNOWN)})')
        mp[old] = new
    raw = open(a.src, newline='').read()
    nl = '\r\n' if '\r\n' in raw else '\n'
    lines = raw.split(nl)
    out, found = [], set()
    for l in lines:
        s = l.strip()
        if s.startswith('(') and s.endswith(')') and s[1:-1] in mp:
            found.add(s[1:-1])
            out.append(f'({mp[s[1:-1]]})')
        else:
            out.append(l)
    open(a.dst, 'w', newline='').write(nl.join(out))
    # ---- check
    bad = []
    back = open(a.dst, newline='').read().split(nl)
    if len(back) != len(lines):
        bad.append('number of lines changed')
    else:
        for x, y in zip(lines, back):
            if x != y and not (x.strip()[1:-1] in mp and y == f'({mp[x.strip()[1:-1]]})'):
                bad.append(f'line changed: {x[:40]!r}')
                break
    for old in mp:
        if old not in found:
            bad.append(f'no ({old}) in the program')
    ok = not bad
    print(f'opnames: {sum(1 for x, y in zip(lines, back) if x != y)} operation comment(s) renamed; check: every other '
          f'line byte for byte the same{"" if ok else " - " + "; ".join(bad)}  -> {"OK" if ok else "FAIL"}')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
