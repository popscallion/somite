"""Generate a Somite case half around a generated board: a top shell and a flat bottom cover.

An early draft that doesn't fit today's board; don't build from it. Its magnets don't meet the board's sleep sensor (the nearest stands
46 mm off), its deck overlaps the USB-C port by 0.06 mm, its cover rests on the solder joints under the board, and only flat keycaps
stay under its rim. Its own check doesn't look for any of these.

  uv run --python 3.12 --with cadquery --with shapely python case/somite_case.py GEOMETRY.json OUTDIR [nylon|aluminium] \
      [rect|follow] [side|screw]
GEOMETRY.json comes from case/board_geometry.py. Writes shell.step, cover.step, shell.stl, cover.stl and case.json
(the numbers that were used, and where the inserts and magnets went) to OUTDIR.

The layout follows Delta Omega's: the board sits in the bottom of an open-bottomed shell, the keys come up through one
opening in its top deck, and the keycaps stay just below the rim, so two halves can rest face to face. Unlike Delta
Omega, nothing screws through the board (the hole it has for a case screw, board_geometry.py's screw_holes, is left empty
here): the shell's outline is the board's outline with its notches filled in, the
filled parts are solid, and a flat cover screws into inserts there and clamps the board from below.
"""
import json, math, os, sys
import cadquery as cq
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union

geo_path, outdir = sys.argv[1], sys.argv[2]
material = sys.argv[3] if len(sys.argv) > 3 else 'nylon'
shape = sys.argv[4] if len(sys.argv) > 4 else 'rect'     # outline: a rounded rectangle (as Delta Omega), or one that follows the keys
fasten = sys.argv[5] if len(sys.argv) > 5 else 'side'    # the cover on the controller's side: inserts in a strip added along it,
                                                         # or one M2 screw through the board inside the tower
geo = json.load(open(geo_path))
os.makedirs(outdir, exist_ok=True)

# Per-material settings: one model, two processes (MJF nylon now, CNC aluminium later)
MATERIAL = {
    'nylon':     {'wall': 2.0, 'deck': 1.5, 'skin': 0.8, 'insert_hole': 4.0, 'insert_wall': 3.0},  # JLC3DP: 3 mm round inserts
    'aluminium': {'wall': 1.2, 'deck': 1.0, 'skin': 0.5, 'insert_hole': 2.5, 'insert_wall': 1.5},  # tapped M3, no insert
}[material]
GAP = 0.25            # board edge to shell, each side
HEIGHT = 7.0          # shell, from the board's underside to the rim (Delta Omega's 7 mm)
COVER = 0.8           # bottom cover thickness
KEYCAP = tuple((geo['keycap_openings'] or {}).get('keycap', (17.5, 16.5)))    # keycap footprint: the board's own; Delta Omega's on a board that doesn't say
KEY_CLEAR = 0.6       # keycap to shell, each side
LEDGE = 1.0           # how far the deck rests on the board's edge where there are no keys
CORNER = 3.0          # outer corner radius, seen from above
EDGE = 1.0            # the rim's outer edge, rounded over
SIDE = 9.0            # width of the strip added along the controller's side (fasten='side'): an insert's 4 mm hole and
                      # 3 mm of wall each side need 10 mm of solid, and the wall gives 2 of it
INSERT_DEPTH = 4.5    # M3 heat-set insert, 4 mm long
MAGNETS = [(8.1, 3.1), (6.1, 2.1), (5.1, 2.1)]   # disc magnet pockets: 8 x 3 mm as Delta Omega specifies, then smaller
                                                # ones where an 8 mm disc does not fit
N_INSERTS, N_MAGNETS = 5, 3
T = geo['thickness']

flip = lambda pts: [(x, -y) for x, y in pts]            # KiCad's y grows toward the front; the model's toward the back
board = Polygon(flip(geo['outline'])).buffer(0)
keys = [(x, -y) for x, y in geo['keys']]
ux, uy = geo['controller'][0], -geo['controller'][1]
back = board.bounds[3]                                  # the back edge, where the USB port faces

