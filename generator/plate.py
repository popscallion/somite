"""The plate that closes a half from below, as a circuit board with no copper: a black board 1.0 mm thick with an outline, a window
and four countersunk holes.

Run with KiCad's own Python:
    "$KICAD_PY" generator/plate.py OUT.kicad_pcb [left|right]
    "$KICAD_PY" generator/plate.py --selftest

The shape is in plate.json, taken from the case. The two halves' outlines are mirror images, but not one plate turned over: the
countersinks are on the outside only, so a left plate turned over has them on the inside. Each half has its own file.

The plate lies under the keyboard's board in the same place and seen the same way, from above, so the outside, where the screws go in, is
the file's bottom. A board file can't say what a countersink is, and board houses ask for it in words and a picture: a circle as
wide as each countersink stands on User.Drawings with which half it is, the side and the sizes, turned to be read from below.
"""
import json, math, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from somite_gen import fixed_ids          # noqa: E402  (the same file on every run, as the boards)
MM = pcbnew.FromMM
LEFT_UNDER = 0.2      # mm of board under a countersink: a board house asks for more than this
RIM = 0.5             # mm from a countersink's rim to the plate's edge or window, at least


def V(x, y): return pcbnew.VECTOR2I(MM(x), MM(y))


def shape(half, path=None):
    """plate.json's numbers for a half: the right's x turned over."""
    s = json.load(open(path or os.path.join(HERE, 'plate.json')))
    s['half'] = half
    if half == 'left': return s
    t = lambda r: [[-x, y] for x, y in r]
    return {**s, 'outline': t(s['outline']), 'windows': [t(r) for r in s['windows']], 'holes': t(s['holes'])}


def far(q, ring):
    """mm from a point to a closed line of points."""
    out = math.inf
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = x1 - x0, y1 - y0; k = max(0.0, min(1.0, ((q[0] - x0) * dx + (q[1] - y0) * dy) / (dx * dx + dy * dy or 1)))
        out = min(out, math.dist(q, (x0 + k * dx, y0 + k * dy)))
    return out


def faults(s):
    """What a board house could not make of it, in words."""
    left = s['thickness'] - (s['head'] - s['hole']) / 2 / math.tan(math.radians(s['angle'] / 2)); out = []
    if left <= LEFT_UNDER + 1e-9: out.append(f'{left:.2f} mm of board left under a countersink')
    for q in s['holes']:
        d = min(far(q, r) for r in [s['outline'], *s['windows']]) - s['head'] / 2
        if d < RIM: out.append(f'the countersink at ({q[0]:.1f}, {q[1]:.1f}) is {d:.2f} mm from an edge')
    return out


