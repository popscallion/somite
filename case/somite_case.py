"""Generate a Somite case half around a generated board: a top shell and a flat bottom cover.

  uv run --python 3.12 --with cadquery --with shapely python case/somite_case.py GEOMETRY.json OUTDIR [nylon|aluminium] [rect|hull]
GEOMETRY.json comes from case/board_geometry.py. Writes shell.step, cover.step, shell.stl, cover.stl and case.json
(the numbers that were used, and where the inserts and magnets went) to OUTDIR.

The layout follows Delta Omega's: the board sits in the bottom of an open-bottomed shell, the keys come up through one
opening in its top deck, and the keycaps stay just below the rim, so two halves can rest face to face. Unlike Delta
Omega, nothing screws through the board: the shell's outline is the board's outline with its notches filled in, the
filled parts are solid, and a flat cover screws into inserts there and clamps the board from below.
"""
import json, math, os, sys
import cadquery as cq
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union

geo_path, outdir = sys.argv[1], sys.argv[2]
material = sys.argv[3] if len(sys.argv) > 3 else 'nylon'
shape = sys.argv[4] if len(sys.argv) > 4 else 'rect'     # outline: a rounded rectangle (as Delta Omega) or the board's hull
geo = json.load(open(geo_path))
os.makedirs(outdir, exist_ok=True)

# Per-material settings: one model, two processes (MJF nylon now, CNC aluminium later)
MATERIAL = {
    'nylon':     {'wall': 2.0, 'deck': 1.5, 'skin': 0.8, 'insert_hole': 4.0, 'insert_wall': 2.5},
    'aluminium': {'wall': 1.2, 'deck': 1.0, 'skin': 0.5, 'insert_hole': 2.5, 'insert_wall': 1.5},  # tapped M3, no insert
}[material]
GAP = 0.25            # board edge to shell, each side
HEIGHT = 7.0          # shell, from the board's underside to the rim (Delta Omega's 7 mm)
COVER = 0.8           # bottom cover thickness
KEYCAP = (17.5, 16.5) # keycap footprint
KEY_CLEAR = 0.6       # keycap to shell, each side
LEDGE = 1.0           # how far the deck rests on the board's edge where there are no keys
CORNER = 2.0          # outer corner radius
INSERT_DEPTH = 4.5    # M3 heat-set insert, 4 mm long
MAGNET = (8.1, 3.1)   # pocket for an 8 x 3 mm disc magnet, as Delta Omega specifies
N_INSERTS, N_MAGNETS = 5, 3
T = geo['thickness']

flip = lambda pts: [(x, -y) for x, y in pts]            # KiCad's y grows toward the front; the model's toward the back
board = Polygon(flip(geo['outline'])).buffer(0)
keys = [(x, -y) for x, y in geo['keys']]
ux, uy = geo['controller'][0], -geo['controller'][1]
rx, ry = geo['reset'][0], -geo['reset'][1]
back = board.bounds[3]                                  # the back edge, where the USB port and reset button face

pocket = board.buffer(GAP, join_style=2)                # the board's place, from the bottom up to its top face
key_open = unary_union([box(x - KEYCAP[0] / 2 - KEY_CLEAR, y - KEYCAP[1] / 2 - KEY_CLEAR,
                            x + KEYCAP[0] / 2 + KEY_CLEAR, y + KEYCAP[1] / 2 + KEY_CLEAR) for x, y in keys])
inside = unary_union([pocket, key_open])                 # the outer keycaps overhang the board's edge
base = box(*inside.bounds) if shape == 'rect' else inside.convex_hull
outer = base.buffer(MATERIAL['wall'], join_style=2).buffer(-CORNER).buffer(CORNER)
inner = outer.buffer(-MATERIAL['wall'])
# parts the deck's ledge must not come down on: the controller with its USB socket (21 x 17.8 module, socket 1.3 mm
# past its back end), the reset button at the back edge, the battery
bx0, by0, bx1, by1 = geo['battery']
parts = unary_union([box(ux - 9.4, uy - 11.0, ux + 9.4, uy + 12.3), box(rx - 2.5, ry - 2.0, rx + 2.5, back + GAP),
                     box(bx0 - 0.5, -by1 - 0.5, bx1 + 0.5, -by0 + 0.5)])
cavity = unary_union([board.buffer(-LEDGE), key_open, parts.intersection(pocket)]).intersection(inner)
solid = outer.difference(pocket).difference(cavity)                          # full height: the filled-in notches