pocket = board.buffer(GAP, join_style=2)                # the board's place, from the bottom up to its top face
key_open = unary_union([box(x - KEYCAP[0] / 2 - KEY_CLEAR, y - KEYCAP[1] / 2 - KEY_CLEAR,
                            x + KEYCAP[0] / 2 + KEY_CLEAR, y + KEYCAP[1] / 2 + KEY_CLEAR) for x, y in keys])
inside = unary_union([pocket, key_open])                 # the outer keycaps overhang the board's edge
bx0, by0, bx1, by1 = geo['battery']
inboard = 1 if ux > board.centroid.x else -1             # the side the controller tower is on
tower = box(ux - 10.5, -by1 - 0.5, ux + 10.5, back + GAP)
base = box(*inside.bounds) if shape == 'rect' else inside.buffer(3.0, join_style=1).buffer(-3.0, join_style=1)
strip = None
if fasten == 'side':                                     # a strip along the tower's outer side, as tall as the tower
    edge_x = inside.bounds[2] if inboard > 0 else inside.bounds[0]
    sx0, sx1 = sorted((edge_x, edge_x + inboard * SIDE))
    sy0, sy1 = base.bounds[1::2] if shape == 'rect' else tower.bounds[1::2]
    strip = box(sx0, sy0, sx1, sy1)
    base = unary_union([base, strip])
outer = base.buffer(MATERIAL['wall'], join_style=2).buffer(-CORNER).buffer(CORNER)
inner = outer.buffer(-MATERIAL['wall'])
# parts the deck's ledge must not come down on: the controller with its USB socket (21 x 17.8 module, socket 1.3 mm
# past its back end), the battery
parts = unary_union([box(ux - 9.4, uy - 11.0, ux + 9.4, uy + 12.3), box(bx0 - 0.5, -by1 - 0.5, bx1 + 0.5, -by0 + 0.5)])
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

R_INS = MATERIAL['insert_hole'] / 2 + MATERIAL['insert_wall']
side = spread(solid.intersection(strip.buffer(MATERIAL['wall'])), 2, R_INS) if strip is not None else []
inserts = side + spread(solid, N_INSERTS - len(side), R_INS, avoid=side)
# fasten='screw': an M2 screw up through the cover and the board into a boss under the deck, between the controller
# and the battery; that gap is about 3 mm on the board as generated, so the board would need the battery moved
# forward to give the screw its 4.5 mm clear ring (shown here as a proposal; the fit check reports the clash)
screws = [(round(ux, 2), round((uy - 10.5 + -by0) / 2, 2))] if fasten == 'screw' else []
magnets = []                                                  # (x, y, pocket diameter, pocket depth)
room = solid.difference(unary_union([Point(p).buffer(MATERIAL['insert_hole'] / 2 + 1.0) for p in inserts + screws]))
for dia, depth in MAGNETS:
    found = spread(room, N_MAGNETS - len(magnets), dia / 2 + 1.0, avoid=inserts + [m[:2] for m in magnets])
    magnets += [(x, y, dia, depth) for x, y in found]
    room = room.difference(unary_union([Point(p).buffer(dia / 2 + 1.0) for p in found]))
    if len(magnets) >= N_MAGNETS: break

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
try:                                                           # round over the rim's outer edge
    shell = shell.faces('>Z').edges().fillet(EDGE)
    edge_kind = 'rounded'
except Exception:                                              # outlines of many short segments: a 45-degree band instead
    ring = list(outer.exterior.coords)[:-1]
    band = cq.Workplane('XY').workplane(offset=HEIGHT - EDGE).polyline(ring).close().extrude(EDGE, taper=45)
    shell = prism(outer, 0, HEIGHT - EDGE).union(band)
    edge_kind = 'chamfered'
shell = shell.cut(prism(pocket, -0.1, T))                      # the board
shell = shell.cut(prism(cavity, T - 0.01, top))                # parts on the board
shell = shell.cut(prism(key_open.intersection(inner), top - 0.01, HEIGHT + 0.1))   # keys up through the deck
# the deck is 0.5 mm thinner over the controller: its USB socket's top is estimated at 4.2 mm above the board
shell = shell.cut(prism(box(ux - 9.4, uy - 11.0, ux + 9.4, uy + 12.3).intersection(inner), top - 0.01, top + 0.5))
for x, y in inserts:
    shell = shell.cut(cq.Workplane('XY').center(x, y).circle(MATERIAL['insert_hole'] / 2).extrude(INSERT_DEPTH))
