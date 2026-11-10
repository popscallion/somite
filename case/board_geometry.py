"""Export what the case is built around from a generated board: outline, keys, controller, battery, reset button.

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
geo = {
    'board': src, 'thickness': round(mm(b.GetDesignSettings().GetBoardThickness()), 3),
    'outline': outline, 'keys': keys, 'battery': battery,
    'controller': P(fps['U1'].GetPosition()), 'reset': P(fps['SW_RST1'].GetPosition()),
    'sensor': P(fps['U2'].GetPosition()),
}
json.dump(geo, open(out, 'w'), indent=1)
print(f'{len(outline)} outline points, {len(keys)} keys ->', out)
