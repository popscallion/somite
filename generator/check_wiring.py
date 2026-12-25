"""Check a generated board's wiring against the firmware's key matrix.

Run with KiCad's own Python:
  "$KICAD_PY" generator/check_wiring.py BOARD.kicad_pcb [left|right]      (left by default)
For every key it follows the board's nets from the switch through its diode to a row and a column, to the controller
pad each reaches, to the XIAO pin on that pad, to the matrix position the firmware scans there, and compares that
with the position firmware/somite.dtsi gives that key. It also checks the sensor (its wiring, and that its part answers
this half's pole), the battery's wiring, and the way to reset: no reset button, the controller's reset pad alone on its net, and a bare ground pad beside it for tweezers. It reads
nothing from the generator: keys are placed by where they sit, and pins by Seeed's XIAO pinout.
Exit 0 when everything matches, 1 with a list of what does not.
  "$KICAD_PY" generator/check_wiring.py --selftest
generates a left half and checks it, then plants a diode turned round and two rows swapped, each of which must be found.
"""
import os, re, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(os.path.dirname(HERE), 'firmware')
# Seeed XIAO nRF52840, seen from above with USB at the top: pads 1-7 down the left are D0-D6; pads 8-14 up the right
# are D7, D8, D9, D10, 3V3, GND, 5V (Delta Omega's board carries the same nets on pads 12-14)
XIAO = {**{str(n): f'D{n - 1}' for n in range(1, 8)}, '8': 'D7', '9': 'D8', '10': 'D9', '11': 'D10',
        '12': '3V3', '13': 'GND', '14': '5V'}
# the pole each half's sensor must answer: stacked, one half is turned over, so they see opposite ones
ONE_POLE = {'left': ('north', 'KTH1621SH-ST3'), 'right': ('south', 'DRV5032DUDBZR')}

def gpios(text, prop):
    m = re.search(prop + r'\s*=(.*?);', text, re.S)
    return [f'D{n}' for n in re.findall(r'<&xiao_d\s+(\d+)', m.group(1))] if m else []


def check(b, half):
    """The board's wiring against the firmware for one half. -> (what does not match, keys checked, other links checked,
    links not yet wired in copper)"""
    dtsi = open(os.path.join(FW, 'somite.dtsi')).read()
    overlay = open(os.path.join(FW, f'somite_{half}.overlay')).read()
    rows, cols = gpios(overlay, 'row-gpios') or gpios(dtsi, 'row-gpios'), gpios(overlay, 'col-gpios')   # an overlay may set its own rows
    direction = re.search(r'diode-direction\s*=\s*"(\w+)"', dtsi).group(1)
    offset = int((re.search(r'col-offset\s*=\s*<(\d+)>', overlay) or [0, 0])[1])
    rc = [(int(r), int(c)) for r, c in re.findall(r'RC\((\d+),\s*(\d+)\)', re.search(r'map\s*=\s*<(.*?)>;', dtsi, re.S).group(1))]
    mine = [(r, c) for r, c in rc if offset <= c < offset + len(cols)]   # this half's keys, in the map's order
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    net = lambda ref, n: next(p.GetNetname() for p in fps[ref].Pads() if p.GetNumber() == n)
    u1 = {p.GetNumber(): p.GetNetname() for p in fps['U1'].Pads() if p.GetNumber()}
    pin_of = {}                                                       # net -> XIAO pin, by the controller pad it reaches
    for pad, n in u1.items():
        if n and pad in XIAO: pin_of.setdefault(n, set()).add(XIAO[pad])
    bad = []

    # keys, in the order the map lists them: the top three rows left to right, then the thumb row left to right (on the
    # right half that starts from the inboard thumb's column)
    sw = [f for r, f in fps.items() if re.fullmatch(r'SW\d+', r)]
    xs = sorted({round(pcbnew.ToMM(f.GetPosition().x), 1) for f in sw})
    bycol = {i: sorted((f for f in sw if round(pcbnew.ToMM(f.GetPosition().x), 1) == x), key=lambda f: f.GetPosition().y)
             for i, x in enumerate(xs)}
    grid = {}
    for c, ks in bycol.items():
        for r, f in enumerate(ks): grid[(3 if r >= 3 or len(ks) == 1 else r, c)] = f
    order = [grid[k] for k in sorted(grid, key=lambda k: (k[0], k[1]))]
    if len(order) != len(mine):
        bad.append(f'the board has {len(order)} keys, the firmware map {len(mine)} for the {half} half')

    diodes = [f for r, f in fps.items() if re.fullmatch(r'D\d+', r)]
    seen = {}
    for f, want in zip(order, mine):
        ref, col = f.GetReference(), net(f.GetReference(), '1')
        own = net(ref, '2')
        ds = [d for d in diodes if own in (net(d.GetReference(), '1'), net(d.GetReference(), '2'))]
        if len(ds) != 1:
            bad.append(f'{ref}: {len(ds)} diodes on its own net {own}'); continue
        d = ds[0].GetReference()
        cathode, anode = net(d, '1'), net(d, '2')                     # KiCad's SOD-123: pad 1 is the cathode
        if direction == 'col2row' and anode != own:
            bad.append(f'{ref}: diode {d} points the wrong way for col2row (cathode on {cathode}, anode on {anode})'); continue
        row = cathode
        cp, rp = pin_of.get(col, set()), pin_of.get(row, set())
        if len(cp) != 1 or len(rp) != 1:
            bad.append(f'{ref}: column {col} reaches {sorted(cp) or "no pin"}, row {row} reaches {sorted(rp) or "no pin"}'); continue
        cp, rp = next(iter(cp)), next(iter(rp))
        if cp not in cols or rp not in rows:
            bad.append(f'{ref}: {cp} is not a column pin or {rp} is not a row pin in the firmware'); continue
        got = (rows.index(rp), cols.index(cp) + offset)
        if got != want:
            bad.append(f'{ref} at the map\'s RC{want}: the board scans it at RC{got} (column {cp}, row {rp})')
        if got in seen: bad.append(f'{ref} and {seen[got]} both scan at RC{got}')
        seen[got] = ref

    # the sensor (SOT-23: 1 supply, 2 output, 3 ground), its pull-up and capacitor; battery; reset: no button, the
    # controller's reset pad 21 alone on its net, a bare ground pad on the bottom layer within 3 mm of it (tweezers, from below)
    V3, GND, HALL = u1['12'], u1['13'], u1['11']
    p21 = next(p for p in fps['U1'].Pads() if p.GetNumber() == '21')
    on_rst = [(f.GetReference(), p.GetNumber()) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == p21.GetNetname()]
    tp = fps.get('TP1')
    tp_pad = next(iter(tp.Pads()), None) if tp else None
    near = tp_pad is not None and (tp_pad.GetPosition() - p21.GetPosition()).EuclideanNorm() <= pcbnew.FromMM(3.0)
    checks = [
        ('sensor output on D10', net('U2', '2') == HALL), ('sensor supply on 3V3', net('U2', '1') == V3),
        ('sensor ground', net('U2', '3') == GND),
        (f'the {half} sensor answers a {ONE_POLE[half][0]} pole ({ONE_POLE[half][1]})', fps['U2'].GetValue() == ONE_POLE[half][1]), ('pull-up R1 from the sensor output to 3V3', {net('R1', '1'), net('R1', '2')} == {V3, HALL}),
        ('capacitor C1 across 3V3 and ground', {net('C1', '1'), net('C1', '2')} == {V3, GND}),
        ('battery pads on the controller\'s BAT+ pad and ground', {net('BT1', '1'), net('BT1', '2')} == {u1['15'], GND}),
        ('no reset button', not any(r.startswith('SW_RST') for r in fps)),
        ('the controller\'s reset pad alone on its net', on_rst == [('U1', '21')]),
        ('a bare ground pad (TP1) on the bottom layer within 3 mm of the reset pad',
         near and tp_pad.GetNetname() == GND and tp.GetLayer() == pcbnew.B_Cu),
    ]
    bad += [f'not so: {what}' for what, ok in checks if not ok]
    b.BuildConnectivity()
    left_open = b.GetConnectivity().GetUnconnectedCount(True)
    return bad, len(seen), len(checks), left_open