for x, y in screws:                                            # boss from the board's top face up to the deck, M2 thread-forming
    shell = shell.union(cq.Workplane('XY').workplane(offset=T).center(x, y).circle(2.25).extrude(top - T + 0.01))
    shell = shell.cut(cq.Workplane('XY').workplane(offset=T - 0.01).center(x, y).circle(0.85).extrude(3.5))
for x, y, dia, depth in magnets:                               # from below, the magnet at the top under a thin skin
    shell = shell.cut(cq.Workplane('XY').center(x, y).circle(dia / 2).extrude(HEIGHT - MATERIAL['skin']))

# USB-C: the controller's port sits at its back end, about 4.2 mm above the board's underside (board 1.6, module
# board about 1.0, half the 3.2 mm socket). A notch through the back wall, open to the top, rounded at the bottom
usb_w, usb_z = 11.0, T + 1.0 + 1.6
wall_y = back + GAP + MATERIAL['wall'] / 2
notch = cq.Workplane('XY').box(usb_w, MATERIAL['wall'] + 2, HEIGHT + 4).translate((ux, wall_y, usb_z - 2.8 + (HEIGHT + 4) / 2))
shell = shell.cut(notch.edges('|Y').fillet(2.0))
# a 0.8 mm chamfered lead-in around the notch on the outside face
outside = back + GAP + MATERIAL['wall']
lead = (cq.Workplane('XZ', origin=(0, outside + 0.01, 0)).center(ux, usb_z + 2.0).rect(usb_w + 1.6, 12.0)
        .workplane(offset=0.81).rect(usb_w, 12.0).loft())
shell = shell.cut(lead)

cover = prism(outer, -COVER, 0)
for x, y in inserts:
    cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(x, y).circle(1.6).extrude(COVER + 0.2))
for x, y in screws:
    cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(x, y).circle(1.1).extrude(COVER + 0.2))
# relief under each switch's soldered contacts (its slot, with 1 mm around) so the joints do not hold the cover off
for x, y in keys:
    cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(x + 0.6, y - 3.95).rect(8.0, 5.2).extrude(COVER + 0.2))
# and under the controller's two underside joints (battery and reset), through its window
cover = cover.cut(cq.Workplane('XY').workplane(offset=-COVER - 0.1).center(ux - 0.5, uy + 2.2).rect(10.0, 9.0).extrude(COVER + 0.2))

for name, part in (('shell', shell), ('cover', cover)):
    cq.exporters.export(part, os.path.join(outdir, f'{name}.step'))
    cq.exporters.export(part, os.path.join(outdir, f'{name}.stl'), tolerance=0.05, angularTolerance=0.2)
info = {'material': material, 'outline': shape, 'fasten': fasten, 'edge': edge_kind, 'screws': screws, **MATERIAL, 'height': HEIGHT, 'cover': COVER, 'gap': GAP,
        'outline_mm': [round(outer.bounds[2] - outer.bounds[0], 1), round(outer.bounds[3] - outer.bounds[1], 1)],
        'inserts': inserts, 'magnets': magnets, 'shell_volume_mm3': round(shell.val().Volume()),
        'cover_volume_mm3': round(cover.val().Volume()),
        'plan': {k: [[round(x, 2), round(y, 2)] for x, y in g.exterior.coords]       # 2D outlines, for drawings
                 for k, g in (('outer', outer), ('board', board))},
        'plan_keys': [[[round(x, 2), round(y, 2)] for x, y in g.exterior.coords]
                      for g in ([key_open] if key_open.geom_type == 'Polygon' else list(key_open.geoms))],
        'controller': [ux, uy], 'battery_box': [bx0, -by1, bx1, -by0]}
json.dump(info, open(os.path.join(outdir, 'case.json'), 'w'), indent=1)
print(json.dumps(info))
