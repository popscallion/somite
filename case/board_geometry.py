"""Export what the case is built around from a generated board: outline, keys, controller, battery, sleep sensor, every
part on either side (its courtyard and pads), and the keycap-opening rule its back edge was drawn from. (There is no reset button: reset and the bootloader come from
the keymap, and the controller's reset pad is reached from below with the cover off.)

Run with KiCad's own Python:
  "$KICAD_PY" case/board_geometry.py BOARD.kicad_pcb OUT.json
Coordinates in mm, KiCad's (y grows toward the front of the keyboard, away from the USB port). The file records where
the board came from ('source'): this repository's commit, whether the generator, firmware or case files had changes not
yet committed, and the board file's hash.
"""
import hashlib, json, os, subprocess, sys
import pcbnew

src, out = sys.argv[1], sys.argv[2]
b = pcbnew.LoadBoard(src)
mm = pcbnew.ToMM
P = lambda v: [round(mm(v.x), 4), round(mm(v.y), 4)]

outl = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(outl, False)
o = outl.Outline(0)
outline = [P(o.CPoint(i)) for i in range(o.PointCount())]
fps = {f.GetReference(): f for f in b.GetFootprints()}
keys = [P(f.GetPosition()) for r, f in sorted(fps.items()) if r.startswith('SW') and r[2:].isdigit()]
battery = None
for d in b.GetDrawings():                                 # the battery pocket is the generator's rectangle on F.Fab
    if d.GetLayer() == pcbnew.F_Fab and d.GetShape() == pcbnew.SHAPE_T_RECT:
        battery = P(d.GetStart()) + P(d.GetEnd())
# the keycap-opening rule the board's back edge was drawn from (somite_gen.py, add_outline); None on a board drawn
# before the generator saved it, so a case can refuse a board whose edge it can't vouch for
props = {str(k): str(v) for k, v in b.GetProperties().items()}
rule = json.loads(props['somite_keycap_openings']) if 'somite_keycap_openings' in props else None
# the outline before its corners were rounded: the board's straight edges, each corner's point and the radius the
# generator rounded it with (somite_gen.py, round_once), so a case can draw from the edges themselves; None on a board
# drawn before the generator saved it
sharp = json.loads(props['somite_outline_sharp']) if 'somite_outline_sharp' in props else None


def part(f):
    """One footprint as the case models it: its reference, footprint name, side, place and turn, courtyard rings (the
    part's body and the room to place and solder it, IPC-7351; none when the footprint draws none) and each pad's or
    hole's box."""
    top = f.GetLayer() == pcbnew.F_Cu
    f.BuildCourtyardCaches()
    cy = f.GetCourtyard(pcbnew.F_CrtYd if top else pcbnew.B_CrtYd)
    rings = [[P(cy.Outline(i).CPoint(j)) for j in range(cy.Outline(i).PointCount())] for i in range(cy.OutlineCount())]
    box = lambda bb: [round(mm(bb.GetLeft()), 4), round(mm(bb.GetTop()), 4), round(mm(bb.GetRight()), 4), round(mm(bb.GetBottom()), 4)]
    return {'ref': f.GetReference(), 'footprint': str(f.GetFPID().GetLibItemName()), 'side': 'top' if top else 'bottom',
            'at': P(f.GetPosition()), 'deg': round(f.GetOrientationDegrees(), 4), 'courtyard': rings, 'pads': [box(p.GetBoundingBox()) for p in f.Pads()]}


holes = [r for r in sorted(fps) if r.startswith('H') and r[1:].isdigit()]        # (the generator's names for them: H1 ...)

def joints(f, near=1.2):
    """Where a footprint is soldered through the board, so where solder can stand below it: a box round each of its plated holes' pads, those
    within `near` of each other (a switch's two contacts) in one."""
    out = []
    for p in f.Pads():
        if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH: continue
        b = p.GetBoundingBox(); q = [mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom())]
        for o in [o for o in out if q[0] - near < o[2] and o[0] < q[2] + near and q[1] - near < o[3] and o[1] < q[3] + near]:
            out.remove(o); q = [min(q[0], o[0]), min(q[1], o[1]), max(q[2], o[2]), max(q[3], o[3])]
        out.append(q)
    return [[round(v, 4) for v in q] for q in out]


geo = {
    'board': src, 'thickness': round(mm(b.GetDesignSettings().GetBoardThickness()), 3),
    'outline': outline, 'outline_sharp': sharp, 'keys': keys, 'battery': battery,
    'controller': P(fps['U1'].GetPosition()), 'sensor': P(fps['U2'].GetPosition()), 'keycap_openings': rule,
    # the holes for the case's screws: each one's center and diameter
    'screw_holes': [P(fps[r].GetPosition()) + [round(mm(next(iter(fps[r].Pads())).GetDrillSize().x), 3)] for r in holes],
    # where solder stands below the board: [reference, box]
    'joints': [[r, q] for r, f in sorted(fps.items()) for q in joints(f)],
    # every footprint on either side but those holes, so a case can model each part it is built around and refuse a board carrying one
    # it has no size for
    'parts': [part(f) for r, f in sorted(fps.items()) if r not in holes],
}
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
git = lambda *a: subprocess.run(['git', '-C', root, *a], capture_output=True, text=True).stdout.strip()
geo['source'] = {'commit': git('rev-parse', '--short=12', 'HEAD'),
                 'changed': bool(git('status', '--porcelain', '--', 'generator', 'firmware', 'case')),
                 'board_sha1': hashlib.sha1(open(src, 'rb').read()).hexdigest()[:12]}
json.dump(geo, open(out, 'w'), indent=1)
print(f'{len(outline)} outline points, {len(keys)} keys ->', out)