def selftest():
    """A left half generated here matches the firmware; turned round, one diode is found, and two rows swapped at the
    controller are found."""
    import tempfile
    sys.path.insert(0, HERE)
    from somite_gen import Gen
    out = os.path.join(tempfile.mkdtemp(prefix='somite-wiring-'), 'left.kicad_pcb')
    Gen('mikecinq', out, 'left').run(out)
    res = {}
    b = pcbnew.LoadBoard(out); bad, keys, _, _ = check(b, 'left')
    res['the generated left half matches the firmware'] = not bad and keys == 18
    b = pcbnew.LoadBoard(out); d = next(f for f in b.GetFootprints() if f.GetReference() == 'D3')
    p1, p2 = (next(p for p in d.Pads() if p.GetNumber() == n) for n in ('1', '2'))
    n1, n2 = p1.GetNet(), p2.GetNet(); p1.SetNet(n2); p2.SetNet(n1)
    bad = check(b, 'left')[0]
    res['a diode turned round is found (planted)'] = any('D3' in x and 'wrong way' in x for x in bad)
    b = pcbnew.LoadBoard(out); u = next(f for f in b.GetFootprints() if f.GetReference() == 'U1')
    q6, q7 = ([p for p in u.Pads() if p.GetNumber() == n] for n in ('6', '7'))         # the rows R1 and R2 at the controller (each
    m6, m7 = q6[0].GetNet(), q7[0].GetNet()                                             # pad of the number: the footprint has two 7s)
    for p in q6: p.SetNet(m7)
    for p in q7: p.SetNet(m6)
    bad = check(b, 'left')[0]
    res['two rows swapped at the controller are found (planted)'] = any('scans it at RC' in x for x in bad)
    b = pcbnew.LoadBoard(out); tp = next(f for f in b.GetFootprints() if f.GetReference() == 'TP1')
    tp.SetPosition(tp.GetPosition() + pcbnew.VECTOR2I(pcbnew.FromMM(4.0), 0))
    res['the tweezers pad moved 4 mm off is found (planted)'] = any('TP1' in x for x in check(b, 'left')[0])
    b = pcbnew.LoadBoard(out); next(f for f in b.GetFootprints() if f.GetReference() == 'U2').SetValue(ONE_POLE['right'][1])
    res['the other half\'s sensor is found (planted)'] = any('north pole' in x for x in check(b, 'left')[0])
    for name, v in res.items(): print('ok  ' if v else 'FAIL', name)
    return all(res.values())


if __name__ == '__main__':
    if sys.argv[1:2] == ['--selftest']: sys.exit(0 if selftest() else 1)
    board = sys.argv[1]
    half = sys.argv[2] if len(sys.argv) > 2 else 'left'
    assert half in ('left', 'right'), 'half must be left or right'
    bad, n_keys, n_links, left_open = check(pcbnew.LoadBoard(board), half)
    print(f'{os.path.basename(board)} ({half} half): {n_keys} keys checked against firmware/somite.dtsi; '
          f'{n_links} other links; {left_open} links not yet wired in copper')
    for line in bad: print('  ✗', line)
    print('✓ wiring matches the firmware' if not bad else f'✗ {len(bad)} mismatch(es)')
    sys.exit(1 if bad else 0)