def spread(region, n, r, avoid=()):
    """n points at least r inside region, chosen far from each other and from avoid (greedy, on a 0.5 mm grid)."""
    ok = region.buffer(-r)
    if ok.is_empty: return []
    x0, y0, x1, y1 = ok.bounds
    cand = [Point(x0 + i * 0.5, y0 + j * 0.5) for i in range(int((x1 - x0) / 0.5) + 1) for j in range(int((y1 - y0) / 0.5) + 1)]
    cand = [p for p in cand if ok.contains(p)]
    chosen = [Point(p) for p in avoid]
    out = []
    for _ in range(n):
        if not cand: break
        best = max(cand, key=lambda p: min(p.distance(q) for q in chosen) if chosen else p.distance(board.centroid))
        chosen.append(best); out.append((round(best.x, 2), round(best.y, 2)))
        cand = [p for p in cand if p.distance(best) > 2 * r]
    return out

inserts = spread(solid, N_INSERTS, MATERIAL['insert_hole'] / 2 + MATERIAL['insert_wall'])
magnets = spread(solid.difference(unary_union([Point(p).buffer(MATERIAL['insert_hole'] / 2 + 1.0) for p in inserts])),
                 N_MAGNETS, MAGNET[0] / 2 + 1.0, avoid=inserts)

def prism(poly, z0, z1):
    """Extrude a shapely polygon (holes included) between two heights."""
    polys = [poly] if poly.geom_type == 'Polygon' else list(poly.geoms)
    out = None
    for p in polys:
        w = cq.Workplane('XY').workplane(offset=z0).polyline(list(p.exterior.coords)[:-1]).close().extrude(z1 - z0)
        for h in p.interiors:
            w = w.cut(cq.Workplane('XY').workplane(offset=z0).polyline(list(h.coords)[:-1]).close().extrude(z1 - z0))
        out = w if out is None else out.union(w)
    return out

top = HEIGHT - MATERIAL['deck']
shell = prism(outer, 0, HEIGHT)
shell = shell.cut(prism(pocket, -0.1, T))                      # the board
shell = shell.cut(prism(cavity, T - 0.01, top))                # parts on the board
shell = shell.cut(prism(key_open.intersection(inner), top - 0.01, HEIGHT + 0.1))   # keys up through the deck
# the deck is 0.5 mm thinner over the controller: its USB socket's top is estimated at 4.2 mm above the board
shell = shell.cut(prism(box(ux - 9.4, uy - 11.0, ux + 9.4, uy + 12.3).intersection(inner), top - 0.01, top + 0.5))
for x, y in inserts:
    shell = shell.cut(cq.Workplane('XY').center(x, y).circle(MATERIAL['insert_hole'] / 2).extrude(INSERT_DEPTH))
for x, y in magnets:                                           # from below, the magnet at the top under a thin skin
    shell = shell.cut(cq.Workplane('XY').center(x, y).circle(MAGNET[0] / 2).extrude(HEIGHT - MATERIAL['skin']))

# USB-C: the controller's port sits at its back end, about 4.2 mm above the board's underside (board 1.6, module
# board about 1.0, half the 3.2 mm socket). A notch through the back wall, open to the top, rounded at the bottom
usb_w, usb_z = 11.0, T + 1.0 + 1.6
wall_y = back + GAP + MATERIAL['wall'] / 2
notch = cq.Workplane('XY').box(usb_w, MATERIAL['wall'] + 2, HEIGHT + 4).translate((ux, wall_y, usb_z - 2.8 + (HEIGHT + 4) / 2))
shell = shell.cut(notch.edges('|Y').fillet(2.0))
# reset button: pushed from the back through a 2 mm hole, the button about 0.8 mm above the board's top face
shell = shell.cut(cq.Workplane('XZ').workplane(offset=-(wall_y + MATERIAL['wall'])).center(rx, T + 0.8).circle(1.0)
                  .extrude(MATERIAL['wall'] + 2))

cover = prism(outer, -COVER, 0)
for x, y in inserts:
    cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(x, y).circle(1.6).extrude(COVER + 0.2))
# relief under each switch's soldered contacts (its slot, with 1 mm around) so the joints do not hold the cover off
for x, y in keys:
    cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(x + 0.6, y - 3.95).rect(8.0, 5.2).extrude(COVER + 0.2))
# and under the controller's two underside joints (battery and reset), through its window
cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(ux - 0.5, uy + 2.2).rect(10.0, 9.0).extrude(COVER + 0.2))

for name, part in (('shell', shell), ('cover', cover)):
    cq.exporters.export(part, os.path.join(outdir, f'{name}.step'))
    cq.exporters.export(part, os.path.join(outdir, f'{name}.stl'), tolerance=0.05, angularTolerance=0.2)
info = {'material': material, 'outline': shape, **MATERIAL, 'height': HEIGHT, 'cover': COVER, 'gap': GAP,
        'outline_mm': [round(outer.bounds[2] - outer.bounds[0], 1), round(outer.bounds[3] - outer.bounds[1], 1)],
        'inserts': inserts, 'magnets': magnets, 'shell_volume_mm3': round(shell.val().Volume()),
        'cover_volume_mm3': round(cover.val().Volume())}
json.dump(info, open(os.path.join(outdir, 'case.json'), 'w'), indent=1)
print(json.dumps(info))