def draw(s, out):
    bad = faults(s)
    if bad: raise SystemExit('plate: ' + '; '.join(bad))
    b = pcbnew.NewBoard(out); b.SetCopperLayerCount(2); b.GetDesignSettings().SetBoardThickness(MM(s['thickness']))
    for ring in [s['outline'], *s['windows']]:
        for p, q in zip(ring, ring[1:] + ring[:1]):
            g = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_SEGMENT); g.SetStart(V(*p)); g.SetEnd(V(*q)); g.SetLayer(pcbnew.Edge_Cuts); g.SetWidth(MM(0.1)); b.Add(g)
    for i, (x, y) in enumerate(s['holes'], 1):
        f = pcbnew.FOOTPRINT(b); f.SetReference(f'H{i}'); f.SetPosition(V(x, y)); f.Reference().SetVisible(False); f.Value().SetVisible(False)
        f.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
        p = pcbnew.PAD(f); p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH); p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        p.SetSize(pcbnew.F_Cu, V(s['hole'], s['hole'])); p.SetDrillSize(V(s['hole'], s['hole'])); p.SetLayerSet(pcbnew.PAD.UnplatedHoleMask()); p.SetPosition(V(x, y)); f.Add(p)
        b.Add(f)
        c = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_CIRCLE); c.SetCenter(V(x, y)); c.SetEnd(V(x + s['head'] / 2, y)); c.SetLayer(pcbnew.Dwgs_User); c.SetWidth(MM(0.15)); b.Add(c)
    xs, ys = [q[0] for q in s['outline']], [q[1] for q in s['outline']]
    q = pcbnew.PCB_TEXT(b); q.SetText(f'{s["half"].upper()} HALF'); q.SetPosition(V((min(xs) + max(xs)) / 2, min(ys) + 9)); q.SetLayer(pcbnew.Dwgs_User); q.SetTextSize(V(6, 6)); q.SetTextThickness(MM(0.8)); q.SetMirrored(True); b.Add(q)
    words = ('SEEN FROM BELOW: THE COUNTERSINKS ARE ON THIS SIDE', f'{len(s["holes"])} countersinks, {s["head"]:g} mm across at the face, {s["angle"]:g} degrees', f'on {s["hole"]:g} mm holes, not plated', f'Board {s["thickness"]:.1f} mm thick, no copper')
    for k, t in enumerate(words):
        q = pcbnew.PCB_TEXT(b); q.SetText(t); q.SetPosition(V((min(xs) + max(xs)) / 2, min(ys) + 18 + 5 * k)); q.SetLayer(pcbnew.Dwgs_User); q.SetTextSize(V(2, 2)); q.SetTextThickness(MM(0.25)); q.SetMirrored(True); b.Add(q)
    fixed_ids(b); pcbnew.SaveBoard(out, b)


def selftest():
    import tempfile
    res, s = {}, shape('left')
    res['plate: both halves\' plates can be made, and the right is the left mirrored'] = faults(s) == faults(shape('right')) == [] and sorted(-x for x, _ in shape('right')['holes']) == sorted(x for x, _ in s['holes'])
    res['plate: the same countersink in a board 0.8 thick is refused (planted)'] = any('left under' in q for q in faults({**s, 'thickness': 0.8}))
    x, y = s['holes'][0]; near = min(s['outline'], key=lambda q: math.dist(q, (x, y)))
    res['plate: a hole moved to the edge is refused (planted)'] = any('from an edge' in q for q in faults({**s, 'holes': [near, *s['holes'][1:]]}))
    with tempfile.TemporaryDirectory() as td:
        try: draw({**s, 'thickness': 0.8}, os.path.join(td, 'x.kicad_pcb')); why = ''
        except SystemExit as e: why = str(e)
        res['plate: and no file is written for it'] = 'left under' in why and not os.path.exists(os.path.join(td, 'x.kicad_pcb'))
        f, g = os.path.join(td, 'one.kicad_pcb'), os.path.join(td, 'two.kicad_pcb'); draw(s, f); draw(s, g)
        res['plate: drawn twice, the same file'] = open(f).read() == open(g).read()
        got = []
        for half in ('left', 'right'):
            f = os.path.join(td, half + '.kicad_pcb'); draw(shape(half), f); b = pcbnew.LoadBoard(f); e = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(e, False)
            pads = [p for q in b.GetFootprints() for p in q.Pads()]
            got.append(e.OutlineCount() == 1 and e.HoleCount(0) == 1 and len(pads) == 4 and all(p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and p.GetDrillSize().x == MM(2.6) for p in pads) and len(b.GetTracks()) == 0 and pcbnew.ToMM(b.GetDesignSettings().GetBoardThickness()) == 1.0)
        res['plate: each file holds one outline with its window, four bare holes, no copper, 1.0 thick'] = got == [True, True]
    for k, v in res.items(): print('ok  ' if v else 'FAIL', k)
    sys.exit(0 if all(res.values()) else 1)


if __name__ == '__main__':
    if sys.argv[1:] == ['--selftest']: selftest()
    half = sys.argv[2] if len(sys.argv) > 2 else 'left'
    assert half in ('left', 'right'), 'half must be left or right'
    draw(shape(half), sys.argv[1]); print('wrote', sys.argv[1])
