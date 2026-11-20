"""Export what the case is built around from a generated board: outline, keys, controller, battery, reset button,
and the keycap-opening rule its back edge was drawn from.

Run with KiCad's own Python:
  "$KICAD_PY" case/board_geometry.py BOARD.kicad_pcb OUT.json
Coordinates in mm, KiCad's (y grows toward the front of the keyboard, away from the USB port).
"""
import json, sys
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
geo = {
    'board': src, 'thickness': round(mm(b.GetDesignSettings().GetBoardThickness()), 3),
    'outline': outline, 'keys': keys, 'battery': battery,
    'controller': P(fps['U1'].GetPosition()), 'reset': P(fps['SW_RST1'].GetPosition()),
    'sensor': P(fps['U2'].GetPosition()), 'keycap_openings': rule,
}
json.dump(geo, open(out, 'w'), indent=1)
print(f'{len(outline)} outline points, {len(keys)} keys ->', out)
