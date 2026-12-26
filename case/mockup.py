"""Stand-in solids for the board and its parts, in the case's coordinates, and a fit check against a generated shell.

  uv run --python 3.12 --with cadquery --with shapely python case/mockup.py GEOMETRY.json CASEDIR
Writes <part>.stl into CASEDIR for each stand-in and prints any overlap with CASEDIR/shell.step and cover.step.
Sizes are block outlines, measured where a source exists (switch: Kailh's 3D model, 13.5 x 13 x 3.43 mm above the
board; controller: Seeed's 21 x 17.8 mm module) and estimated where none does (keycap 1.2 mm thick, module 2.2 mm
tall with a 3.2 mm socket, battery cell with its protection board 12.5 x 35 x 3.45 mm).
"""
import json, os, sys
import cadquery as cq
from shapely.geometry import Polygon

geo, casedir = json.load(open(sys.argv[1])), sys.argv[2]
T = geo['thickness']
flip = lambda pts: [(x, -y) for x, y in pts]
blk = lambda cx, cy, w, d, z0, h: cq.Workplane('XY').workplane(offset=z0).center(cx, cy).rect(w, d).extrude(h)

def union(parts):
    out = parts[0]
    for p in parts[1:]: out = out.union(p)
    return out

board = Polygon(flip(geo['outline'])).buffer(0)
keys = [(x, -y) for x, y in geo['keys']]
ux, uy = geo['controller'][0], -geo['controller'][1]
bx0, by0, bx1, by1 = geo['battery']
SW_H, CAP_H = 3.43, 1.2
CAP = (geo['keycap_openings'] or {}).get('keycap', (17.5, 16.5))      # the board's own; Delta Omega's on a board that doesn't say
parts = {
    'pcb': cq.Workplane('XY').polyline(list(board.exterior.coords)[:-1]).close().extrude(T),
    'switches': union([blk(x, y, 13.5, 13.0, T, SW_H) for x, y in keys]),
    'keycaps': union([blk(x, y, *CAP, T + SW_H, CAP_H) for x, y in keys]),
    # module: its USB end (the back) is 10.5 mm behind its centre; the socket sticks out about 1.3 mm past that end
    'controller': blk(ux, uy, 17.8, 21.0, T, 2.2).union(blk(ux, uy + 10.5 - 3.4, 9.0, 7.5 + 1.3, T + 1.0, 3.2)),
    'battery': blk((bx0 + bx1) / 2, -(by0 + by1) / 2, 12.5, 35.0, T, 3.45),
}
shell = cq.importers.importStep(os.path.join(casedir, 'shell.step'))
cover = cq.importers.importStep(os.path.join(casedir, 'cover.step'))
clashes = []
for name, solid in parts.items():
    cq.exporters.export(solid, os.path.join(casedir, f'{name}.stl'), tolerance=0.05, angularTolerance=0.3)
    for cname, c in (('shell', shell), ('cover', cover)):
        v = solid.val().intersect(c.val()).Volume()
        if v > 0.01: clashes.append(f'{name} overlaps the {cname} by {v:.2f} mm3')
top = max(T + SW_H + CAP_H, 0)
print(f'keycap tops {top:.2f} mm above the board underside; the rim is the shell\'s height')
print('\n'.join(clashes) if clashes else 'no overlaps between the stand-ins and the shell or cover')
