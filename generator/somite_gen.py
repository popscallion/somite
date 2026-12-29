"""Generate a Somite half PCB from a stagger preset.

Run with KiCad's own Python (it carries the pcbnew module):
  "$KICAD_PY" generator/somite_gen.py PRESET OUT.kicad_pcb [left|right]      (left by default)
The switch, controller and battery-pad footprints, the per-key wiring, the left half's column pins
and the board's design settings come from Delta Omega's tested left board (rev 4, hand-solder), so the parts that
are known to work are reused. The footprints are kept unchanged in footprints/somite.pretty (footprints/README.md says
where each came from and under which license), and the design settings in board-settings.kicad_pcb, a board with
nothing else on it. The generator changes some of them as it places them: each key's diode becomes its own SOD-123
part, so the switch's diode pads are removed; the switch's contact pads and locating holes and the copper round the
controller's plated holes are enlarged; the battery pads are spread apart. "Stock" in the comments below means that Delta Omega board, which the repository's history keeps.

The right half is the left half's layout mirrored, but no part is: a switch fits its footprint only one way round,
and the controller stays on top with its USB port at the back. So on the right half the controller's D0-D6 pads face
away from the keys, toward the board edge, and the wiring that reaches them is drawn by its own rules.
"""
import json, math, os, shutil, sys, uuid
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
FPLIB = os.path.join(HERE, 'footprints', 'somite.pretty')       # the footprints kept from the stock board
SETTINGS = os.path.join(HERE, 'board-settings.kicad_pcb')       # the stock board's design settings, on an empty board
PARTS = os.path.join(HERE, 'parts.json')                        # what each part is and who fits it (name_parts)
# The kept footprints, by the library name each carried on the stock board and still carries on the boards written
# here; each is the file in FPLIB named after the part after the colon.
KEPT = {'switch': 'Button_Switch_Keyboard:GENERIC_ULP_HANDSOLDER', 'controller': 'Module:XIAO-nRF52840',
        'battery': 'simple_tht_fp'}
KLIB = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints'
IDS = uuid.UUID('5f0c2a64-6d1e-4c6b-9d55-3a0e1b7c2f18')         # the namespace every item's identifier is derived in (fixed_ids)
MM = pcbnew.FromMM
W = 0.2                      # signal track width, as stock
SCREW_HOLE, SCREW_WEB = 2.5, 1.0          # mm: the hole an M2 screw goes up through, and the board kept between it and the board's edge. 0.25 round the screw: the
                                          # board has 0.35 round it in the case, and at 2.2 the screw pinned one corner while a case printed small
                                          # and a board milled large (each within its maker's limits) closed on the other, 106 mm away
COLS = ['pinky', 'ring', 'middle', 'index', 'inner']

def V(x, y): return pcbnew.VECTOR2I(MM(x), MM(y))

FACING = {'1': 0.74, '2': 0.75}          # mm from a contact's hole to where its copper stops toward the other contact: 0.81 between the two
def reach(pd):
    """Where a switch contact's copper may go on the underside: anywhere on its own side of the line FACING keeps it to."""
    q, far = pd.GetPosition(), MM(5); mate = next(p.GetPosition() for p in pd.GetParentFootprint().Pads() if {p.GetNumber(), pd.GetNumber()} == {'1', '2'} and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
    f = MM(FACING[pd.GetNumber()]); x0, x1 = (q.x - far, q.x + f) if mate.x > q.x else (q.x - f, q.x + far); r = pcbnew.SHAPE_POLY_SET(); r.NewOutline()
    for x, y in ((x0, q.y - far), (x1, q.y - far), (x1, q.y + far), (x0, q.y + far)): r.Append(x, y)
    return r


class Gen:
    def __init__(self, preset, out, half='left'):
        self.s = 1 if half == 'left' else -1     # direction from the outer (pinky) edge toward the controller, in x
        cfg = json.load(open(os.path.join(HERE, 'presets.json')))
        if preset not in cfg['presets']: raise SystemExit(f'no preset {preset!r} in presets.json (it has {", ".join(cfg["presets"])})')
        p = cfg['presets'][preset]
        self.px, self.py = cfg['pitch_x'], cfg['pitch_y']
        self.stag, self.indrop = p['stagger'], p['inboard_thumb_drop']
        src = pcbnew.LoadBoard(SETTINGS)
        # A fresh board with the stock design settings: two copper layers, the stackup, 0.05 mm solder-mask expansion,
        # KiCad's defaults otherwise (the stackup cannot be set from KiCad's Python, so it is copied from a board).
        self.b = pcbnew.NewBoard(out)
        self.b.SetDesignSettings(src.GetDesignSettings()); self.b.SetCopperLayerCount(2)
        # the board-wide minimums from JLC's 2-layer limits (the stock board's minimum clearance was 0); the finer
        # rules that tell vias, plated pads and SMD pads apart are in jlc-2layer.kicad_dru, written beside the board
        ds = self.b.GetDesignSettings()
        for k, v in {'m_MinClearance': 0.10, 'm_TrackMinWidth': 0.15, 'm_ViasMinSize': 0.45, 'm_MinThroughDrill': 0.15,
                     'm_ViasMinAnnularWidth': 0.075, 'm_HoleClearance': 0.2, 'm_HoleToHoleMin': 0.2,
                     'm_CopperEdgeClearance': 0.5, 'm_SilkClearance': 0.15, 'm_MinSilkTextHeight': 1.0,
                     'm_MinSilkTextThickness': 0.15}.items():
            setattr(ds, k, MM(v))
        ds.m_TentViasFront = ds.m_TentViasBack = True    # vias sit under the controller, beside its underside pads
        self.keep = {}                                           # kept footprints, copied fresh for each use
        for k, lib_id in KEPT.items():
            # True: their pads and drawings keep the uuids the library holds, the same on every run
            f = pcbnew.FootprintLoad(FPLIB, lib_id.split(':')[-1], True); f.SetFPIDAsString(lib_id); self.keep[k] = f
        self.nets = {}
        self.outline = []          # rectangles that make up the board

    def load(self, k):
        return pcbnew.FOOTPRINT(self.keep[k])

    def net(self, name):
        if name not in self.nets:
            n = pcbnew.NETINFO_ITEM(self.b, name); self.b.Add(n); self.nets[name] = n
        return self.nets[name]

    def place(self, fp, ref, x, y, rot=0):
        fp.SetReference(ref); fp.SetPosition(V(x, y)); fp.SetOrientationDegrees(rot)
        self.b.Add(fp); return fp

    def track(self, pts, net, layer=pcbnew.F_Cu):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6: continue
            t = pcbnew.PCB_TRACK(self.b); t.SetStart(V(x0, y0)); t.SetEnd(V(x1, y1))
            t.SetWidth(MM(W)); t.SetLayer(layer); t.SetNet(self.net(net)); self.b.Add(t)

    def via(self, x, y, net):
        v = pcbnew.PCB_VIA(self.b); v.SetPosition(V(x, y)); v.SetWidth(MM(0.6)); v.SetDrill(MM(0.3))
        v.SetNet(self.net(net)); self.b.Add(v)

    CY_GAP = 0.1     # mm between the courtyards of two parts placed next to each other by rule: clear of touching
    def below(self, a, b):
        """How far below footprint a's centre footprint b's centre goes for b's courtyard to start CY_GAP below a's (each
        courtyard taken as its bounding box, which holds it). A courtyard is the part with its margin for placing."""
        for f in (a, b): f.BuildCourtyardCaches()
        ab, bb = a.GetCourtyard(pcbnew.F_CrtYd).BBox(), b.GetCourtyard(pcbnew.F_CrtYd).BBox()
        T = pcbnew.ToMM
        return T(ab.GetBottom()) - T(a.GetPosition().y) + self.CY_GAP + T(b.GetPosition().y) - T(bb.GetTop())

    # The controller's chip antenna lies in the module's end away from the USB port, about 1.8 mm off centre toward D0-D6,
    # about 4 mm by 2 mm (Seeed's pinout drawing and 3D model); Seeed gives no keep-out. An estimate: the last 4.5 mm of
    # the 21 mm module is kept clear of copper, between the two rows of edge pads.
    # The area runs ANTENNA_PAST beyond the module's end too (an estimate as well): the antenna sits 0.1 mm inside that end, and
    # the right half's thumb row crossed 0.6 mm outside it.
    XIAO_LEN, ANTENNA_END, ANTENNA_PAST = 21.0, 4.5, 1.9
    def antenna_keepout(self, u):
        """No copper under the controller's antenna: a rule area over the module's last ANTENNA_END, from the inner ends of
        the D0-D6 pads to those of the pads opposite, on both copper layers, forbidding tracks, vias and copper fills. The
        end pads 7 and 8 sit inside that length (Seeed's land pattern), so the tracks that reach them run along their rows,
        outside the area. KiCad's design check enforces it. -> its box over the module (x0, y0, x1, y1), less ANTENNA_PAST"""
        T = pcbnew.ToMM; past = self.ANTENNA_PAST
        edge = [p for p in u.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber() in [str(i) for i in range(1, 15)]]
        x0 = max(T(p.GetBoundingBox().GetRight()) for p in edge if int(p.GetNumber()) <= 7)
        x1 = min(T(p.GetBoundingBox().GetLeft()) for p in edge if int(p.GetNumber()) >= 8)
        y1 = T(u.GetPosition().y) + self.XIAO_LEN / 2            # the module's end away from its USB port, toward the front
        box = (x0, y1 - self.ANTENNA_END, x1, y1)
        layers = pcbnew.LSET(); layers.AddLayer(pcbnew.F_Cu); layers.AddLayer(pcbnew.B_Cu)
        z = pcbnew.ZONE(self.b); z.SetIsRuleArea(True); z.SetLayerSet(layers); z.SetZoneName('antenna')
        z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowZoneFills(True)
        z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)     # the module's own pads lie in it
        ps = pcbnew.SHAPE_POLY_SET(); ps.NewOutline()
        for x, y in ((box[0], box[1]), (box[2], box[1]), (box[2], box[3] + past), (box[0], box[3] + past)): ps.Append(MM(x), MM(y))
        z.Outline().Append(ps); self.b.Add(z)
        return box

    # ---- keys -------------------------------------------------------------------------------------------
    def key_positions(self):
        k = []
        for c in range(5):
            for r in range(3): k.append((c, r, self.s * c * self.px, self.stag[c] + r * self.py))
        ty = self.stag[4] + 3 * self.py
        k.append((3, 3, self.s * 3 * self.px, self.stag[3] + 3 * self.py))      # thumb under index
        k.append((4, 3, self.s * 4 * self.px, ty))                                # thumb under inner
        k.append((5, 3, self.s * 5 * self.px, ty + self.indrop))                  # inboard thumb, own column
        return k

    def add_key(self, i, c, r, x, y):
        sw = self.load('switch')
        for pd in list(sw.Pads()):                       # the diode moves to its own part
            q = pd.GetPosition() - sw.GetPosition()
            if pd.GetNumber() in ('4', '5') and abs(pcbnew.ToMM(q.y) + 2.65) < 0.01: sw.Remove(pd)
        sw = self.place(sw, f'SW{i}', x, y)
        col, row, mid = f'C{c+1}', f'R{r+1}', f'K{i}'
        for pd in sw.Pads():
            n = pd.GetNumber()
            if n == '1': pd.SetNet(self.net(col))
            elif n == '2': pd.SetNet(self.net(mid))
            elif n == '4': pd.SetNet(self.net(row))
            if n in ('1', '2') and pd.GetAttribute() == pcbnew.PAD_ATTRIB_PTH: self.contact_pad(pd); self.ring_below(pd)
            if pd.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH: self.locating_hole(pd)
        d = pcbnew.FootprintLoad(os.path.join(KLIB, 'Diode_SMD.pretty'), 'D_SOD-123')
        d = self.place(d, f'D{i}', x + 0.5, y - 2.65)
        for pd in d.Pads(): pd.SetNet(self.net(row if pd.GetNumber() == '1' else mid))   # pad 1 = cathode = row
        X = lambda dx, dy: (x + dx, y + dy)
        # per-key template, from Delta Omega's key wiring. The column enters its contact from behind, clear of the rib that
        # the contact's own step clears
        self.track([X(2.2, -6.8), X(0.43, -5.03), X(0.43, -0.2), X(-0.5, 0.73), X(-0.5, 2.4)], col)
        self.track([X(-1.2, -2.65), X(-1.2, -6.8), X(-2.51, -8.11), X(-3.09, -8.11)], row)
        self.via(*X(-3.09, -8.11), row)
        self.track([X(2.15, 1.4), X(2.15, -2.65)], mid)
        # board area for this key: the whole key cell between neighbours; at the outer edges, copper + 0.55 mm
        # (the stock rule is 0.5 mm copper-to-edge). Top: the row via reaches y - 8.41. The switch is not mirrored on the
        # right half, so there its copper still reaches 7.475 mm to its left and 7.4 mm to its right.
        # (Behind the back row the edge is drawn from the keycap openings instead: add_outline.)
        self.outline.append(self.cell(c, x, y))
        return col, row

    EDGE = 0.55                  # copper to board edge at the outer sides and the back (the stock rule is 0.5)
    def cell(self, c, x, y):
        lft, rgt = (0 if self.s > 0 else 5), (5 if self.s > 0 else 0)
        return (x - (7.475 + self.EDGE if c == lft else self.px / 2), y - (8.41 + self.EDGE),
                x + (7.4 + self.EDGE if c == rgt else self.px / 2), y + self.py / 2)

    # The switch's two contacts are soldered from below against half-holes on the edge of its slot. Delta Omega's pads
    # leave a 0.1 mm ring; these grow away from the slot to give the joint more copper, holes unmoved. Measured against
    # both switches' 3D models (Kailh PG1316S, Cherry MX ULP): pad 1 grows left, and draws in behind its hole, in one
    # smooth line (EASE), to clear a plastic rib under the Kailh housing (x 0.22 to 0.42, y 1.5 to 1.85); both stop 0.9 mm from the centre line, where the Kailh housing sits on the
    # board. Rings 0.19 mm or more, 0.81 mm between the pads. Corners relative to the switch centre (y down).
    EASE = [(0.15 + 0.09 * (3 * t * t - 2 * t ** 3), 1.85 + 0.55 * t) for t in (i / 16 for i in range(17))]
    CONTACT = {'1': [(-1.45, 0.9), (0.15, 0.9), *EASE, (0.24, 3.4), (-1.45, 3.4)],
               '2': [(1.05, 0.9), (2.55, 0.9), (2.55, 3.4), (1.05, 3.4)]}
    def contact_pad(self, pd):
        hole = pd.GetPosition() - pd.GetParent().GetPosition()
        hx, hy = pcbnew.ToMM(hole.x), pcbnew.ToMM(hole.y)
        poly = pcbnew.VECTOR_VECTOR2I([V(px - hx, py - hy) for px, py in self.CONTACT[pd.GetNumber()]])
        pd.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CUSTOM)
        pd.SetAnchorPadShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        pd.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(1.2), MM(1.2)))
        pd.DeletePrimitivesList(pcbnew.F_Cu)
        pd.AddPrimitivePoly(pcbnew.F_Cu, poly, 0, True)
        pd.SetProperty(pcbnew.PAD_PROP_CASTELLATED)

    # That is their shape on the top. On the underside, where the iron and the wire are, the copper is the half-hole and
    # RING_BELOW round it, so that solder has less room to spread under the board; toward each other the two stop where they do
    # on the top. Nothing else of the top's shape is needed there: its step in pad 1 clears a rib under the switch. The copper
    # has this shape, not the solder mask alone: a mask opening smaller than its pad is one a board house may widen.
    RING_BELOW = 0.5
    def ring_below(self, pd):
        q, r = pd.GetPosition(), pd.GetDrillSize().x / 2 + MM(self.RING_BELOW)
        top, ring = reach(pd), pcbnew.SHAPE_POLY_SET(); ring.NewOutline()
        for i in range(180): ring.Append(round(q.x + r * math.cos(math.radians(2 * i))), round(q.y + r * math.sin(math.radians(2 * i))))
        ring.BooleanIntersection(top); ring.Move(pcbnew.VECTOR2I(-q.x, -q.y)); o = ring.COutline(0)
        pd.Padstack().SetMode(pcbnew.PADSTACK.MODE_FRONT_INNER_BACK)
        pd.SetShape(pcbnew.B_Cu, pcbnew.PAD_SHAPE_CUSTOM)
        pd.SetAnchorPadShape(pcbnew.B_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        pd.SetSize(pcbnew.B_Cu, pcbnew.VECTOR2I(MM(1.2), MM(1.2)))
        pd.DeletePrimitivesList(pcbnew.B_Cu)
        pd.AddPrimitivePoly(pcbnew.B_Cu, pcbnew.VECTOR_VECTOR2I([pcbnew.VECTOR2I(o.CPoint(i)) for i in range(o.PointCount())]), 0, True)

    # The holes the switches' pegs drop into. Kailh's sheet asks for 1.20 and 1.00 mm, no smaller; the board house may make a
    # round unplated hole 0.08 smaller than drawn and a slot 0.2 (JLCPCB's capability page, read 2026-12-26), so Delta
    # Omega's 1.05 and its 1.2 x 1.8 slot could come out too tight for the peg. Each is drawn over by more than that; the two holes on the
    # left stand 1.55 apart, which leaves 0.45 of board between them. The slot takes either switch's peg (the Cherry's sits 0.53 further back) and runs 0.12
    # past each at least; the frame's pad behind it gives up FRAME_TRIM at that end, so that 0.5 is kept between them.
    PEGS = {(1.05, 1.05): (1.1, 1.1, 0.0), (1.2, 1.2): (1.3, 1.3, 0.0), (1.2, 1.8): (1.4, 1.98, -0.05)}      # its size, and how far it moves back
    FRAME_TRIM = 0.11
    def locating_hole(self, pd):
        T = pcbnew.ToMM; d = pd.GetDrillSize()
        x, y, back = self.PEGS[(round(T(d.x), 3), round(T(d.y), 3))]
        pd.SetDrillSize(pcbnew.VECTOR2I(MM(x), MM(y))); pd.SetSize(pcbnew.VECTOR2I(MM(x), MM(y))); pd.Move(V(0, back))
        if not back: return
        lo = lambda p: T(p.GetBoundingBox().GetBottom())
        behind = max((p for p in pd.GetParentFootprint().Pads() if p.GetNumber() == '3' and p.GetBoundingBox().GetLeft() < pd.GetPosition().x < p.GetBoundingBox().GetRight()
                      and lo(p) < T(pd.GetBoundingBox().GetTop())), key=lo)
        s = behind.GetSize(); behind.SetSize(pcbnew.VECTOR2I(s.x, s.y - MM(self.FRAME_TRIM))); behind.Move(V(0, -self.FRAME_TRIM / 2))

    def wire_columns(self, keys):
        bycol = {}
        for (c, r, x, y) in keys: bycol.setdefault(c, []).append((r, x, y))
        for c, ks in bycol.items():
            ks.sort()
            for i, ((r0, x0, y0), (r1, x1, y1)) in enumerate(zip(ks, ks[1:])):
                net = f'C{c+1}'
                # test pad to test pad, up the right side of the upper key (clear of its pin slot), as stock does
                self.track([(x1 + 2.2, y1 - 6.8), (x1 + 4.2, y1 - 6.8), (x0 + 4.2, y0 - 6.8)] + [(x0 + 2.2, y0 - 6.8)] * (i == 0), net)   # (each key's own stub once)

    def wire_rows(self, keys):
        byrow = {}
        for (c, r, x, y) in keys: byrow.setdefault(r, []).append((x, y))
        for r, ks in byrow.items():
            ks.sort()
            for (x0, y0), (x1, y1) in zip(ks, ks[1:]):
                # across, then a vertical step in the gap between the two columns, then across into the next key's row via.
                # The step sits inside the HIGHER column's board area, 0.95 mm in from the column boundary so the rounded
                # board corners stay clear. All rows step on that one line: a step is as long as the stagger, and the rows
                # are farther apart than that, so no two can meet
                assert abs(y1 - y0) < self.py - 0.5, 'stagger step too large: two rows\' steps would meet'
                side = 1 if y1 < y0 else -1
                gx = (x0 + x1) / 2 + side * 0.95
                self.track([(x0 - 3.09, y0 - 8.11), (gx, y0 - 8.11), (gx, y1 - 8.11), (x1 - 3.09, y1 - 8.11)],
                           f'R{r+1}', pcbnew.B_Cu)

    # ---- outline ----------------------------------------------------------------------------------------
    # The case's keycap openings: each keycap's footprint plus CAP_CLEAR, square, then the outside corners rounded
    # CAP_R_OUT and the inside ones CAP_R_IN (SEAT plus the board's inside radius, so the board can follow them), the
    # outside one giving way where a step is too short for both. Behind the back row of keys the board's edge is these openings grown by SEAT,
    # so the case holds the board down on a ledge of one width all along the back: SEAT plus the case's 0.35 mm clearance
    # around the board is 0.81 mm, over the 0.8 mm printed minimum. Drawn from the key cells instead, the edge ran 0.46 mm
    # outside the openings along the back but 0.5 mm inside them up each step between columns, so the two outlines
    # crossed at every step and left the case slivers of wall there. The rule is saved in the board (board_geometry.py
    # exports it), so a case built with other openings can tell.
    # In front of each column's front key the edge is the openings grown by SEAT too: the board is seated all round, and the
    # case's ledge over it is as wide there as along the back. (Drawn from the key cells, it ran 0.5 mm inside the openings:
    # the case had no ledge there, and the board could slide 0.5 mm forward rather than 0.35.)
    # Where the inboard thumb key's opening meets the controller tower's front edge from in front (the tower ends 0.5 mm
    # past the battery, wherever the stagger puts that key), the board reaches under the opening's outer back corner by SEAT
    # too, to where the opening's straight side begins (tower_corner).
    KEYCAP = (16.5, 16.5)        # keycap footprint (x, y), centered on the switch
    CAP_CLEAR, CAP_R_OUT, SEAT = 0.75, 1.5, 0.46
    IN_R = 0.8                   # mm: the board's inside corners. The board house's router leaves about 0.5 at an inside corner
                                 # (JLC support, relayed 2023; not on its current pages), so 0.8 keeps 0.3 over it
    CAP_R_IN = SEAT + IN_R       # the openings' inside corners: the board, SEAT outside them, then follows them with IN_R
                                 # (1.26). At R0.75 it could not: 0.29 is under the router's 0.5
    CAP_R_MIN = 1.15 - SEAT      # the least an opening's outside corner may give way to: the board's corner SEAT outside it
                                 # is then OUT_R (0.69)
    GAP = 0.35                   # the case's clearance around the board, each side
    ACC = 0.002                  # arc tolerance for the whole outline, well under SEAT's 0.01 mm over the minimum
    JOIN = 0.5                   # how far a rectangle reaches into the one it joins (joins overlap; edges never only touch)
    FRONT_CUT = 1.5              # the key cells give way to the front edge this far past a front key's centre, inside the front
                                 # edge's own rectangle (which reaches 9.46 past it), so the cut leaves no edge of its own

    def rect_set(self, rects):
        ps = pcbnew.SHAPE_POLY_SET()
        for (x0, y0, x1, y1) in rects:
            ps.NewOutline()
            for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)): ps.Append(MM(x), MM(y))
        ps.Simplify(); return ps

    def openings(self, keys):
        """The case's keycap openings, rounded once (round_once): each keycap's footprint grown by CAP_CLEAR, square, its
        outside corners CAP_R_OUT and its inside ones CAP_R_IN; where a step between two keys is too short for both, the
        outside corner gives way (never under CAP_R_MIN), since the board follows the inside one. -> (SHAPE_POLY_SET,
        [(x, y, radius, outside) in mm for every corner])"""
        hx, hy = self.KEYCAP[0] / 2 + self.CAP_CLEAR, self.KEYCAP[1] / 2 + self.CAP_CLEAR
        caps = self.rect_set([(x - hx, y - hy, x + hx, y + hy) for (_, _, x, y) in keys])   # square: rectangles grown
        out, corners = pcbnew.SHAPE_POLY_SET(), []
        rule = lambda x, y, convex: self.CAP_R_OUT if convex else self.CAP_R_IN
        for i in range(caps.OutlineCount()):                 # each opening on its own, as the case cuts them
            assert caps.HoleCount(i) == 0, 'a keycap opening with a hole'
            q = pcbnew.SHAPE_POLY_SET(); q.AddOutline(caps.Outline(i))
            r_, c_ = round_once(q, rule, self.CAP_R_MIN, MM(self.ACC), with_kind=True)
            out.AddOutline(r_.Outline(0)); corners += c_
        return out, corners

    def seated(self, keys):
        """The board where it follows the openings, sharp: each keycap's footprint grown by CAP_CLEAR and SEAT, square (the
        openings' own rectangles grown by SEAT). Its corners are rounded once with the rest of the outline (round_once), each
        the opening's corner offset by SEAT, so the board is the openings grown by SEAT there and the ledge over it one width
        all round. (Until 2026-12-01 the openings were rounded first and grown by SEAT, and every corner they brought arrived
        as an arc that the later passes could not treat like the others: the folds `unfold` dropped, the 0.8 mm corners
        `fillet_corners` passed over.)"""
        hx, hy = self.KEYCAP[0] / 2 + self.CAP_CLEAR + self.SEAT, self.KEYCAP[1] / 2 + self.CAP_CLEAR + self.SEAT
        return self.rect_set([(x - hx, y - hy, x + hx, y + hy) for (_, _, x, y) in keys])

    def back_edge(self, keys):
        """The board behind the back row: the openings grown by SEAT, within each finger column's own strip behind its
        back key's centre (sides as its key cells, so the outer columns keep their copper-derived sides)."""
        grown = self.seated(keys)
        zone = []
        side = self.KEYCAP[0] / 2 + self.CAP_CLEAR + self.SEAT        # the outer column's seated side (its corner the openings')
        for (c, r, x, y) in keys:
            if r == 0 and c < 5:
                x0, _, x1, _ = self.cell(c, x, y)
                if c == 0: x0, x1 = (x - side - 0.1, x1) if self.s > 0 else (x0, x + side + 0.1)
                zone.append((x0, y - 100.0, x1, y))
        grown.BooleanIntersection(self.rect_set(zone)); grown.Simplify()
        return grown

    def front_edge(self, keys):
        """The board in front of each column's front key: the openings grown by SEAT, as at the back and the sides (the board
        seated all round), within the column's strip in front of that key's centre (sides as its key cells, the outer
        columns' as the openings plus SEAT); and the strips from FRONT_CUT
        past those centres, where the key cells give way to it."""
        inner = self.seated(keys)
        front = {}
        for (c, r, x, y) in keys:
            if c not in front or y > front[c][1]: front[c] = (x, y)
        zone, past = [], []
        lft, rgt = (0 if self.s > 0 else 5), (5 if self.s > 0 else 0)
        side = self.KEYCAP[0] / 2 + self.CAP_CLEAR + self.SEAT      # the openings' outer side, plus SEAT
        for c, (x, y) in front.items():
            x0, _, x1, _ = self.cell(c, x, y)
            # at an outer column the board follows the opening, SEAT outside it, round its front corner and up its side to the
            # key's centre, where outer_side takes it on
            z0, z1 = (x - side if c == lft else x0), (x + side if c == rgt else x1)
            zone.append((z0, y, z1, y + 100.0)); past.append((z0, y + self.FRONT_CUT, z1, y + 100.0))
        inner.BooleanIntersection(self.rect_set(zone)); inner.Simplify()
        return inner, self.rect_set(past)

    def outer_side(self, keys):
        """The outer column's side SEAT outside the openings, between its back key's centre and its front key's, where the back
        and front edges (the openings grown by SEAT) take it on round their own corners: the board seated all round, so the
        ledge the case keeps over its edge is the same width everywhere and every corner's two arcs share a centre. (It had
        stepped back to the copper side at the front key's centre, then sat flush with the opening: either way the ledge
        thinned to nothing somewhere along it.)"""
        col = [(x, y) for (c, r, x, y) in keys if c == 0]
        (xb, yb), yf = min(col, key=lambda q: q[1]), max(y for _, y in col)
        side = self.KEYCAP[0] / 2 + self.CAP_CLEAR + self.SEAT
        cx0, _, cx1, _ = self.cell(0, xb, yb)
        if self.s > 0: rect = (xb - side, yb, cx0 + self.JOIN, yf)
        else: rect = (cx1 - self.JOIN, yb, xb + side, yf)
        return self.rect_set([rect])

    def tower_corner(self, keys):
        """The board under the inboard thumb key's opening's outer back corner, from the key cell's outer side to the
        opening's straight outer side plus SEAT, from the tower's front edge to where that straight side begins: the
        board's edge then crosses the opening square there, and runs SEAT outside it round the corner."""
        x, y = next((x, y) for (c, r, x, y) in keys if c == 5)
        cx0, _, cx1, _ = self.cell(5, x, y)
        half_x = self.KEYCAP[0] / 2 + self.CAP_CLEAR
        arc_end = y - (self.KEYCAP[1] / 2 + self.CAP_CLEAR - self.CAP_R_OUT)
        if self.tower_front >= arc_end: return pcbnew.SHAPE_POLY_SET()
        if self.s > 0: rect = (cx1 - self.JOIN, self.tower_front - self.JOIN, x + half_x + self.SEAT, arc_end)
        else: rect = (x - half_x - self.SEAT, self.tower_front - self.JOIN, cx0 + self.JOIN, arc_end)
        return self.rect_set([rect])

    FILLET_MAX = 0.2             # mm2: the most an inside corner's 0.8 mm rounding adds (0.14 at a square corner)
    FILLET_MIN = 0.002           # mm2: less is the rounding's own noise along an arc (up to 0.0002 measured), not an inside
                                 # corner's fillet (a 150-degree corner's adds 0.004; a flatter one's lies under 0.02 mm deep)
    OUT_R = 1.15                 # mm: the least radius of an outside corner. The case's pocket rounds its corners 1.5 mm and
                                 # keeps GAP round the board, so a board corner tighter than 1.5 - GAP would meet its wall
    assert abs(CAP_R_MIN + SEAT - OUT_R) < 1e-9

    def joins(self, plain):
        """Why the board is not one piece by its own shapes, or None: more than one outline, a hole, or the inside rounding
        adding more than a corner's fillet anywhere (a gap it closes). The rounding had been closing the routing channel
        beside the tower (1.1 mm) and, on one stagger, a 0.55 mm gap at the tower's front; the square-corner fallback would
        have left both open."""
        if plain.OutlineCount() != 1 or plain.HoleCount(0): return f'{plain.OutlineCount()} outlines, {plain.HoleCount(0)} holes'
        r, acc, RND = MM(0.8), MM(self.ACC), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS
        c = pcbnew.SHAPE_POLY_SET(plain); c.Inflate(r, RND, acc); c.Simplify(); c.Deflate(r, RND, acc); c.Simplify()
        c.BooleanSubtract(plain); c.Simplify()
        big = max((c.Outline(i).Area() / 1e12 for i in range(c.OutlineCount())), default=0.0)
        return f'the rounding fills {big:.2f} mm2 in one place (a gap)' if big > self.FILLET_MAX else None

    def add_outline(self, keys):
        props = self.b.GetProperties()
        props['somite_keycap_openings'] = json.dumps({'keycap': list(self.KEYCAP), 'clear': self.CAP_CLEAR,
                                                     'r_out': self.CAP_R_OUT, 'r_in': self.CAP_R_IN, 'fit': 'outside',
                                                     'r_min': self.CAP_R_MIN, 'seat': self.SEAT,
                                                     'gap': self.GAP})
        self.b.SetProperties(props)
        # in front of the front keys the key cells give way to the openings grown by SEAT
        (front, past), ps = self.front_edge(keys), self.rect_set(self.outline)
        ps.BooleanSubtract(past); ps.Simplify()
        back = self.back_edge(keys); back.BooleanAdd(self.tower_corner(keys)); back.BooleanAdd(front); back.BooleanAdd(self.outer_side(keys)); back.BooleanAdd(self.rect_set([self.tower_foot])); back.Simplify()
        plain = pcbnew.SHAPE_POLY_SET(ps); plain.BooleanAdd(back); plain.Simplify()
        why = self.joins(plain)
        if why: raise SystemExit(f'board outline not one piece by its shapes: {why}')
        # (2026-12-01) drawn sharp and rounded once: every corner of the joined rectangles takes its radius by one rule. Where
        # the board follows an opening it is that opening's corner offset by SEAT (concentric: the board is the openings
        # grown by SEAT there, their short steps' give included); elsewhere an outside corner OUT_R and an inside one IN_R.
        # It replaces the rounding in passes (the cells rounded, the openings' edges joined, the fillets they made added,
        # folds dropped, the corners left square filleted), whose arcs met arcs drawn apart
        _, oc = self.openings(keys)
        S, follows = self.SEAT, {}
        def rule(x, y, convex):
            # a corner SEAT diagonally out from an opening's corner of the same kind is that corner offset: the opening's
            # radius plus SEAT outside, less SEAT inside (concentric); any other corner the board's own
            for ox, oy, r, out_ in oc:
                if out_ == convex and abs(abs(x - ox) - S) < 1e-4 and abs(abs(y - oy) - S) < 1e-4:
                    follows[(round(x, 4), round(y, 4))] = r + S if convex else r - S
                    return follows[(round(x, 4), round(y, 4))]
            return self.OUT_R if convex else self.IN_R
        ps, corners = round_once(plain, rule, self.OUT_R, MM(self.ACC))
        if gave_way(corners, follows):
            raise SystemExit(f'board outline: corners that follow an opening gave way (no longer concentric with it): {gave_way(corners, follows)[:3]}')
        props = self.b.GetProperties()
        props['somite_outline_sharp'] = json.dumps({'points': [[round(x, 6), round(y, 6)] for x, y, _ in corners],
                                                    'radii': [round(r, 6) for _, _, r in corners],
                                                    'rule': {'out_r': self.OUT_R, 'in_r': self.IN_R, 'seat': self.SEAT}})
        self.b.SetProperties(props)
        why = outline_fault(ps)
        tight = tight_corners(ps, MM(self.OUT_R - self.ACC))
        if tight and not why: why = f'outside corners tighter than {self.OUT_R} mm at {[(round(x, 2), round(y, 2), round(r, 3)) for x, y, r in tight[:4]]}'
        if why: raise SystemExit(f'board outline rounding failed: {why}')
        s = pcbnew.PCB_SHAPE(self.b); s.SetShape(pcbnew.SHAPE_T_POLY); s.SetPolyShape(ps)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); s.SetFilled(False); self.b.Add(s)

    # ---- controller tower: controller, then battery, beside the inner column, above the inboard thumb
    # Left half: pads 1-7 (D0-D6) face the keys. C1-C5 take pads 1-5; R2 and R3, which climb beside the controller from
    # below, take pads 6 and 7; R1 comes down from the inner column's top key and crosses under the controller between pads
    # 5 and 6 to pad 9; R4 and C6 come up from the inboard thumb past the controller's lower cut-out to pads 8 and 10.
    XIAO_PINS = {'1': 'C1', '2': 'C2', '3': 'C3', '4': 'C4', '5': 'C5', '6': 'R2', '7': 'R3', '8': 'R4', '9': 'R1',
                 '10': 'C6', '11': 'HALL', '12': '3V3', '13': 'GND', '14': 'VBUS', '15': 'BAT+', '21': 'RST'}
    # Right half: pads 1-7 (D0-D6) face the board edge. They take the nets that arrive under the controller in
    # order (C4 to C1 from the column bus, R1 from the inner column's top key, C6 and R4 from the inboard thumb);
    # the pads facing the keys take R3, R2 and C5, which reach them on the top layer, and the sensor stays on D10.
    XIAO_PINS_RIGHT = {'1': 'C4', '2': 'C3', '3': 'C2', '4': 'C1', '5': 'R1', '6': 'C6', '7': 'R4', '8': 'R3', '9': 'R2',
                       '10': 'C5', '11': 'HALL', '12': '3V3', '13': 'GND', '14': 'VBUS', '15': 'BAT+', '21': 'RST'}
    # mm of copper round the controller's plated holes: Delta Omega's land pattern leaves 0.1, the board house asks for 0.18 at
    # least. Pads 7 and 14 take 0.28; the three half-holes at the window 0.2, no more, so that the pad under the module's
    # BAT+ comes no nearer its minus pad beside it than it must.
    RING = {'7': 0.28, '14': 0.28, '15': 0.2, '17': 0.2, '21': 0.2}
    TOWER_GAP = 3.0
    BATTERY = (13.5, 37.0)       # pocket for a protected 301230 cell, wires leaving the top end
    def add_tower(self, keys):
        # worked out for the left half; on the right half every x is mirrored (M), but each part keeps its orientation
        M = lambda x: self.s * x
        t3 = keys[-1]
        x0 = 4 * self.px + 7.9 + self.TOWER_GAP          # routing channel between the inner column and the tower
        x1 = max(M(t3[2]) + 7.95, x0 + 2 * (9.285 + 0.55))     # controller pads reach 9.285 mm from its centre
        cx = M((x0 + x1) / 2)
        key_top = min(y for (_, _, _, y) in keys) - 8.96
        t3_top = t3[3] - 7.8
        need = 23.95 + 0.5 + self.BATTERY[1] + 0.5      # controller incl. its lower cut-out, gaps, battery
        top = min(key_top, t3_top - need)
        self.tower_bump = key_top - top                   # how far the tower rises above the keys
        u = self.place(self.load('controller'), 'U1', cx, top + 10.9)
        for pd in u.Pads():
            n = (self.XIAO_PINS if self.s > 0 else self.XIAO_PINS_RIGHT).get(pd.GetNumber())
            if n: pd.SetNet(self.net(n))
            # pad 17, under the module, keeps the net name it had on the stock board (an LED line there); nothing on
            # this board connects to it
            elif pd.GetNumber() == '17': pd.SetNet(self.net('L_LED_R3'))
            if pd.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                d = 2 * (pcbnew.FromMM(self.RING[pd.GetNumber()])) + pd.GetDrillSize().x; pd.SetSize(pcbnew.VECTOR2I(d, d))
            if pd.GetNumber() in ('15', '17', '21'): pd.SetProperty(pcbnew.PAD_PROP_CASTELLATED)      # (each cut by the board's inner edge: half-holes, and the drill file says so)
        self.antenna = self.antenna_keepout(u)
        by0 = top + 23.95 + 0.5
        self.battery = (cx - self.BATTERY[0] / 2, by0, cx + self.BATTERY[0] / 2, by0 + self.BATTERY[1])
        r = pcbnew.PCB_SHAPE(self.b); r.SetShape(pcbnew.SHAPE_T_RECT)
        r.SetStart(V(self.battery[0], self.battery[1])); r.SetEnd(V(self.battery[2], self.battery[3]))
        r.SetLayer(pcbnew.F_Fab); r.SetWidth(MM(0.15)); self.b.Add(r)
        bp = self.place(self.load('battery'), 'BT1', cx, by0 + 2.0)
        # the battery's pads, spread 8 mm apart and offset 2.2 mm so its bare leads cannot touch, each marked, with a courtyard round
        # both (the kept footprint has none, and KiCad doesn't miss it), so that a part put on them or between them is seen
        for pd in bp.Pads():
            plus = pd.GetNumber() == '2'
            pd.SetNet(self.net('BAT+' if plus else 'GND'))
            pd.SetPosition(V(cx - 4.0, by0 + 1.9) if plus else V(cx + 4.0, by0 + 4.1))
        T = pcbnew.ToMM; bb = [p.GetBoundingBox() for p in bp.Pads()]; cy = pcbnew.PCB_SHAPE(bp, pcbnew.SHAPE_T_RECT)
        cy.SetStart(V(min(T(q.GetLeft()) for q in bb) - 0.25, min(T(q.GetTop()) for q in bb) - 0.25)); cy.SetEnd(V(max(T(q.GetRight()) for q in bb) + 0.25, max(T(q.GetBottom()) for q in bb) + 0.25))
        cy.SetLayer(pcbnew.F_CrtYd); cy.SetWidth(MM(0.05)); bp.Add(cy)
        for text, x, y, h in (('+', cx - 6.3, by0 + 1.9, 2.0), ('−', cx + 6.3, by0 + 4.1, 2.0), ('BAT', cx, by0 + 3.0, 1.0)):
            t = pcbnew.PCB_TEXT(self.b); t.SetText(text); t.SetPosition(V(x, y)); t.SetLayer(pcbnew.F_SilkS)
            t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h))); t.SetTextThickness(MM(0.2 if h > 1 else 0.15)); self.b.Add(t)
        # No reset button: reset and the bootloader come from the keymap. The way back in, when the firmware will not
        # start, is the controller's reset pad 21, which sits half across the edge of the window cut beneath it, reachable
        # from below with the cover off: tweezers from it to a bare ground pad beside it, twice for the bootloader. The
        # ground pad (TP1, 1 mm, on the bottom layer) sits 0.6 mm right of the module's centre and 7.2 mm toward its USB
        # end, 2.4 mm from pad 21's centre, clear of the window's edge by 0.8 mm; the same place on both halves, as the
        # controller is not mirrored. Its ground link is drawn with the other ground links (wire_left_rest).
        ux, uy = cx, top + 10.9
        tp = pcbnew.FootprintLoad(os.path.join(KLIB, 'TestPoint.pretty'), 'TestPoint_Pad_D1.0mm')
        tp = self.place(tp, 'TP1', ux + 0.6, uy - 7.2); tp.SetLayerAndFlip(pcbnew.B_Cu)
        tp.Reference().Move(V(2.2, 0))                                   # clear of the left half's via and the right half's link
        for pd in tp.Pads(): pd.SetNet(self.net('GND'))
        self.tp = (ux + 0.6, uy - 7.2)
        # magnetic sensor (omnipolar Hall switch, SOT-23) and its 0.1 uF capacitor. A magnet in the other half trips it
        # when the halves are stacked. The left sensor sits 3.2 mm from the keycap opening of the index column (room for the
        # case's round column over the magnet that faces it, with a wall's 0.8 mm left to the opening) and 2.7 mm in from the
        # back edge; the right half's magnet sits at that spot, mirrored. The right sensor sits 7.5 mm from the inner column's
        # center line toward the controller, 1 mm nearer the front, and the left half's magnet at that spot, mirrored. The three parts keep the same arrangement on both halves (mirroring their places
        # would cross the sensor's output over its supply), but the capacitor, which stands on the sensor's side away from the
        # controller on both: on the right it once stood 0.53 mm from the controller's 5 V pad, where an iron soldering that
        # pad by hand could join the two (HAND_ROOM).
        hx, hy = 3 * self.px + self.KEYCAP[0] / 2 + self.CAP_CLEAR + 3.2, top + 2.7
        if self.s < 0: hx, hy = M(4 * self.px + 7.5), hy + 1.0
        g = hx - 3.0
        h = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'Package_TO_SOT_SMD.pretty'), 'SOT-23'), 'U2', hx, hy)
        for pd in h.Pads(): pd.SetNet(self.net({'1': '3V3', '2': 'HALL', '3': 'GND'}[pd.GetNumber()]))
        if self.s > 0: h.Reference().SetPosition(V(hx + 2.53, hy)); h.Reference().SetTextAngleDegrees(90)     # its label beside it: above it, the board's edge cuts it off
        c = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'Capacitor_SMD.pretty'), 'C_0603_1608Metric'), 'C1',
                       hx - self.s * 3.0, hy, 90 * self.s)               # (its 3V3 end toward the front on the left, the back on the right)
        for pd in c.Pads(): pd.SetNet(self.net('3V3' if pd.GetNumber() == '1' else 'GND'))
        # the sensor's output is open-drain: 1 MOhm pull-up to 3V3 (about 3 uA while the output is low), below the sensor
        # with its courtyard CY_GAP below the sensor's (a fixed 2.4 mm below the sensor had overlapped them by 0.017 mm2)
        rp = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'Resistor_SMD.pretty'), 'R_0603_1608Metric'), 'R1',
                        g + 1.5, hy)
        ry = hy + self.below(h, rp)
        rp.SetPosition(V(g + 1.5, ry))
        for pd in rp.Pads(): pd.SetNet(self.net('3V3' if pd.GetNumber() == '1' else 'HALL'))
        rp.Reference().SetPosition(V(g + 1.5, ry + 1.2))     # label below, clear of the sensor's outline
        pad = lambda fp, n: next(p.GetPosition() for p in fp.Pads() if p.GetNumber() == n)
        P = lambda v: (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
        (r2x, r2y), (s2x, s2y) = P(pad(rp, '2')), P(pad(h, '2'))
        self.track([(r2x, r2y), (r2x, s2y + abs(r2x - s2x)), (s2x, s2y)], 'HALL')
        # the capacitor's loop, short and fixed. Left: the sensor's supply pad down the gap between the two parts to the
        # capacitor's 3V3 pad, which the pull-up's hangs on (a supply link led out between the capacitor's pads would neck below
        # the 0.15 mm minimum width); its ground goes by the top layer with the controller's (wire_left_rest). Right: the supply
        # down the same gap to the pull-up, and over the top of the sensor to the capacitor; the two ground pads face each other
        (s1x, s1y), (c1x, c1y), (r1x, r1y) = P(pad(h, '1')), P(pad(c, '1')), P(pad(rp, '1'))
        (s3x, s3y), (c2x, c2y) = P(pad(h, '3')), P(pad(c, '2'))
        gap = [(s1x, s1y), (hx - 1.9, s1y), (hx - 2.1, s1y + 0.2)]
        if self.s > 0:
            self.track([(r1x, r1y), (r1x, c1y + abs(r1x - c1x)), (c1x, c1y)], '3V3')
            self.track(gap + [(hx - 2.1, c1y), (c1x, c1y)], '3V3')
        else:
            self.track(gap + [(hx - 2.1, r1y), (r1x, r1y)], '3V3')
            self.track([(s1x, s1y), (s1x, hy - 1.25), (s1x + 0.4, hy - 1.65), (c1x - 0.4, hy - 1.65), (c1x, hy - 1.25), (c1x, c1y)], '3V3')
            self.track([(s3x, s3y), (s3x + abs(c2y - s3y), c2y), (c2x, c2y)], 'GND')
        # BAT+ reaches the controller's underside pad 15, which sits half across the edge of the window cut beneath it:
        # on the bottom layer, ending inside the pad's ring 0.55 mm short of the window edge.
        # BAT+ passes the antenna end along the D0-D6 pads' row, on the bottom layer 8.8 mm left of the module's centre:
        # 0.54 mm clear of pad 7's plated hole, outside the antenna's rule area, and on the right half 0.94 mm from the
        # board edge. Past the module's end it turns to a via beside the battery's + pad.
        lane = ux - 8.8
        if self.s > 0:
            path = [(ux - 5.18, uy - 0.3), (lane, uy - 0.3)]
        else:
            # right half: the bottom layer under the controller carries the crossing to its far pads (their lanes run up
            # to x -8.15 from the centre between the window's height and 4.3 mm below the centre), so BAT+ climbs between
            # those pads' vias and the window, over the top via, and down outside the lanes
            path = [(ux - 5.18, uy - 0.3), (ux - 5.18, uy - 8.4), (lane, uy - 8.4)]
        end = self.antenna[3]                                            # the module's end
        bx, by = lane + 1.2, end + 2.9                                  # the via, beside the battery's + pad
        self.track(path + [(lane, by - 1.2), (bx, by)], 'BAT+', pcbnew.B_Cu)
        self.via(bx, by, 'BAT+')
        (px_, py_) = P(pad(bp, '2'))
        self.track([(bx, by), (px_ - 1.55, py_), (px_, py_)], 'BAT+')
        self.u, self.top, self.tower_x1, self.bp = u, top, x1, bp
        self.sens = {'U2': h, 'C1': c, 'R1': rp}
        # the tower reaches over the routing channel into the inner column's key cells (JOIN), so the board is one piece by
        # its rectangles, not by the corner rounding closing the channel (it did, 1.1 mm wide; the square-corner fallback
        # would have left a slot)
        self.tower_front = self.battery[3] + 0.5
        for (a, y0, b, y1) in ((4 * self.px + self.px / 2 - self.JOIN, top, x1, self.tower_front),
                               (4 * self.px - 10.5, top, x0, max(self.stag[3], self.stag[4]) - 8.96 + 1.0)):
            self.outline.append((a, y0, b, y1) if self.s > 0 else (-b, y0, -a, y1))
        # and over the gap between its front edge and the inboard thumb key's cell, where a stagger leaves one (a steeper one
        # than mikecinq's had left 0.55 mm, closed only by the rounding); where they overlap already, as on mikecinq, this
        # adds nothing
        cx0, cy0, cx1, cy1 = self.cell(5, t3[2], t3[3])
        self.outline.append((cx0, min(self.tower_front, cy0) - self.JOIN, cx1, max(self.tower_front, cy0) + self.JOIN))
        # and the tower's inboard edge carried straight down past that cell to the front edge's line (the openings' front plus
        # SEAT), from the key's centre, so the board's inboard edge is one line and its front corner square for its round,
        # its front one line with the front edge's straight run (the tower stood wider than
        # the cell, and the join stepped 0.6 sideways and 0.3 down: no room for its corners' rounds); the case's inboard
        # wall is one line there too
        fy = t3[3] + self.KEYCAP[1] / 2 + self.CAP_CLEAR + self.SEAT
        # (joined with the edges drawn from the openings, after the key cells give way to the front edge: as a cell it was cut
        # back there too, and left a notch by the front edge's corner)
        # (from past the tower cell's own rounded corner, OUT_R: begun JOIN above its foot, it left the arc's top as a 0.01 mm
        # dent in the edge on a steeper stagger)
        y0 = min(self.tower_front, cy0) - self.JOIN - 1.0
        self.tower_foot = ((t3[2], y0, x1, fy) if self.s > 0 else (-x1, y0, t3[2], fy))
        # a screw's hole through the board's inboard front corner, so the case can hold the board and its cover down beside the
        # inboard thumb key: in the middle of the bare strip between that key's opening and the board's edge, level with
        # the thumb key next to it, in a row with it
        xh = (M(t3[2]) + self.KEYCAP[0] / 2 + self.CAP_CLEAR + x1) / 2
        assert x1 - xh >= SCREW_HOLE / 2 + SCREW_WEB, 'the strip beside the inboard thumb key is too narrow for the screw hole'
        h = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'MountingHole.pretty'), 'MountingHole_2.5mm'), 'H1', M(xh), self.stag[4] + 3 * self.py)
        h.Reference().SetVisible(False)

    # ---- column links to the controller -----------------------------------------------------------------
    LANE = [6.2, 6.87, 7.54, 8.21]     # bus lanes for C1-C4, mm below each column's bottom-row key
    def wire_column_bus(self):
        """C1-C4 reach the controller on the bottom layer: each column joins a bus that runs under the bottom-row keys
        (below the switch pin slots), steps between columns on the LOWER column's side (the rows step on the higher
        side, so the two never meet), then climbs beside the controller and peels off into its pads. C5, the column
        nearest the controller, goes over its own top key instead."""
        L, px, s = self.LANE, self.px, self.s
        pad = lambda n: next(p.GetPosition() for p in self.u.Pads() if p.GetNumber() == n)
        P = lambda v: (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
        ys = [self.stag[c] + 2 * self.py for c in range(5)]          # bottom-row key of each column
        if s > 0:
            vx = P(pad('1'))[0] - 1.275 - 0.85                        # vias 0.85 mm left of the controller's pads
            upx = [vx - 0.65 - 0.45 * (3 - k) for k in range(4)]      # climbing lanes: C4 nearest the pads (lowest pad)
            assert upx[0] - 0.1 >= 4 * px + 6.9, 'channel beside the controller too narrow for the column bus'
        else:           # the same lanes, mirrored, beside the pads that face the keys
            vx = P(pad('8'))[0] + 1.275 + 0.85
            upx = [vx + 0.65 + 0.45 * (3 - k) for k in range(4)]
            assert upx[0] + 0.1 <= -(4 * px + 6.9), 'channel beside the controller too narrow for the column bus'
        paths = []
        for k in range(4):
            x, y = s * k * px, ys[k]
            if k < 3: self.track([(x + 4.2, y - 6.8), (x + 4.2, y + L[k])], f'C{k+1}')     # bottom of the column: on down past the pin slot to the bus
            start = (x + 4.2, y + L[k])                                # (the index column already runs down to its thumb key: the via sits on that run)
            self.via(*start, f'C{k+1}'); paths.append([start])
        for g in range(4):                                            # boundary between column g and g + 1
            y0, y1, x0, x1 = ys[g], ys[g + 1], s * g * px, s * (g + 1) * px
            if abs(y1 - y0) < 1e-6: continue
            lanes = list(range(g + 1))
            n = len(lanes)
            assert abs(y1 - y0) < L[0] + 8.11, 'stagger step too large: the bus would meet a row step'
            # the steps keep the same distances from each switch's own holes on both halves, and switches are not
            # mirrored, so the right half uses the other side's offsets: 7.02 mm right of a centre, 8.35 mm left of it
            if s > 0 and y1 > y0:   # right column lower: step down in its left part, lowest lane first
                xs = {k: x1 - 8.35 + 0.45 * j for j, k in enumerate(sorted(lanes, reverse=True))}
            elif s > 0:             # left column lower: step up in its right part, highest lane first
                xs = {k: x0 + 7.02 + 0.45 * j for j, k in enumerate(lanes)}
            elif y1 > y0:           # right half, left column lower: step down in its right part, lowest lane first
                xs = {k: x1 + 7.02 + 0.45 * (n - 1 - j) for j, k in enumerate(sorted(lanes, reverse=True))}
            else:                   # right half, right column lower: step up in its left part, highest lane first
                xs = {k: x0 - 8.35 + 0.45 * (n - 1 - j) for j, k in enumerate(lanes)}
            for k in lanes: paths[k] += [(xs[k], y0 + L[k]), (xs[k], y1 + L[k])]
        self.upx, self.vx = upx, vx
        if s < 0: return self.wire_far_side(paths, upx, vx, ys)
        for k in range(4):
            py_ = P(pad(str(k + 1)))[1]
            paths[k] += [(upx[k], ys[4] + L[k]), (upx[k], py_), (vx, py_)]
            self.track(paths[k], f'C{k+1}', pcbnew.B_Cu)
            self.via(vx, py_, f'C{k+1}'); self.track([(vx, py_), P(pad(str(k + 1)))], f'C{k+1}')
        # C5: from the inner column's top test pad, over that key's corner pad, down the channel into pad 5
        x4, y4 = 4 * px, self.stag[4]
        p5 = P(pad('5'))[1]
        assert p5 - (y4 - 7.6) >= 1.2, 'pad 5 too close to the inner column top for the C5 rule'
        self.track([(x4 + 2.2, y4 - 6.8), (x4 + 3.0, y4 - 7.6), (x4 + 8.4, y4 - 7.6), (x4 + 9.0, y4 - 7.0),
                    (x4 + 9.0, p5 - 0.6), (x4 + 9.6, p5), (P(pad('5'))[0], p5)], 'C5')

    # ---- right half: the controller's far pads ------------------------------------------------------------
    def wire_far_side(self, paths, upx, vx, ys):
        """On the right half the controller's pads 1-7 face the board edge, 0.55 mm away, so every net for them comes in
        under the controller on the bottom layer: in the corridor between the window cut beneath it and its lower
        cut-out, then up between those pads and the window to a via beside each pad, with a short top-layer stub into
        the pad. C1-C4 climb out of the column bus beside the controller and R1 comes down from the inner column's
        top key, all from the keys' side; C6 and R4 come straight up from the inboard thumb, under the battery.
        Pads 8-10, which face the keys, take R3, R2 and C5 on the top layer."""
        L, px = self.LANE, self.px
        u = self.u
        smd = lambda n: next(p for p in u.Pads() if p.GetNumber() == n and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
        P = lambda v: (pcbnew.ToMM(v.x), pcbnew.ToMM(v.y))
        pxy = lambda n: P(smd(n).GetPosition())
        ux, uy = P(u.GetPosition())
        # Relative to the controller: its window cut spans x -4.5 to 3.5 and ends at y 1.6; its lower cut-out starts
        # at y 9.5. Vias sit 6.1 mm left of its centre: 0.64 mm past the pads' inner ends, 1.6 mm clear of the window.
        fx = ux - 6.1
        def far(net, n, path, py_=None):
            py_ = pxy(n)[1] if py_ is None else py_
            self.track(path + [(fx, py_)], net, pcbnew.B_Cu)
            self.via(fx, py_, net); self.track([(fx, py_), (pxy(n)[0], py_)], net)            # (level, into the pad at the via's own height)
        # C1-C4 -> pads 4-1. Corridor lanes 0.45 mm apart, from 2.95 mm below the controller's centre (C1, highest)
        # to 4.3 mm; R1's lane above them at 2.3 (0.6 mm under the window), C6's below at 5.08 (pad 6's height).
        # Far side: C1 climbs nearest the vias, 0.65 mm clear of R1's, the others 0.45 mm further out each; the
        # outermost (C4, 8.15 mm left of the centre) stays 1.1 mm inside the copper limit at the board edge.
        for k in range(4):
            lane, fk = uy + 2.95 + 0.45 * k, ux - 6.8 - 0.45 * k
            far(f'C{k+1}', str(4 - k), paths[k] + [(upx[k], ys[4] + L[k]), (upx[k], lane), (fk, lane), (fk, pxy(str(4 - k))[1])])
        x4, y4 = 4 * -px, self.stag[4]                               # the inner column's top key
        assert y4 - 8.11 < uy + 2.3 - 1.0, 'inner column top too low for the R1 rule'
        # R1: from the inner column's top-key row via, down beside the pads that face the keys, along the top lane
        far('R1', '5', [(x4 - 3.09, y4 - 8.11), (vx, y4 - 8.11), (vx, uy + 2.3)], uy + 2.3)   # via 0.24 mm above the pad
        # C6 and R4 from the inboard thumb, up under the battery, round the antenna's rule area (antenna_keepout) on the
        # bottom layer. R4 straight up from its row via to the area's end, then along it and up into pad 7's plated
        # hole from below, inside the D0-D6 pads' row (BAT+ passes outside it, at x -8.8). C6 1.355 mm to R4's right (placed from R4: placed
        # from the controller, as it was, it closed on R4 by every mm the keys came together), then
        # out past the lower cut-out (x 3.6 to 8.2 from the centre, to 12.55 below it), up under pads 8-9 (top layer only)
        # to pad 6's height, and across to its via, above the rule area.
        x5, y5 = 5 * -px, self.stag[4] + 3 * self.py + self.indrop
        xr, x6 = x5 - 3.09, x5 - 3.09 + 1.355
        self.track([(x5 + 2.2, y5 - 6.8), (x5 + 2.2, y5 - 8.85)], 'C6')   # over the thumb row's bottom-layer track
        self.via(x5 + 2.2, y5 - 8.85, 'C6')
        end = self.antenna[3]
        cut = lower_cut(u)
        cx6 = cut[2] + 0.5 + W / 2 + 0.45                                  # 0.5 mm copper-to-edge, and a lane's spare
        far('C6', '6', [(x5 + 2.2, y5 - 8.85), (x6, y5 - 8.85), (x6, cut[3] + 0.75), (cx6, cut[3] + 0.75),
                        (cx6, uy + 5.08)])
        th7 = next(p for p in u.Pads() if p.GetNumber() == '7' and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
        hx7, hy7 = P(th7.GetPosition())
        ye = end + self.ANTENNA_PAST + W / 2 + 0.1                         # past the antenna's rule area
        self.track([(xr, y5 - 8.11), (xr, ye), (hx7, ye), (hx7, hy7)], 'R4', pcbnew.B_Cu)
        # pads that face the keys, on the top layer: R3 and R2 from the inner column's row vias up the channel beside
        # the controller (R3 nearer it, to the lower pad), C5 over its top key (above that key's row via) and down
        top = P(self.u.GetPosition())[1] - 10.9
        assert y4 - 8.9 >= top + 4.0, 'inner column top too high for the C5 rule (it would meet the board\'s back edge)'
        for net, n, r, dx in (('R3', '8', 2, 9.4), ('R2', '9', 1, 8.6)):
            yv = y4 + r * self.py - 8.11
            self.track([(x4 - 3.09, yv), (x4 - dx, yv), (x4 - dx, pxy(n)[1]), pxy(n)], net)
        p10 = pxy('10')
        assert p10[1] > y4 - 8.3 + 0.5, 'pad 10 above the inner column top: the C5 rule would run upward'
        self.track([(x4 + 2.2, y4 - 6.8), (x4 + 2.2, y4 - 8.3), (x4 + 1.6, y4 - 8.9), (x4 - 7.4, y4 - 8.9),
                    (x4 - 8.0, y4 - 8.3), (x4 - 8.0, p10[1]), p10], 'C5')

    # ---- left half: the rest of the links to the controller ----------------------------------------------------------
    CLR = 0.25          # copper to copper between two links drawn here (the manufacturing minimum is 0.1)
    def wire_left_rest(self):
        """Every link the left half's controller still lacks, drawn by rule: the rows R1-R4, the inboard thumb's column C6,
        the sensor's output and supply, and ground (the sensor, its capacitor, the battery's minus pad, the tweezers pad
        TP1). (The module's pads 7 and 14 are each a castellated pad and a plated hole that overlap: one copper, no link
        between them.) Three ways past the controller exist; each
        link takes one:
          - the channel between the inner column and the controller (one bottom-layer lane between the switches' side tabs
            and the column bus's climbing lanes, and room beside the bus's vias): R1 down from the top key, R2 and R3 up;
          - under the module's USB end, across its top: the sensor's links, ground on the top layer, its supply and
            output on the bottom layer, then down between the window cut and the far pads to pads 11-13. The module's USB
            shell stands through it on four soldered legs, which are ground: on the top layer under them only solder mask
            would keep another net from them;
          - past its lower cut-out on the right, one lane a layer: R4 up the top layer into pad 8 from below, C6 up the
            bottom layer under the far pads to a via beside pad 10.
        The antenna's rule area closes the module's end between the pad rows, so nothing passes there; R1 crosses the
        module between the window cut and that area, entering between pads 5 and 6."""
        u, px, py, T = self.u, self.px, self.py, pcbnew.ToMM
        P = lambda v: (T(v.x), T(v.y))
        smd = lambda n: next(p for p in u.Pads() if p.GetNumber() == n and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
        pth = lambda n: next(p for p in u.Pads() if p.GetNumber() == n and p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH)
        pxy = lambda n: P(smd(n).GetPosition())
        ux, uy = P(u.GetPosition())
        bb = lambda p: (T(p.GetBoundingBox().GetLeft()), T(p.GetBoundingBox().GetTop()), T(p.GetBoundingBox().GetRight()), T(p.GetBoundingBox().GetBottom()))
        far_in = min(bb(smd(str(n)))[0] for n in range(8, 15))        # the far pads' inner ends
        fv = far_in - 0.635                                              # vias beside them, as on the right half's far side
        c, h = W / 2, 0.3                                                # half a track, a via's radius
        x4, y4 = 4 * px, self.stag[4]                                   # the inner column's top key
        rowv = lambda r: (x4 - 3.09, y4 + r * py - 8.11)                # its row vias
        sw = lambda r: next(f for f in self.b.GetFootprints() if f.GetReference() == f'SW{13 + r}')
        tab_x = max(bb(p)[2] for p in sw(0).Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber() == '3')
        # the channel's lane, which carries vias: CLR from C1's climbing lane, and its vias CLR from the inner column's tabs
        xl = self.upx[0] - c - self.CLR - h
        assert xl - h - self.CLR >= tab_x - 1e-6, f'channel too narrow for its lane ({xl:.3f} against the tabs at {tab_x:.3f})'
        tabs = sorted((bb(p)[1], bb(p)[3]) for p in sw(0).Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.GetNumber() == '3'
                      and bb(p)[0] > x4)                                # the top key's right-hand tabs, top to bottom
        # ---- R1: from the top key's row via right to the lane, down it, under the module between pads 5 and 6, to pad 9
        yc = (pxy('5')[1] + pxy('6')[1]) / 2
        gap56 = bb(smd('6'))[1] - bb(smd('5'))[3]
        assert gap56 >= W + 2 * self.CLR, 'pads 5 and 6 too close for R1 between them'
        r1 = rowv(0)
        self.track([r1, (xl, r1[1]), (xl, yc)], 'R1', pcbnew.B_Cu); self.via(xl, yc, 'R1')
        p9 = pxy('9'); dx9 = p9[1] - yc
        self.track([(xl, yc), (p9[0] - 2.2 - dx9, yc), (p9[0] - 2.2, p9[1]), p9], 'R1')
        # ---- R2: from the second key's row via up the lane to a via between the top key's lower tabs, then into pad 6
        r2 = rowv(1)
        g2 = next((a, b) for (_, a), (b, _) in zip(tabs, tabs[1:]) if a < pxy('7')[1] < b)   # the gap between two tabs around pad 7's height
        y2 = (g2[0] + g2[1]) / 2
        assert y2 - h - self.CLR >= yc + h, 'R2\'s via too near R1\'s'
        self.track([r2, (xl, r2[1]), (xl, y2)], 'R2', pcbnew.B_Cu); self.via(xl, y2, 'R2')
        p6 = pxy('6')
        self.track([(xl, y2), (xl + (y2 - p6[1]), p6[1]), p6], 'R2')
        # ---- R3: from the third key's row via to the lane, over the climbing lanes on the top layer, up beside the bus's
        # vias on the bottom layer to pad 7's height, and into pad 7 and its plated hole
        r3 = rowv(2); xr = self.vx
        p7, h7 = pxy('7'), P(pth('7').GetPosition())
        self.track([r3, (xl, r3[1])], 'R3', pcbnew.B_Cu); self.via(xl, r3[1], 'R3')
        self.track([(xl, r3[1]), (xr, r3[1])], 'R3'); self.via(xr, r3[1], 'R3')
        self.track([(xr, r3[1]), (xr, p7[1])], 'R3', pcbnew.B_Cu); self.via(xr, p7[1], 'R3')
        self.track([(xr, p7[1]), p7, h7], 'R3')
        # ---- the sensor's links, across the module's USB end. Lanes from the board's back edge (copper EDGE_CLR inside it):
        # ground on the top layer, the supply under it on the bottom layer and the output beside that. Each goes down to the bottom layer
        # by a via clear of the ground lane, and turns up into its own
        y_gnd = y_3v3 = self.top + EDGE_CLR + 0.001 + c
        y_hall = y_3v3 + W + self.CLR
        y_via = y_gnd + c + self.CLR + h
        # down between the window cut and the far pads, the output nearest the window, the supply outside it, ground on
        # the top layer outside both; the window's right edge, 0.5 mm copper to edge
        win_r = max(T(g.GetBoundingBox().GetRight()) for g in u.GraphicalItems() if g.GetLayer() == pcbnew.Edge_Cuts
                    and T(g.GetBoundingBox().GetCenter().y) < uy + 2)
        x_hall = win_r + 0.5 + c + 0.05
        x_3v3 = x_hall + W + self.CLR
        x_gnd = x_3v3 + 0.2
        assert x_3v3 + c + self.CLR <= fv - h + 1e-6, 'the supply lane too near the far vias'
        U2, C1, R1p = self.sens['U2'], self.sens['C1'], self.sens['R1']
        sp = lambda f, n: P(next(p.GetPosition() for p in f.Pads() if p.GetNumber() == n))
        hx, hy = P(U2.GetPosition())
        # output: from the pull-up's sensor pad right, below the sensor, up beside it to a via, across, down, a via into pad 11
        rh = sp(R1p, '2'); xh = hx + 3.0
        p11 = pxy('11')
        self.track([rh, (xh, rh[1]), (xh, y_via)], 'HALL'); self.via(xh, y_via, 'HALL')
        self.track([(xh, y_via), (xh + y_via - y_hall, y_hall), (x_hall, y_hall), (x_hall, p11[1]), (fv, p11[1])], 'HALL', pcbnew.B_Cu)
        self.via(fv, p11[1], 'HALL'); self.track([(fv, p11[1]), p11], 'HALL')
        # supply: from the sensor's supply pad right to a via at the pad's own height, up to its lane, across, down, a via into pad 12
        s1 = sp(U2, '1'); p12 = pxy('12')
        assert s1[1] >= y_via - 1e-6, 'the supply\'s via beside the sensor too near the ground lane'
        xv3 = s1[0] + 1.3                                                # (beside the pad, not at its edge: VIA_PAD)
        self.track([s1, (xv3, s1[1])], '3V3'); self.via(xv3, s1[1], '3V3')
        self.track([(xv3, s1[1]), (xv3 + s1[1] - y_3v3, y_3v3), (x_3v3, y_3v3), (x_3v3, p12[1]), (fv, p12[1])], '3V3', pcbnew.B_Cu)
        self.via(fv, p12[1], '3V3'); self.track([(fv, p12[1]), p12], '3V3')
        # ground: the capacitor's pad up to the lane, the sensor's up beside it, across and down into pad 13, all on top
        s3, c2 = sp(U2, '3'), sp(C1, '2'); p13 = pxy('13'); xs3 = hx + 2.0
        self.track([c2, (c2[0], y_gnd), (x_gnd, y_gnd), (x_gnd, p13[1]), p13], 'GND')
        self.track([s3, (xs3, s3[1]), (xs3, y_gnd)], 'GND')
        # what comes up to the ground lane from the bottom layer changes over in front of the output's lane: the tweezers pad, and
        # the battery's minus pad (a via left of it, the bottom layer along to beside the bus's vias, and up)
        yo = y_hall + c + self.CLR + h
        assert yo + h + self.CLR <= bb(smd('1'))[1] + 1e-6, 'ground\'s way up to its lane too near pad 1'
        self.track([self.tp, (self.tp[0], yo)], 'GND', pcbnew.B_Cu); self.via(self.tp[0], yo, 'GND')
        self.track([(self.tp[0], yo), (self.tp[0], y_gnd)], 'GND')
        bm = next(p for p in self.bp.Pads() if p.GetNumber() == '1')
        bx0, _, _, _ = bb(bm); bmy = P(bm.GetPosition())[1]
        vb = (bx0 - h - 0.25, bmy)
        xg = self.vx + h + self.CLR + c + 0.05                          # beside the bus's vias
        assert xg + c + self.CLR <= ux - 8.8 - c + 1e-6, 'the ground lane too near BAT+\'s'
        self.track([P(bm.GetPosition()), vb], 'GND'); self.via(*vb, 'GND')
        self.track([vb, (xg, bmy), (xg, yo)], 'GND', pcbnew.B_Cu); self.via(xg, yo, 'GND')
        self.track([(xg, yo), (xg, y_gnd)], 'GND')
        # ---- past the lower cut-out on the right: one lane, a layer each
        cut = lower_cut(u)
        xs = self.tower_x1 - EDGE_CLR - 0.001 - c                          # as near the board's edge as a link may be
        assert xs - c - 0.5 >= cut[2] - 1e-6, 'no lane beside the lower cut-out'
        assert xs - c >= ux + 8.75 + 0.1, 'the lane beside the cut-out under the module\'s edge'
        x5, y5 = 5 * px, self.stag[4] + 3 * py + self.indrop             # the inboard thumb key
        # R4: up the bottom layer under the battery from the thumb's row via, a via, then the top layer up and right below
        # the cut-out to the lane, up it into pad 8 from below
        yb = cut[3] + 0.85
        xe = cut[0] - 1.1                                                # where the rise ends, left of the cut-out
        r4 = (x5 - 3.09, y5 - 8.11)
        yv4 = yb + (xe - r4[0])
        self.track([r4, (r4[0], yv4)], 'R4', pcbnew.B_Cu); self.via(r4[0], yv4, 'R4')
        p8 = pxy('8')
        self.track([(r4[0], yv4), (xe, yb), (xs, yb), (xs, p8[1]), p8], 'R4')
        # C6: from the thumb key's top-right pad to a via, the bottom layer up and right to the lane, up past the cut-out,
        # left under the far pads, up to pad 10's height and into a via beside it
        c6 = (x5 + 2.2, y5 - 6.8); vc = (x5 + 3.6, c6[1])
        self.track([c6, vc], 'C6'); self.via(*vc, 'C6')
        xu = (far_in + bb(smd('8'))[2]) / 2 - 0.4                         # under the far pads
        yt = cut[1] - 0.75
        p10 = pxy('10')
        self.track([vc, (xs, vc[1] - (xs - vc[0])), (xs, yt), (xu, yt - (xs - xu)), (xu, p10[1]), (fv, p10[1])], 'C6', pcbnew.B_Cu)
        self.via(fv, p10[1], 'C6'); self.track([(fv, p10[1]), p10], 'C6')

    # ---- right half: the sensor's links and ground --------------------------------------------------------------------
    def wire_right_rest(self):
        """The right half's controller lacks only the sensor's links and ground (wire_far_side draws every key's link). The
        sensor sits beside the pads that face the keys: its supply and output go straight to pads 12 and 11 on the top
        layer. Ground: the sensor's and the capacitor's (joined between the two) and the tweezers pad TP1 by a
        bottom-layer lane under the module's USB end, down to a via beside pad 13; the battery's minus pad by the top
        layer under the battery and across the column bus's climbing lanes just below R3's link, then the bottom layer up
        between those lanes and the inner column's switches, over the tops of the lanes to a via, and the top layer
        between pads 11 and 12 to pad 13's via."""
        u, px, py, T = self.u, self.px, self.py, pcbnew.ToMM
        P = lambda v: (T(v.x), T(v.y))
        smd = lambda n: next(p for p in u.Pads() if p.GetNumber() == n and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD)
        pxy = lambda n: P(smd(n).GetPosition())
        bb = lambda p: (T(p.GetBoundingBox().GetLeft()), T(p.GetBoundingBox().GetTop()), T(p.GetBoundingBox().GetRight()), T(p.GetBoundingBox().GetBottom()))
        ux, uy = P(u.GetPosition())
        c, h = W / 2, 0.3
        near_in = min(bb(smd(str(n)))[0] for n in range(8, 15))        # the inner ends of the pads facing the keys
        fv = near_in - 0.635
        U2, C1, R1p = self.sens['U2'], self.sens['C1'], self.sens['R1']
        sp = lambda f, n: P(next(p.GetPosition() for p in f.Pads() if p.GetNumber() == n))
        x4, y4 = 4 * -px, self.stag[4]
        # supply: the pull-up's supply pad left, then diagonally into pad 12
        r1, p12 = sp(R1p, '1'), pxy('12')
        k = abs(r1[1] - p12[1])                                         # (pad 12 lies left of the pull-up and below it)
        self.track([r1, (p12[0] + k, r1[1]), p12], '3V3')
        # output: from the pull-up's sensor pad, straight down beside C5's link (CLR from it), diagonally to pad 11's height, into it
        r2, p11 = sp(R1p, '2'), pxy('11')
        xc5 = x4 - 8.0                                                   # C5's link down to pad 10 (wire_far_side)
        xh = xc5 - W - self.CLR
        assert xh <= r2[0] + 0.4, 'the output link would leave the pull-up\'s pad sideways'
        self.track([(xh, r2[1]), (xh, p11[1] - 0.65), (xh - 0.65, p11[1]), p11], 'HALL')
        # ground under the module's USB end: a via between the sensor's pad and the capacitor's, up to the lane, the tweezers pad
        # up to it, a via beside pad 13
        y_gnd = self.top + 0.5 + 0.05 + h
        c2, p13 = sp(C1, '2'), pxy('13')
        vg = (c2[0], c2[1] + 1.1)                                       # in front of the capacitor's ground pad
        self.track([c2, vg], 'GND'); self.via(*vg, 'GND')
        xg_ = c2[0] - 1.1                                                # (the lane up, between the sensor and the capacitor)
        self.track([self.tp, (self.tp[0], y_gnd), (xg_, y_gnd), (xg_, vg[1] - 1.1), vg], 'GND', pcbnew.B_Cu)
        self.track([(fv, y_gnd), (fv, p13[1])], 'GND', pcbnew.B_Cu)
        self.via(fv, p13[1], 'GND'); self.track([(fv, p13[1]), p13], 'GND')
        # the battery's minus pad
        sw15 = next(f for f in self.b.GetFootprints() if f.GetReference() == 'SW15')
        cx15 = T(sw15.GetPosition().x)
        tab_r = max(bb(p)[2] for p in sw15.Pads() if p.GetNumber() == '3' and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and bb(p)[2] < cx15)
        xg = tab_r + self.CLR + h + 0.1                                 # right of the inner column's left-hand tabs
        y3 = y4 + 2 * py - 8.11                                          # R3's link from the third key's row via
        yx = y3 + c + self.CLR + c + 0.21                                # just below it
        xv, yv = self.vx + h + self.CLR + c, (pxy('11')[1] + pxy('12')[1]) / 2
        gap = bb(smd('11'))[1] - bb(smd('12'))[3]
        assert gap >= W + 2 * self.CLR, 'pads 11 and 12 too close for ground between them'
        yd = yv + (xg - xv)
        assert y4 - 8.11 + c + self.CLR + h <= yv, 'the inner column\'s top key too low: R1\'s link would cross ground\'s way to pad 13'
        lanes_top = uy + 2.95                                            # where the topmost climbing lane turns under the module
        assert yd - (xg - self.upx[0]) + c + self.CLR <= lanes_top - c, 'ground\'s diagonal would meet the climbing lanes\' tops'
        bm = next(p for p in self.bp.Pads() if p.GetNumber() == '1'); b1 = P(bm.GetPosition())
        self.track([b1, (b1[0], yx), (xg, yx)], 'GND'); self.via(xg, yx, 'GND')
        self.track([(xg, yx), (xg, yd), (xv, yv)], 'GND', pcbnew.B_Cu); self.via(xv, yv, 'GND')
        self.track([(xv, yv), (fv, yv), (fv, p13[1])], 'GND')

    def wire_rest(self, rules):
        """Draw a half's remaining links by its rules. Each rule checks that the layout it is drawn for holds (the stagger
        moves the inner column against the controller); when one does not, the layout is refused, with the rule's reason
        and the links left open. Nothing draws a link the rules don't: a board is drawn whole by rule or not written."""
        try:
            rules()
        except (AssertionError, StopIteration) as e:
            why = str(e) or 'a gap between the inner column\'s tabs the rule needs is not there'
            raise SystemExit(f'layout refused: its rules cannot draw the last links ({why}); links left open: '
                             + '; '.join(open_links(self.b)))

    def check_links(self):
        """Refuse a layout with a link closer than LINK_GAP to other copper, or one left open. In that order: finding the open
        links has KiCad follow the copper, and it gives a track lying on another net's pad that pad's net, which hides the short."""
        near = close_links(self.b)
        if near: raise SystemExit(f'links closer than {LINK_GAP} mm to other copper: {"; ".join(near)}')
        bare = no_courtyard(self.b)
        if bare: raise SystemExit(f'parts with no courtyard, or one that does not cover their pads: {", ".join(bare)}')
        near = edge_links(self.b)
        if near: raise SystemExit(f'links closer than {EDGE_CLR} mm to the board\'s edge: {"; ".join(near)}')
        for what, bad in (('parts too near a pad soldered by hand', hand_room(self.b)), ('copper too thin round a plated hole', thin_rings(self.b)), ('a via at a pad', vias_at_pads(self.b))):
            if bad: raise SystemExit(f'{what}: {"; ".join(bad)}')
        left = open_links(self.b)
        if left: raise SystemExit(f'links the rules left open: {"; ".join(left)}')

    # ---- ground copper ----------------------------------------------------------------------------------
    # The switches' metal frames stand 0.25 mm from live copper at the nearest, and a spark from a finger can cross that. So the
    # empty parts of both sides are copper on the circuit's ground, and every frame is soldered to it. It keeps GROUND_CLR from
    # other nets, more than the board house needs, for the hand that solders the contacts; GROUND_EDGE from the board's edge, clear
    # of a metal case; and
    # GROUND_FROM_ANTENNA from the area kept clear for the controller's antenna, beside it and past the module's end, but 1 mm toward
    # the USB port, where the module has ground of its own. Round the battery's plus, wherever that is bare, it stays BATTERY_CLR away.
    # The rules file makes the filler keep the distances to nets, bare holes and the plus; ground_faults measures them all.
    GROUND_CLR, GROUND_EDGE, GROUND_FROM_ANTENNA, STITCH, BATTERY_CLR = 0.3, 0.75, 5.0, 14.0, 1.2
    def ground_copper(self):
        T = pcbnew.ToMM; b = self.b; gnd = self.net('GND'); shape = pcbnew.SHAPE_POLY_SET()
        for f in b.GetFootprints():
            for pd in f.Pads():
                if f.GetReference().startswith('SW') and pd.GetNumber() == '3': pd.SetNet(gnd)         # a switch's metal frame, five pads
        if not b.GetBoardPolygonOutlines(shape, True): raise SystemExit('ground copper: the board has no closed outline')
        shape.Inflate(-MM(self.GROUND_EDGE), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        ax0, ay0, ax1, ay1 = self.antenna[0], self.antenna[1], self.antenna[2], self.antenna[3]
        far = self.GROUND_FROM_ANTENNA; hole = pcbnew.SHAPE_POLY_SET(); hole.NewOutline()
        for x, y in ((ax0 - far, ay0 - 1), (ax1 + far, ay0 - 1), (ax1 + far, ay1 + far), (ax0 - far, ay1 + far)): hole.Append(V(x, y))
        shape.BooleanSubtract(hole); self.ground = []
        for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
            for k in range(shape.OutlineCount()):
                z = pcbnew.ZONE(b); z.SetLayer(ly); z.SetNet(gnd); z.SetZoneName('ground'); z.Outline().Append(pcbnew.SHAPE_POLY_SET(shape.UnitSet(k)))       # (with its cut-outs)
                z.SetLocalClearance(MM(self.GROUND_CLR)); z.SetMinThickness(MM(0.25)); z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
                z.SetThermalReliefGap(MM(0.2)); z.SetThermalReliefSpokeWidth(MM(0.4)); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER); b.Add(z); self.ground.append(z)
        self.fill()
        # vias between the two sides: one in the middle of every place where a piece of the top lies over a piece of the bottom, then
        # one every STITCH; pieces that still join nothing are dropped at the end
        put = []
        for _, _, both in self.via_room():
            pts = self.grid(both) or [(o.CPoint(n).x, o.CPoint(n).y) for o in [both.Outline(0)] for n in range(o.PointCount())]    # (a slot too narrow for the grid: its own corners)
            c = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts)); first = min(pts, key=lambda q: math.dist(q, c)); put.append(first)
            for q in pts:
                if all(math.dist(q, r) >= MM(self.STITCH) for r in put): put.append(q)
        for q in put: self.via(T(q[0]), T(q[1]), 'GND')
        for z in self.ground: z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        self.fill()

        # a ring round the screw hole by the inner thumb, top side, left bare of solder mask: a metal case that rests there is on ground too
        h = next(f for f in b.GetFootprints() if f.GetReference() == 'H1').GetPosition(); r0, r1 = self.BARE_RING
        c = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_CIRCLE); c.SetLayer(pcbnew.F_Mask); c.SetCenter(h); c.SetEnd(h + pcbnew.VECTOR2I(MM((r0 + r1) / 2), 0)); c.SetWidth(MM(r1 - r0)); b.Add(c)

    BARE_RING = (1.6, 2.3)          # mm, inner and outer radius: 0.35 outside the hole, and inside what the case rests on (an estimate)
    def fill(self): pcbnew.ZONE_FILLER(self.b).Fill(self.b.Zones())
    def grid(self, poly, step=0.25):
        bb = poly.BBox(); st = MM(step)
        return [(x, y) for y in range(-(-bb.GetTop() // st) * st, bb.GetBottom() + 1, st) for x in range(-(-bb.GetLeft() // st) * st, bb.GetRight() + 1, st) if poly.Contains(pcbnew.VECTOR2I(x, y))]
    def via_room(self, keep=0.305):            # a via's own radius and a hair: inside the copper by that much it keeps GROUND_CLR from everything, as the copper does
        """Each pair of a top piece and a bottom piece of the ground copper that lie over each other, and where a via fits in both: [(i, j, polygon)], small ones first."""
        F, B = [], []
        for z in self.ground:
            f = z.GetFilledPolysList(z.GetLayer())
            for i in range(f.OutlineCount()): (F if z.GetLayer() == pcbnew.F_Cu else B).append(pcbnew.SHAPE_POLY_SET(f.UnitSet(i)))
        def small(q): r = pcbnew.SHAPE_POLY_SET(q); r.Inflate(-MM(keep), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01)); return r
        bare = pcbnew.SHAPE_POLY_SET(); h = next(f for f in self.b.GetFootprints() if f.GetReference() == 'H1').GetPosition()     # (none in the bare ring: its hole would take the solder there)
        c = pcbnew.PCB_SHAPE(self.b, pcbnew.SHAPE_T_CIRCLE); c.SetFilled(True); c.SetCenter(h); c.SetEnd(h + pcbnew.VECTOR2I(MM(self.BARE_RING[1] + 0.4), 0)); c.SetWidth(0); c.TransformShapeToPolygon(bare, pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_OUTSIDE)
        fs, bs, out = [small(q) for q in F], [small(q) for q in B], []
        for i, f in enumerate(fs):
            for j, g in enumerate(bs):
                q = pcbnew.SHAPE_POLY_SET(f); q.BooleanIntersection(g); q.BooleanSubtract(bare)
                if q.OutlineCount() and q.Area() > 1e9: out.append((i, j, q))
        return sorted(out, key=lambda t: t[2].Area())

    def run(self, out):
        keys = self.key_positions()
        for i, (c, r, x, y) in enumerate(keys, 1): self.add_key(i, c, r, x, y)
        self.wire_columns(keys); self.wire_rows(keys)
        self.add_tower(keys)
        self.wire_column_bus()
        self.wire_rest(self.wire_left_rest if self.s > 0 else self.wire_right_rest)
        self.add_outline(keys)
        hits = keepout_hits(self.b)
        if hits: raise SystemExit(f'tracks drawn by rule inside a keep-out area: {hits}')
        self.check_links()
        name_parts(self.b, json.load(open(PARTS)))
        fixed_ids(self.b)
        pcbnew.SaveBoard(out, self.b)
        # the ground copper is poured on the board as saved and read back: only then does KiCad know its rules, the clearance round bare holes among them
        shutil.copyfile(os.path.join(HERE, 'jlc-2layer.kicad_dru'), os.path.splitext(out)[0] + '.kicad_dru')
        self.b = pcbnew.LoadBoard(out); self.nets = {}; self.net = self.b.FindNet
        self.ground_copper()
        self.check_links()
        bad = ground_faults(self.b, self.antenna)
        if bad: raise SystemExit(f'ground copper: {bad}')
        fixed_ids(self.b)
        pcbnew.SaveBoard(out, self.b)
        print(f'tower rises {self.tower_bump:.1f} mm above the keys; battery pocket {self.battery}')
        return keys

def lower_cut(u):
    """The controller footprint's lower cut-out, round its pad 17, as a box (x0, y0, x1, y1): the Edge.Cuts drawings that lie
    wholly more than 5 mm below the module's centre (the window cut beneath the module ends 1.6 mm below it; the cut-out
    starts 9.5 below). Drawings were once taken by their centres below the module's centre, which took in the window's
    lower edges too: harmless where only the box's right and bottom sides were read (the right half), wrong for its left
    and top."""
    T = pcbnew.ToMM
    uy = T(u.GetPosition().y)
    low = [g.GetBoundingBox() for g in u.GraphicalItems() if g.GetLayer() == pcbnew.Edge_Cuts and T(g.GetBoundingBox().GetTop()) > uy + 5]
    if not low: raise ValueError('the controller footprint has no lower cut-out')
    return (T(min(b.GetLeft() for b in low)), T(min(b.GetTop() for b in low)), T(max(b.GetRight() for b in low)), T(max(b.GetBottom() for b in low)))


FOLD_TURN = 150.0       # degrees: one point of an outline turning more than this turns back on itself (a fold), never a corner
                        # of the board, whose sharpest is 90 degrees


MIN_SEG = 1000          # nm: points of an outline closer than this are one point (a turn between them is noise, not a corner)


def _points(ps):
    """The one outline's points, each closer than MIN_SEG to the last kept one dropped (unions leave clusters of a few points
    within a micrometre on an arc)."""
    import math
    ch = ps.Outline(0); P = [(ch.CPoint(i).x, ch.CPoint(i).y) for i in range(ch.PointCount())]
    out = []
    for p in P:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) >= MIN_SEG: out.append(p)
    while len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < MIN_SEG: out.pop()
    return out


def _turn(a, b, c):
    import math
    u = (b[0] - a[0], b[1] - a[1]); v = (c[0] - b[0], c[1] - b[1])
    return math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1]))


def folds(ps):
    """The points of ps's one outline that turn back on themselves: [(x, y) in mm]."""
    P = _points(ps); n = len(P)
    return [(P[i][0] / 1e6, P[i][1] / 1e6) for i in range(n) if abs(_turn(P[i - 1], P[i], P[(i + 1) % n])) > FOLD_TURN]


def round_once(ps, rule, least, acc, with_kind=False):
    """(2026-12-01) The one outline of ps, straight-edged (the board's rectangles joined), with every corner replaced by its
    tangent arc, drawn once: rule(x, y, convex) -> the corner's radius in mm. Where a step is too short for both its arcs,
    the outside (convex) corner takes what the inside one leaves, never less than `least` (mm); two outside corners share
    an edge evenly; an inside corner short of room is refused. Each arc within acc (nm) of its circle, its ends on the
    edges themselves. -> (SHAPE_POLY_SET, [(x, y, radius) in mm, for each corner of the sharp outline]; with_kind, each
    corner also says whether it is an outside one)"""
    import math
    if ps.OutlineCount() != 1 or ps.HoleCount(0): raise SystemExit(f'board outline: {ps.OutlineCount()} outlines, not one to round')
    P = _points(ps)
    while True:                                          # (points on a straight line through their neighbours are no corner)
        n = len(P)
        k = [i for i in range(n) if abs(_turn(P[i - 1], P[i], P[(i + 1) % n])) > 1e-6]
        if len(k) == n: break
        P = [P[i] for i in k]
    n = len(P)
    area2 = sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n))
    sgn = 1.0 if area2 > 0 else -1.0
    turn = [math.radians(_turn(P[i - 1], P[i], P[(i + 1) % n])) * sgn for i in range(n)]
    convex = [t > 0 for t in turn]
    tan_ = [math.tan(abs(t) / 2) for t in turn]
    L = [math.dist(P[i], P[(i + 1) % n]) for i in range(n)]
    rad = [rule(P[i][0] / 1e6, P[i][1] / 1e6, convex[i]) * 1e6 for i in range(n)]
    for i in range(n):                                   # the outside corners yield where a step is too short
        if not convex[i]: continue
        room = min((L[e] / 2 if convex[j] else L[e] - rad[j] * tan_[j]) for e, j in (((i - 1) % n, (i - 1) % n), (i, (i + 1) % n)))
        r = min(rad[i], room / tan_[i])
        if r < least * 1e6 - acc:
            raise SystemExit(f'board outline: no room for an outside corner of {least} mm at ({P[i][0] / 1e6:.2f}, {P[i][1] / 1e6:.2f}) '
                             f'(its edges {L[(i - 1) % n] / 1e6:.3f}, {L[i] / 1e6:.3f} mm)')
        rad[i] = r
    for i in range(n):
        j = (i + 1) % n
        if L[i] < rad[i] * tan_[i] + rad[j] * tan_[j] - 1:
            raise SystemExit(f'board outline: an edge {L[i] / 1e6:.3f} mm long at ({P[i][0] / 1e6:.2f}, {P[i][1] / 1e6:.2f}) cannot hold its two arcs')
    out = []
    for i in range(n):
        a, b, c = P[i - 1], P[i], P[(i + 1) % n]
        lu = L[(i - 1) % n]; ux, uy = (b[0] - a[0]) / lu, (b[1] - a[1]) / lu
        t = rad[i] * tan_[i]; t1 = (b[0] - ux * t, b[1] - uy * t)
        side = sgn if convex[i] else -sgn                  # the centre lies inside the board at an outside corner, outside it at an inside one
        cx, cy = t1[0] - uy * side * rad[i], t1[1] + ux * side * rad[i]
        a0 = math.atan2(t1[1] - cy, t1[0] - cx); sw = turn[i] * sgn
        steps = max(2, math.ceil(abs(sw) / (2 * math.acos(max(-1.0, 1 - acc / rad[i])))))
        out += [(cx + rad[i] * math.cos(a0 + sw * q / steps), cy + rad[i] * math.sin(a0 + sw * q / steps)) for q in range(steps + 1)]
    ch = pcbnew.SHAPE_LINE_CHAIN(); last = None
    for x, y in out:
        q = (int(round(x)), int(round(y)))
        if q != last: ch.Append(*q); last = q
    ch.SetClosed(True)
    res = pcbnew.SHAPE_POLY_SET(); res.AddOutline(ch)
    return res, [(P[i][0] / 1e6, P[i][1] / 1e6, rad[i] / 1e6) + ((convex[i],) if with_kind else ()) for i in range(n)]


def gave_way(corners, wanted):
    """The corners round_once rounded tighter than they were asked to: wanted {(x, y) mm rounded to 4: radius}, corners
    round_once's. Where the board follows an opening its corner is that corner offset, and must not give way again (it
    would leave the opening's centre). -> [(x, y, asked, got)]"""
    out = []
    for x, y, r, *_ in corners:
        w = wanted.get((round(x, 4), round(y, 4)))
        if w is not None and abs(w - r) > MIN_SEG / 1e6: out.append((x, y, w, r))   # (under MIN_SEG: the nm grid, not a give)
    return out


CORNER_TURN = 30.0      # degrees: one point of an outline turning more than this is a corner, not a step along an arc (whose
                        # points turn a few degrees each at the board's radii and accuracy)


SPAN = 50000            # nm: an outline point's radius is read from the circle through it and the points at least this far
                        # either side (an arc at the outline's ACC has points 0.11 mm apart at 0.8 mm, 0.14 at 1.15, so this
                        # reads the arc's own chords; points nearer than this carry the outline's nanometre rounding)


def tight_corners(ps, r):
    """Where the one outline of ps turns outward on an arc tighter than r (nm), or on a corner no arc rounds:
    [(x, y, radius) in mm]. It reads every point, whatever drew the outline. Where the next point lies further than the
    span at which a turn of CORNER_TURN reads as r, the radius is read at that span along the edge: a corner turning more
    than CORNER_TURN is found, a smaller turn is not a corner."""
    import math
    P = _points(ps); n = len(P)
    area2 = sum(P[i][0] * P[(i + 1) % n][1] - P[(i + 1) % n][0] * P[i][1] for i in range(n))
    sgn = 1.0 if area2 > 0 else -1.0
    far = 2 * r * math.sin(math.radians(CORNER_TURN) / 2)     # three points this far apart turning CORNER_TURN: radius r
    def reach(i, d):                                         # the first point at least SPAN from P[i] going d, at most `far`
        b, prev, k = P[i], P[i], (i + d) % n
        while k != i:
            q = P[k]; dq = math.dist(q, b)
            if dq >= SPAN:
                if dq <= far: return q
                dp = math.dist(prev, b); s = (far - dp) / (dq - dp)
                return (prev[0] + (q[0] - prev[0]) * s, prev[1] + (q[1] - prev[1]) * s)
            prev, k = q, (k + d) % n
        return b
    out = []
    for i in range(n):
        a, b, c = reach(i, -1), P[i], reach(i, 1)
        if a == b or c == b: continue
        cross = ((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) * sgn
        if cross <= 0: continue                          # straight, or turning inward
        rad = math.dist(a, b) * math.dist(b, c) * math.dist(a, c) / (2 * cross)
        if rad < r: out.append((b[0] / 1e6, b[1] / 1e6, rad / 1e6))
    return out


def outline_fault(ps):
    """Why a rounded board outline can't be the board's edge, or None: it crosses itself, or it is not one outline. The
    board is never cut with square corners instead: they would leave the joins the rounding exists to make."""
    if ps.OutlineCount() != 1: return f'{ps.OutlineCount()} outlines'
    if ps.IsSelfIntersecting(): return 'the outline crosses itself'
    if folds(ps): return f'the outline turns back on itself at {[(round(x, 2), round(y, 2)) for x, y in folds(ps)[:3]]}'
    return None


def open_links(b):
    """The links a board leaves open, by KiCad's connectivity: each net whose pads are not all joined in copper, with the
    pieces its pads fall into, and a count of any further open links KiCad finds that no pad shows.
    -> ['NET (REF pad N, ... | REF pad N, ...)', ...]"""
    b.BuildConnectivity()
    c = b.GetConnectivity()
    key = lambda p: (p.GetParentFootprint().GetReference(), p.GetNumber(), p.GetPosition().x, p.GetPosition().y)
    by = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetCode() > 0: by.setdefault(p.GetNetname(), []).append(p)
    out = []
    for net, ps in sorted(by.items()):
        pieces, seen = [], set()
        for p in ps:
            if key(p) in seen: continue
            got = {key(x) for x in c.GetConnectedItems(p, 0) if x.GetClass() == 'PAD'} | {key(p)}
            seen |= got
            pieces.append(', '.join(sorted({f'{k[0]} pad {k[1]}' for k in got})))
        if len(pieces) > 1: out.append(f'{net} ({" | ".join(sorted(pieces))})')
    n = c.GetUnconnectedCount(True)
    if n and not out: out.append(f'{n} open by KiCad\'s count, at no pad')
    return out


HAND_ROOM = 1.2    # mm between a pad of a part the board house fits and one of the controller's or the battery's, soldered by hand beside it: an iron's tip
VIA_PAD = 0.2      # mm between a via's hole and a pad, its own net's too, at least: nearer, the solder paste on the pad runs down the hole
LINK_GAP = 0.2     # mm between a link and copper of another net, at least: twice what the board house can make (0.10), and under the 0.25 the rules leave


def hand_room(b, room=HAND_ROOM):
    """Every pad of the sensor, its capacitor and its pull-up nearer than `room` to one of the controller's or the battery's on its side:
    ['C1 pad 2 (GND) 0.53 from U1 pad 14 (VBUS)']. Those are soldered by hand after the board house has fitted these. The switches are not
    asked: each stands over its own diode."""
    out = []; pads = lambda refs: [(f.GetReference(), p) for f in b.GetFootprints() if f.GetReference() in refs for p in f.Pads()]
    for r, p in pads(('U2', 'C1', 'R1')):
        for q, o in pads(('U1', 'BT1')):
            for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
                if not (p.IsOnLayer(ly) and o.IsOnLayer(ly)): continue
                a, c = p.GetEffectiveShape(ly), o.GetEffectiveShape(ly)
                if a.Collide(c, MM(room) - 1):
                    lo, hi = 0.0, room
                    while hi - lo > 0.005: lo, hi = (lo, (lo + hi) / 2) if a.Collide(c, MM((lo + hi) / 2)) else ((lo + hi) / 2, hi)
                    out.append(f'{r} pad {p.GetNumber()} ({p.GetNetname()}) {hi:.2f} from {q} pad {o.GetNumber()} ({o.GetNetname()})')
    return sorted(set(out))


def vias_at_pads(b, least=VIA_PAD):
    """Every via whose hole comes nearer than `least` to a pad with solder on it, whatever its net: ['3V3 via at (62.3, -10.2) 0.00 from U2 pad 1']."""
    out = []; T = pcbnew.ToMM
    pads = [(f, p) for f in b.GetFootprints() for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    for v in b.GetTracks():
        if v.Type() != pcbnew.PCB_VIA_T: continue
        q = v.GetPosition(); r = v.GetDrillValue() // 2
        for f, p in pads:
            sh = p.GetEffectivePolygon(pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu)
            if not sh.Collide(q, r + MM(least) - 1000): continue
            lo, hi = 0.0, least                                          # (how near, to 0.01)
            while hi - lo > 0.005: lo, hi = (lo, (lo + hi) / 2) if sh.Collide(q, r + MM((lo + hi) / 2)) else ((lo + hi) / 2, hi)
            out.append(f'{v.GetNetname()} via at ({T(q.x):.1f}, {T(q.y):.1f}) {lo:.2f} from {f.GetReference()} pad {p.GetNumber()}')
    return out


def thin_rings(b, least=0.18):
    """Every plated hole whose copper is narrower than `least` round it on a layer, where the board has copper round it at all sides: the smallest ring
    the board house makes. The contacts' half-holes at the switch's slot are left out: their pads are drawn to a shape of their own (CONTACT)."""
    out = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH or (f.GetReference().startswith('SW') and p.GetNumber() in ('1', '2')): continue
            for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
                r = pcbnew.ToMM(min(p.GetSize(ly).x - p.GetDrillSize().x, p.GetSize(ly).y - p.GetDrillSize().y)) / 2
                if r < least - 1e-6: out.append(f'{f.GetReference()} pad {p.GetNumber()} {r:.2f} on {pcbnew.LayerName(ly)}')
    return out


CONTACT_LEAST = 2.7             # mm2, a contact's copper from below with its whole hole: 3.3 as drawn
def contacts_below(b, ring=0.5):
    """What is wrong with the switches' contacts: on the underside the copper of each is its hole and `ring` round it, kept from
    the other contact by FACING (`reach`), by area, and no less than CONTACT_LEAST with the hole; the solder mask opens over all of it on both sides. ['SW3 pad 1: its copper below is 0.40 mm2 off']"""
    out, n = [], 0
    def shape(p, ly, grow=0):
        s = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(s, ly, grow, 1000, pcbnew.ERROR_INSIDE); return s
    off = lambda a, c: sum(x.Area() for x in (minus(a, c), minus(c, a))) / 1e12
    def minus(a, c): s = pcbnew.SHAPE_POLY_SET(a); s.BooleanSubtract(c); return s
    for f in b.GetFootprints():
        for p in f.Pads():
            if not f.GetReference().startswith('SW') or p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH or p.GetNumber() not in ('1', '2'): continue
            n += 1; q, r = p.GetPosition(), p.GetDrillSize().x / 2 + MM(ring); want = pcbnew.SHAPE_POLY_SET(); want.NewOutline(); k = f'{f.GetReference()} pad {p.GetNumber()}'
            for i in range(360): want.Append(round(q.x + r * math.cos(math.radians(i))), round(q.y + r * math.sin(math.radians(i))))
            want.BooleanIntersection(reach(p)); d = off(shape(p, pcbnew.B_Cu), want)
            if d > 0.03: out.append(f'{k}: its copper below is {d:.2f} mm2 off')
            if want.Area() / 1e12 < CONTACT_LEAST: out.append(f'{k}: {want.Area() / 1e12:.2f} mm2 of copper, too little')
            for cu, ly in ((pcbnew.F_Cu, pcbnew.F_Mask), (pcbnew.B_Cu, pcbnew.B_Mask)):
                if not p.IsOnLayer(ly) or p.GetSolderMaskExpansion(ly) < 0: out.append(f'{k}: covered on {pcbnew.LayerName(ly)}')
    return out if n else ['no contact was found']


RIB = (0.22, 1.5, 0.42, 1.85)     # mm from a switch's center, y toward the front: a rib under the Kailh housing, 0.05 proud (measured on its 3D model)
def under_rib(b):
    """Copper on the top where a switch's rib comes down: ['SW3: C1 under the rib']"""
    out = []
    for f in b.GetFootprints():
        if not f.GetReference().startswith('SW'): continue
        c = f.GetPosition(); box = pcbnew.SHAPE_POLY_SET(); box.NewOutline()
        for x, y in ((0, 1), (2, 1), (2, 3), (0, 3)): box.Append(c.x + MM(RIB[x]), c.y + MM(RIB[y]))
        for t in [*b.GetTracks(), *f.Pads()]:
            if not t.IsOnLayer(pcbnew.F_Cu) or (hasattr(t, 'GetAttribute') and t.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH) or not t.GetBoundingBox().Intersects(box.BBox()): continue
            s = pcbnew.SHAPE_POLY_SET(); t.TransformShapeToPolygon(s, pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_INSIDE); s.BooleanIntersection(box)
            if s.OutlineCount() and s.Area() > 1e6: out.append(f'{f.GetReference()}: {t.GetNetname()} under the rib')
    return sorted(set(out))


SNAG = 0.3                      # mm: a step or a jog shorter than this, between two corners, is one nobody drew on purpose
def snags(b, short=SNAG):
    """Small shapes with no reason: a pad's edge with a step shorter than `short` between two corners, a link at an angle other than 0, 45
    or 90 degrees, a link that steps sideways by less than `short` and goes on the same way, a link drawn twice. ['SW3 pad 1: a step of 0.09 on F.Cu']"""
    out, T = [], pcbnew.ToMM; turn = lambda a, c: abs((c - a + 180) % 360 - 180)
    for f in b.GetFootprints():
        for p in f.Pads():
            for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
                if not p.IsOnLayer(ly) or p.GetShape(ly) != pcbnew.PAD_SHAPE_CUSTOM: continue
                s = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(s, ly, 0, 1000, pcbnew.ERROR_INSIDE)
                for k in range(s.OutlineCount()):
                    o = s.COutline(k); P = [(T(o.CPoint(i).x), T(o.CPoint(i).y)) for i in range(o.PointCount())]; P = [q for i, q in enumerate(P) if math.dist(q, P[i - 1]) > 1e-4]; n = len(P)
                    A = [math.degrees(math.atan2(P[(i + 1) % n][1] - P[i][1], P[(i + 1) % n][0] - P[i][0])) for i in range(n)]
                    for i in range(n):
                        d = math.dist(P[i], P[(i + 1) % n])
                        if d < short and turn(A[i - 1], A[i]) > 25 and turn(A[i], A[(i + 1) % n]) > 25: out.append(f'{f.GetReference()} pad {p.GetNumber()}: a step of {d:.2f} on {pcbnew.LayerName(ly)}')
    seen, ends = set(), {}
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_TRACE_T: continue
        a, c = sorted(((round(T(q.x), 3), round(T(q.y), 3)) for q in (t.GetStart(), t.GetEnd()))); key = (a, c, t.GetLayer()); at = f'{t.GetNetname()} at ({a[0]:.2f}, {a[1]:.2f}) on {pcbnew.LayerName(t.GetLayer())}'
        if key in seen: out.append(f'{at}: drawn twice'); continue
        seen.add(key); g = math.degrees(math.atan2(c[1] - a[1], c[0] - a[0]))
        if min(g % 45, 45 - g % 45) > 0.3: out.append(f'{at}: {g % 180:.1f} degrees')
        for q, w in ((a, c), (c, a)): ends.setdefault((q, t.GetLayer(), t.GetNetname()), []).append((w, at))
    way = lambda q, w: math.degrees(math.atan2(w[1] - q[1], w[0] - q[0]))
    for (q, ly, net), es in ends.items():
        for w, at in es:                                          # (a short piece q-w: what comes in at q and goes on at w the same way is a jog)
            if q > w or math.dist(q, w) >= short * math.sqrt(2): continue
            for u, _ in es:
                for v, _ in ends.get((w, ly, net), []):
                    if u != w and v != q and turn(way(u, q), way(w, v)) < 1 and turn(way(u, q), way(q, w)) > 1: out.append(f'{at}: a jog of {math.dist(q, w):.2f}')
    return sorted(set(out))


def ground_faults(b, antenna):
    """What is wrong with the ground copper: a side without it, a switch's metal frame not on it, copper of it nearer the board's edge than
    GROUND_EDGE, near the controller's antenna (its box, `antenna`) or near the battery's plus, the ring at the screw hole not round it, not as wide as drawn, or not ground. ['SW3: a frame pad on no net']"""
    T, out = pcbnew.ToMM, []; zs = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetZoneName() == 'ground']; cu = {}
    for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
        q = pcbnew.SHAPE_POLY_SET()
        for z in zs:
            if z.IsOnLayer(ly) and z.HasFilledPolysForLayer(ly) and z.GetNetname() == 'GND': q.BooleanAdd(z.GetFilledPolysList(ly))
        cu[ly] = q
        if q.Area() < 1e15: out.append(f'{pcbnew.LayerName(ly)}: {q.Area() / 1e12:.0f} mm2 of ground copper')
    for f in b.GetFootprints():
        if f.GetReference().startswith('SW'):
            for p in f.Pads():
                if p.GetNumber() == '3' and p.GetNetname() != 'GND': out.append(f'{f.GetReference()}: a frame pad on {p.GetNetname() or "no net"}')
    board = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(board, True); board.Inflate(-MM(Gen.GROUND_EDGE - 0.02), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
    far = Gen.GROUND_FROM_ANTENNA - 0.02; near = pcbnew.SHAPE_POLY_SET(); near.NewOutline(); x0, y0, x1, y1 = antenna
    for x, y in ((x0 - far, y0 - 0.98), (x1 + far, y0 - 0.98), (x1 + far, y1 + far), (x0 - far, y1 + far)): near.Append(V(x, y))
    for ly, q in cu.items():
        o = pcbnew.SHAPE_POLY_SET(q); o.BooleanSubtract(board)
        if o.Area() > 1e9: out.append(f'{pcbnew.LayerName(ly)}: {o.Area() / 1e12:.2f} mm2 nearer the edge than {Gen.GROUND_EDGE}')
        o = pcbnew.SHAPE_POLY_SET(q); o.BooleanIntersection(near)
        if o.Area() > 1e9: out.append(f'{pcbnew.LayerName(ly)}: {o.Area() / 1e12:.2f} mm2 near the antenna')
        for f in b.GetFootprints():
            for p in f.Pads():
                if p.GetNetname() != 'BAT+' or not p.IsOnLayer(ly): continue
                o = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(o, ly, MM(Gen.BATTERY_CLR - 0.02), 1000, pcbnew.ERROR_INSIDE); o.BooleanIntersection(q)
                if o.Area() > 1e9: out.append(f'{pcbnew.LayerName(ly)}: ground copper nearer than {Gen.BATTERY_CLR} to {f.GetReference()} pad {p.GetNumber()}, the battery\'s plus')
        for what, grown in (('another net', [g for _, net, g in drawn_copper(b, ly) if net != 'GND'] + [t for t in b.GetTracks() if t.GetNetname() != 'GND'] + [p for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() != 'GND' and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH]),
                            ('a bare hole', [p for f in b.GetFootprints() for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH])):
            o = pcbnew.SHAPE_POLY_SET()                         # (all of them grown together and cut with the copper once: one by one takes minutes)
            for t in grown:
                if what == 'a bare hole': t.TransformHoleToPolygon(o, MM(Gen.GROUND_CLR - 0.02), 1000, pcbnew.ERROR_INSIDE)
                elif t.IsOnLayer(ly): t.TransformShapeToPolygon(o, ly, MM(Gen.GROUND_CLR - 0.02), 1000, pcbnew.ERROR_INSIDE)
            o.BooleanIntersection(q)
            if o.Area() > 1e8: c = o.Outline(0).BBox().GetCenter(); out.append(f'{pcbnew.LayerName(ly)}: ground copper nearer than {Gen.GROUND_CLR} to {what} near ({T(c.x):.1f}, {T(c.y):.1f})')
    if not any(p.GetNetname() == 'BAT+' for f in b.GetFootprints() for p in f.Pads()): out.append('no pad of the battery\'s plus to keep clear of')
    rings = [g for g in b.GetDrawings() if g.IsOnLayer(pcbnew.F_Mask)]; hole = next(f for f in b.GetFootprints() if f.GetReference() == 'H1').GetPosition(); r0, r1 = Gen.BARE_RING
    if len(rings) != 1: out.append(f'{len(rings)} rings at the screw hole, not 1')
    for g in rings:
        if math.dist(g.GetCenter(), hole) > MM(0.01) or abs(g.GetWidth() - MM(r1 - r0)) > MM(0.01) or abs(g.GetRadius() - MM((r0 + r1) / 2)) > MM(0.01): out.append('the ring is not round the screw hole as drawn')
        r = pcbnew.SHAPE_POLY_SET(); g.TransformShapeToPolygon(r, pcbnew.F_Mask, 0, 1000, pcbnew.ERROR_INSIDE); all_ = r.Area()
        for t in [*b.GetTracks(), *(p for f in b.GetFootprints() for p in f.Pads() if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH)]:
            if t.IsOnLayer(pcbnew.F_Cu) and t.GetNetname() != 'GND' and t.GetBoundingBox().Intersects(r.BBox()):
                q = pcbnew.SHAPE_POLY_SET(); t.TransformShapeToPolygon(q, pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_INSIDE); q.BooleanIntersection(r)
                if q.Area() > 0: out.append(f'the ring at the screw hole bares {t.GetNetname() or "a pad with no net"}')
        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T and r.Collide(t.GetPosition(), t.GetWidth(pcbnew.F_Cu) // 2): out.append(f'a via in the ring at the screw hole, at ({T(t.GetPosition().x):.1f}, {T(t.GetPosition().y):.1f})')
        r.BooleanIntersection(cu[pcbnew.F_Cu])                  # (the hole is 2.3 from the board's edge, so the copper stops short of a whole ring there)
        if r.Area() < 0.7 * all_: out.append(f'the ring at the screw hole: {100 * r.Area() / all_:.0f}% of it is ground copper')
    return sorted(set(out))


EDGE_CLR = 0.75    # mm between a link and the board's outer edge, at least: a metal case stands round the edge, and solder mask alone is no insulation
def drawn_copper(b, ly):
    """What is drawn or written on a copper layer, on the board or in a part: [(what, its net, item)]. It is made in copper as a link is, and is in no list of links or pads."""
    own = [(f'{f.GetReference()}: ', g) for f in b.GetFootprints() for g in [*f.GraphicalItems(), *f.GetFields()] if g.GetClass() != 'PCB_FIELD' or g.IsVisible()]
    return [(who + ('text' if 'TEXT' in g.GetClass() or 'FIELD' in g.GetClass() else 'a drawing'), g.GetNetname() if hasattr(g, 'GetNetname') else '', g) for who, g in [*(('', g) for g in b.GetDrawings()), *own] if g.IsOnLayer(ly)]


def edge_links(b, least=EDGE_CLR):
    """Every copper nearer than `least` to the board's outer edge: ['R4 on F.Cu 0.71 from the edge near (97.8, 7.1)']: links, vias, pads, what is drawn or written on a copper layer, and poured
    copper, on whichever layers each is. All but the controller's own pads, which its module fixes beside the edge (0.55 and 0.61 from it)."""
    T, e, out = pcbnew.ToMM, pcbnew.SHAPE_POLY_SET(), []; b.GetBoardPolygonOutlines(e, True); o = e.COutline(0)
    ring = pcbnew.SHAPE_LINE_CHAIN(); [ring.Append(o.CPoint(i % o.PointCount())) for i in range(o.PointCount() + 1)]; ring.SetClosed(False)          # (open: a closed one counts as filled)
    for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
        its = [(t.GetNetname() or 'a pad with no net', t) for t in [*b.GetTracks(), *(p for f in b.GetFootprints() if f.GetReference() != 'U1' for p in f.Pads() if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH)] if t.IsOnLayer(ly)]
        for what, t in its + [(what, g) for what, _, g in drawn_copper(b, ly)]:
            s = t.GetEffectiveShape(ly)
            if not s.Collide(ring, MM(least) - 1): continue
            lo, hi = 0.0, least
            while hi - lo > 0.005: lo, hi = (lo, (lo + hi) / 2) if s.Collide(ring, MM((lo + hi) / 2)) else ((lo + hi) / 2, hi)
            c = t.GetEnd() if t.Type() == pcbnew.PCB_TRACE_T else t.GetPosition(); out.append(f'{what} on {pcbnew.LayerName(ly)} {hi:.2f} from the edge near ({T(c.x):.1f}, {T(c.y):.1f})')
        for z in [*b.Zones(), *(z for f in b.GetFootprints() for z in f.Zones())]:
            if z.GetIsRuleArea() or not z.IsOnLayer(ly) or not z.HasFilledPolysForLayer(ly): continue
            q = z.GetFilledPolysList(ly)
            if any(ring.Collide(r.CSegment(k), MM(least - 0.005)) for r in (q.COutline(i) for i in range(q.OutlineCount())) for k in range(r.SegmentCount())):          # (0.005: its rounds are chords)
                out.append(f'poured copper of {z.GetNetname() or "no net"} on {pcbnew.LayerName(ly)} nearer than {least:g} to the edge')
    return sorted(set(out))


# How much of a part's pads may lie outside its courtyard, mm2. Two parts' own courtyards, kept as they came, stop short: the switch's is its housing, past which its frame pads (15.3) and the two
# round pads at its diode (1.6) reach; the controller's stops 0.4 short of the ends of its pads. Copper laid on what sticks out there is KiCad's clearance check's to find.
PADS_OUT = {'GENERIC_ULP_HANDSOLDER': 16.9, 'XIAO-nRF52840': 7.1}
def no_courtyard(b):
    """The parts with no courtyard on their side, or one that doesn't cover their pads (PADS_OUT): another part could stand on one of these and KiCad's check would say nothing (a missing courtyard it leaves out by default)."""
    out = []
    for f in b.GetFootprints():
        f.BuildCourtyardCaches(); back = f.IsFlipped(); c = pcbnew.SHAPE_POLY_SET(f.GetCourtyard(pcbnew.B_CrtYd if back else pcbnew.F_CrtYd)); bare = 0.0
        for p in f.Pads():
            q = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(q, pcbnew.B_Cu if back else pcbnew.F_Cu, 0, 1000, pcbnew.ERROR_INSIDE); q.BooleanSubtract(c); bare += q.Area() / 1e12
        if not c.OutlineCount() or bare > PADS_OUT.get(f.GetFPID().GetUniStringLibItemName(), 0.001): out.append(f.GetReference())
    return sorted(out)


def close_links(b, gap=LINK_GAP):
    """Every track or via nearer than `gap` to copper of another net on one of its layers, a short included: ['R4 and C6 on B.Cu near (x, y)'].
    The rules place links from different parts of the layout (the keys, the controller), so a change of the spacing can bring two together with
    every link still drawn whole; the design check's own limit is the board house's, half this."""
    out, seen = [], set()
    items = [(t, t.GetNetname(), t.GetBoundingBox()) for t in b.GetTracks()] + [(p, p.GetNetname(), p.GetBoundingBox()) for f in b.GetFootprints() for p in f.Pads()]
    n = len(b.GetTracks())
    for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
        on = [(i, q, net, bb, q.GetEffectiveShape(ly)) for i, (q, net, bb) in enumerate(items) if q.IsOnLayer(ly)]
        for a in range(len(on)):
            i, q, net, bb, sh = on[a]
            if i >= n: break                                         # (tracks and vias come first; a pad beside a pad is its footprint's own)
            big = pcbnew.BOX2I(bb.GetPosition(), bb.GetSize()); big.Inflate(MM(gap))
            for j, q2, net2, bb2, sh2 in on[a + 1:]:
                if net2 == net or not big.Intersects(bb2) or not sh.Collide(sh2, MM(gap) - 1): continue
                k = (min(net, net2), max(net, net2), ly)
                if k in seen: continue
                seen.add(k); c = q.GetPosition(); out.append(f'{k[0] or "a pad with no net"} and {k[1]} on {pcbnew.LayerName(ly)} near ({pcbnew.ToMM(c.x):.1f}, {pcbnew.ToMM(c.y):.1f})')
    return out


def keepout_hits(b):
    """Every track and via that reaches into a rule area forbidding it on its layer: [(class, net, layer, area name)]."""
    hits = []
    for z in b.Zones():
        if not z.GetIsRuleArea(): continue
        for t in b.GetTracks():
            forbidden = z.GetDoNotAllowVias() if t.GetClass() == 'PCB_VIA' else z.GetDoNotAllowTracks()
            if not forbidden: continue
            for ly in (pcbnew.F_Cu, pcbnew.B_Cu):
                if not (t.IsOnLayer(ly) and z.IsOnLayer(ly)): continue
                ps = pcbnew.SHAPE_POLY_SET(); t.TransformShapeToPolygon(ps, ly, 0, MM(0.005), pcbnew.ERROR_INSIDE)
                ps.BooleanIntersection(z.Outline())
                if ps.OutlineCount() and ps.Area() > 0:
                    hits.append((t.GetClass(), t.GetNetname(), pcbnew.LayerName(ly), z.GetZoneName()))
    return hits


FIELDS = ('Manufacturer', 'MPN', 'Fitted')      # what name_parts writes on each part, beside its value


def part_of(ref, parts):
    """The table's rows for a reference: a row's own reference, or its letters where it stands for a numbered run (SW for
    SW1 to SW18)."""
    return [q for q in parts if q['ref'] == ref or (q['ref'].isalpha() and ref.rstrip('0123456789') == q['ref'])]


def name_parts(b, table):
    """Each part on the board named from the parts table (parts.json): its value, its maker and the maker's part number, and
    who fits it. A part fitted by hand is left out of KiCad's placement file. Refused: a part the table doesn't have or
    has twice, one on another footprint than the table's, a count that differs, and a part for the factory with no part
    number. The table's bare pads are copper, not parts: they are left out of both lists."""
    parts, wrong, seen = table['parts'], [], {}
    wrong += [f'{ref}: a bare pad in the table, not on the board' for ref in table['bare'] if ref not in {f.GetReference() for f in b.GetFootprints()}]
    for f in b.GetFootprints():
        if f.GetReference() in table['bare']: f.SetAttributes(f.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES); continue
        ref, fp = f.GetReference(), str(f.GetFPID().GetLibItemName())
        rows = part_of(ref, parts)
        if len(rows) != 1: wrong.append(f'{ref}: {len(rows)} rows in the parts table'); continue
        q = rows[0]; seen[q['ref']] = seen.get(q['ref'], 0) + 1
        if fp != q['footprint']: wrong.append(f'{ref}: on {fp}, the table says {q["footprint"]}')
        f.SetValue(q['value'])
        for k, v in zip(FIELDS, (q['maker'], q['number'], q['fitted'])): f.SetField(k, v); f.GetField(k).SetVisible(False)
        if q['fitted'] == 'hand': f.SetAttributes(f.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    for q in parts:
        if q['fitted'] not in ('factory', 'hand'): wrong.append(f'{q["ref"]}: fitted by {q["fitted"]!r}, not factory or hand')
        if q['fitted'] == 'factory' and not (q['maker'] and q['number']): wrong.append(f'{q["ref"]}: for the factory, with no part number')
        if seen.get(q['ref'], 0) != q['count']: wrong.append(f'{q["ref"]}: {seen.get(q["ref"], 0)} on the board, the table says {q["count"]}')
    if wrong: raise SystemExit('parts: ' + '; '.join(wrong))


def fixed_ids(b):
    """Give every item on the board an identifier of its own, the same on every run: derived from what the item is (a
    footprint's reference; a pad's, drawing's or field's place in its footprint; a track's, via's, drawing's or zone's place
    on the board). KiCad names an item in its design check by its identifier, and copies of one footprint had shared the
    library's; and it writes a board's items in the order of their identifiers, so random ones wrote the same board in a
    different order each run."""
    k = lambda s: pcbnew.KIID(str(uuid.uuid5(IDS, s)))
    for f in b.GetFootprints():
        r = f.GetReference(); f.SetUuidDirect(k(r))
        for i, p in enumerate(f.Pads()): p.SetUuidDirect(k(f'{r}/pad/{i}'))
        for i, g in enumerate(f.GraphicalItems()): g.SetUuidDirect(k(f'{r}/item/{i}'))
        for i, t in enumerate(f.GetFields()): t.SetUuidDirect(k(f'{r}/field/{i}'))
        for i, z in enumerate(f.Zones()): z.SetUuidDirect(k(f'{r}/zone/{i}'))
    for what, items in (('track', b.GetTracks()), ('drawing', b.GetDrawings()), ('zone', b.Zones())):
        for i, t in enumerate(items): t.SetUuidDirect(k(f'{what}/{i}'))


def selftest():
    """Each check shown a planted fault. The outline's join check: two cells with the old 1.1 mm channel between them fail,
    overlapping they pass. The rounded outline: two pieces, or one crossing itself, are refused, one plain piece is not.
    The identifiers: two copies of one footprint share the library's until fixed_ids gives each its own, the same on a
    second run. The links: one left open is named, and a layout whose rules refuse is refused.
    Run: "$KICAD_PY" generator/somite_gen.py --selftest"""
    res = {}
    g = Gen.__new__(Gen)
    gap = Gen.joins(g, Gen.rect_set(g, [(0, 0, 10, 20), (11.1, 0, 20, 20), (0, 20, 20, 30)]))
    ok = Gen.joins(g, Gen.rect_set(g, [(0, 0, 10.5, 20), (10, 0, 20, 20), (0, 19.5, 20, 30)]))
    res['joins: a 1.1 mm channel fails, overlapping cells pass'] = bool(gap) and ok is None
    two = Gen.rect_set(g, [(0, 0, 10, 10), (20, 0, 30, 10)])
    bow = pcbnew.SHAPE_POLY_SET(); bow.NewOutline()
    for x, y in ((0, 0), (10, 10), (10, 0), (0, 10)): bow.Append(MM(x), MM(y))
    res['outline: two pieces are refused'] = outline_fault(two) is not None
    res['outline: one crossing itself is refused'] = outline_fault(bow) is not None
    res['outline: one plain piece is kept'] = outline_fault(Gen.rect_set(g, [(0, 0, 10, 10)])) is None
    # the outline drawn once (round_once): a square takes an exact OUT_R round at each corner (the area a quarter circle's
    # corner leaves), nothing tighter than OUT_R and no fold; a 2.3 mm step (a column step's) keeps IN_R at its inside
    # corner and gives its outside corner the rest, 1.5; a corner of a seated rectangle takes SEAT_R; a step with no room
    # for an outside corner of OUT_R is refused (planted)
    import math
    def poly(pts):
        p = pcbnew.SHAPE_POLY_SET(); p.NewOutline()
        for x, y in pts: p.Append(MM(x), MM(y))
        return p
    plain_rule = lambda x, y, cv: Gen.OUT_R if cv else Gen.IN_R
    sq, _ = round_once(Gen.rect_set(g, [(0, 0, 10, 10)]), plain_rule, Gen.OUT_R, MM(Gen.ACC))
    want = 100 - 4 * (1 - math.pi / 4) * Gen.OUT_R ** 2
    res['round once: a square takes OUT_R at each corner'] = abs(sq.Outline(0).Area() / 1e12 - want) < 0.01 and outline_fault(sq) is None
    res['round once: the square has no corner tighter than OUT_R'] = tight_corners(sq, MM(Gen.OUT_R - Gen.ACC)) == []
    st = poly([(0, 0), (20, 0), (20, 10), (10, 10), (10, 12.3), (0, 12.3)])
    sr = lambda x, y, cv: ((Gen.CAP_R_OUT + Gen.SEAT) if (x, y) == (10, 12.3) else Gen.OUT_R) if cv else Gen.IN_R
    ps_, cr = round_once(st, sr, Gen.OUT_R, MM(Gen.ACC))
    rr = {(round(x, 3), round(y, 3)): round(r, 4) for x, y, r in cr}
    res['round once: a 2.3 step keeps IN_R inside, its seated outside corner takes the rest (1.5)'] = (
        rr.get((10.0, 10.0)) == Gen.IN_R and abs(rr.get((10.0, 12.3), 0) - (2.3 - Gen.IN_R)) < 1e-4 and outline_fault(ps_) is None)
    sq2, cr2 = round_once(Gen.rect_set(g, [(0, 0, 10, 10)]), lambda x, y, cv: (Gen.CAP_R_OUT + Gen.SEAT), Gen.OUT_R, MM(Gen.ACC))
    res['round once: a seated corner takes SEAT_R'] = all(abs(r - (Gen.CAP_R_OUT + Gen.SEAT)) < 1e-9 for _, _, r in cr2)
    # the openings: a 2.3 mm step between two keys' openings keeps CAP_R_IN (1.26) inside and gives its outside corner the
    # rest (1.04); the board SEAT outside it then follows it, its corners those radii plus and less SEAT (1.5, 0.8)
    op_rule = lambda x, y, cv: Gen.CAP_R_OUT if cv else Gen.CAP_R_IN
    _, oc_ = round_once(st, op_rule, Gen.CAP_R_MIN, MM(Gen.ACC), with_kind=True)
    orr = {(round(x, 3), round(y, 3)): round(r, 4) for x, y, r, _ in oc_}
    res['openings: a 2.3 step keeps CAP_R_IN inside, its outside corner takes the rest (1.04)'] = (
        abs(orr.get((10.0, 10.0), 0) - Gen.CAP_R_IN) < 1e-9 and abs(orr.get((10.0, 12.3), 0) - (2.3 - Gen.CAP_R_IN)) < 1e-4
        and abs(Gen.CAP_R_IN - Gen.SEAT - Gen.IN_R) < 1e-9)
    # a corner that follows an opening and gave way is found (planted: asked 1.96, rounded 1.5)
    res['gave way: a following corner rounded as asked passes'] = gave_way([(1.0, 2.0, 1.96)], {(1.0, 2.0): 1.96}) == []
    res['gave way: one rounded tighter than asked is found (planted)'] = len(gave_way([(1.0, 2.0, 1.5)], {(1.0, 2.0): 1.96})) == 1
    try: round_once(poly([(0, 0), (10, 0), (10, 10), (5.5, 10), (5.5, 10.5), (0, 10.5)]), plain_rule, Gen.OUT_R, MM(Gen.ACC)); refused = False
    except SystemExit: refused = True
    res['round once: a 0.5 mm step with no room for OUT_R is refused (planted)'] = refused
    # every outside arc at least OUT_R: a square rounded 0.8 is found at its four corners (planted), and so is a square
    # corner left as it is
    r08 = Gen.rect_set(g, [(0, 0, 10, 10)])
    r08.Deflate(MM(0.8), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(Gen.ACC)); r08.Simplify()
    r08.Inflate(MM(0.8), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(Gen.ACC)); r08.Simplify()
    t08 = tight_corners(r08, MM(Gen.OUT_R - Gen.ACC))
    res['corners: a square rounded 0.8 is found at its four corners (planted)'] = (
        len({(x > 5, y > 5) for x, y, _ in t08}) == 4 and all(abs(rr_ - 0.8) < 0.01 for _, _, rr_ in t08))
    res['corners: a square corner left square is found (planted)'] = len(tight_corners(Gen.rect_set(g, [(0, 0, 10, 10)]), MM(Gen.OUT_R - Gen.ACC))) == 4
    fold = poly([(0, 0), (10, 0), (10, 10), (5, 10), (5.05, 9.99), (4.9, 10.0), (0, 10)])
    res['folds: a point that turns back is seen and refused (planted)'] = bool(folds(fold)) and outline_fault(fold) is not None
    def board():
        b = pcbnew.BOARD()
        lib = pcbnew.FootprintLoad(FPLIB, KEPT['switch'].split(':')[-1], True)
        for i in (1, 2):
            f = pcbnew.FOOTPRINT(lib); f.SetReference(f'SW{i}'); b.Add(f)
        return b
    ids = lambda b: [(f.m_Uuid.AsString(), tuple(p.m_Uuid.AsString() for p in f.Pads())) for f in b.GetFootprints()]
    b1 = board(); before = ids(b1)
    res['ids: two copies of one footprint share the library\'s'] = before[0] == before[1]
    fixed_ids(b1); b2 = board(); fixed_ids(b2)
    after = ids(b1)
    res['ids: fixed, each its own'] = after[0][0] != after[1][0] and not set(after[0][1]) & set(after[1][1])
    res['ids: the same on a second run'] = after == ids(b2)
    # the keep-out: a controller placed on a bare board gets its antenna area; a track beside it is allowed, one into it found
    g3 = Gen.__new__(Gen); g3.b = pcbnew.BOARD(); g3.nets = {}
    u = pcbnew.FootprintLoad(FPLIB, KEPT['controller'].split(':')[-1], True); u.SetPosition(V(50, 50)); g3.b.Add(u)
    box = g3.antenna_keepout(u)
    res['keep-out: the antenna end between the pad rows'] = [round(v, 3) for v in box] == [43.265, 56.0, 56.68, 60.5]
    g3.track([(box[0] - 0.3, box[1] - 1), (box[0] - 0.3, box[3] + 1)], 'X', pcbnew.B_Cu)
    res['keep-out: a track along the pad row is allowed'] = keepout_hits(g3.b) == []
    g3.track([(box[0] + 2, box[1] - 1), (box[0] + 2, box[1] + 0.5)], 'X', pcbnew.B_Cu)
    res['keep-out: a track into it is found (planted)'] = keepout_hits(g3.b) == [('PCB_TRACK', 'X', 'B.Cu', 'antenna')]
    past = box[3] + Gen.ANTENNA_PAST
    g3b = Gen.__new__(Gen); g3b.b = pcbnew.BOARD(); g3b.nets = {}
    u2 = pcbnew.FootprintLoad(FPLIB, KEPT['controller'].split(':')[-1], True); u2.SetPosition(V(50, 50)); g3b.b.Add(u2); g3b.antenna_keepout(u2)
    g3b.track([(box[0] - 2, past + 0.2), (box[2] + 2, past + 0.2)], 'X', pcbnew.B_Cu)
    res['keep-out: a track past the module\'s end, outside the area, is allowed'] = keepout_hits(g3b.b) == []
    g3b.track([(box[0] - 2, box[3] + 1.8), (box[2] + 2, box[3] + 1.8)], 'X', pcbnew.B_Cu)
    res['keep-out: one 1.8 outside the module\'s end is found (planted)'] = keepout_hits(g3b.b) == [('PCB_TRACK', 'X', 'B.Cu', 'antenna')]
    # room round the pads soldered by hand: a capacitor 0.53 from the controller's 5 V pad is named (planted), one 1.5 from it is not
    def beside_u1(d):
        g6 = Gen.__new__(Gen); g6.b = pcbnew.BOARD(); g6.nets = {}
        u6 = pcbnew.FootprintLoad(FPLIB, KEPT['controller'].split(':')[-1], True); u6.SetReference('U1'); u6.SetPosition(V(50, 50)); g6.b.Add(u6)
        q = next(p for p in u6.Pads() if p.GetNumber() == '14' and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD); q.SetNet(g6.net('VBUS'))
        c6 = pcbnew.FootprintLoad(os.path.join(KLIB, 'Capacitor_SMD.pretty'), 'C_0603_1608Metric'); c6.SetReference('C1'); c6.SetOrientationDegrees(90); g6.b.Add(c6)
        half = pcbnew.ToMM(max(p.GetBoundingBox().GetRight() for p in c6.Pads()) - c6.GetPosition().x); y = pcbnew.ToMM(q.GetPosition().y - (next(p for p in c6.Pads()).GetPosition().y - c6.GetPosition().y))
        c6.SetPosition(V(pcbnew.ToMM(q.GetBoundingBox().GetRight()) + d + half, y)); return hand_room(g6.b)
    near6 = beside_u1(0.53)
    res[f'hand room: a capacitor 0.53 from the controller\'s 5 V pad is named, and one 1.15 (planted); one 1.25 from it is not {near6[:1]}'] = bool(near6) and '0.53 from U1 pad 14 (VBUS)' in near6[0] and bool(beside_u1(1.15)) and beside_u1(1.25) == []
    # a via at a pad's edge: its hole touching it is named, its own net's too (planted); 0.25 from it is not
    def via_by(d):
        g7 = Gen.__new__(Gen); g7.b = pcbnew.BOARD(); g7.nets = {}
        r7 = pcbnew.FootprintLoad(os.path.join(KLIB, 'Resistor_SMD.pretty'), 'R_0603_1608Metric'); r7.SetReference('R1'); g7.b.Add(r7)
        p7 = min(r7.Pads(), key=lambda p: p.GetPosition().x); p7.SetNet(g7.net('X')); g7.via(pcbnew.ToMM(p7.GetBoundingBox().GetLeft()) - 0.15 - d, 0, 'X'); return vias_at_pads(g7.b)
    res['vias: one whose hole touches a pad, or stands 0.15 from it, is named, its own net\'s too (planted); 0.25 is clear'] = len(via_by(0.0)) == 1 and len(via_by(0.15)) == 1 and via_by(0.25) == []
    thin = thin_rings(g3.b)
    res['rings: the controller as Delta Omega drew it has five plated holes with 0.1 round them (planted)'] = len({q.split(' ')[2] for q in thin}) == 5
    # placing below: the sensor's pull-up goes where its courtyard starts CY_GAP below the sensor's
    s = pcbnew.FootprintLoad(os.path.join(KLIB, 'Package_TO_SOT_SMD.pretty'), 'SOT-23'); s.SetPosition(V(0, 0))
    r = pcbnew.FootprintLoad(os.path.join(KLIB, 'Resistor_SMD.pretty'), 'R_0603_1608Metric'); r.SetPosition(V(-1.5, 0))
    r.SetPosition(V(-1.5, g3.below(s, r))); r.BuildCourtyardCaches()
    gap = pcbnew.ToMM(r.GetCourtyard(pcbnew.F_CrtYd).BBox().GetTop() - s.GetCourtyard(pcbnew.F_CrtYd).BBox().GetBottom())
    res['below: the courtyards CY_GAP apart'] = abs(gap - Gen.CY_GAP) < 1e-6
    # links drawn by rule or the layout refused: two resistors whose pads 1 share a net; a link drawn whole leaves nothing
    # open, one stopped short leaves the net in two pieces, named (planted); a rule that refuses refuses the layout, with
    # its reason and the links left open (planted)
    def pair():
        g4 = Gen.__new__(Gen); g4.b = pcbnew.BOARD(); g4.nets = {}
        for ref, x in (('RA', 0), ('RB', 5)):
            f = pcbnew.FootprintLoad(os.path.join(KLIB, 'Resistor_SMD.pretty'), 'R_0603_1608Metric'); f.SetReference(ref)
            f.SetPosition(V(x, 0)); g4.b.Add(f)
            next(p for p in f.Pads() if p.GetNumber() == '1').SetNet(g4.net('X'))
        ends = [pcbnew.ToMM(next(p for p in f.Pads() if p.GetNumber() == '1').GetPosition().x) for f in g4.b.GetFootprints()]
        return g4, sorted(ends)
    g4, (xa, xb) = pair()
    g4.wire_rest(lambda: g4.track([(xa, 0), (xb, 0)], 'X'))
    res['open links: a link drawn whole leaves none'] = open_links(g4.b) == []
    g4, (xa, xb) = pair()
    g4.track([(xa, 0), (xa + 1, 0)], 'X')
    res['open links: a link stopped short is named, with its two pieces (planted)'] = open_links(g4.b) == ['X (RA pad 1 | RB pad 1)']
    g4, (xa, xb) = pair()
    def refused():
        g4.track([(xa, 0), (xa + 1, 0)], 'X')
        assert False, 'planted'
    try: g4.wire_rest(refused); msg = None
    except SystemExit as e: msg = str(e)
    res['links by rule: a rule that refuses refuses the layout, naming why and the links left open (planted)'] = (
        msg is not None and '(planted)' in msg and msg.endswith('X (RA pad 1 | RB pad 1)'))
    # the parts table: a resistor and a hand-fitted one named from it, and each way the board and the table can disagree
    marks = lambda f: (bool(f.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM), bool(f.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_POS_FILES))
    def named(refs, change=None):
        bp = pcbnew.BOARD()
        for ref in refs:
            f = pcbnew.FootprintLoad(os.path.join(KLIB, 'Resistor_SMD.pretty'), 'R_0603_1608Metric'); f.SetReference(ref); bp.Add(f)
        row = lambda ref, n, fitted: {'ref': ref, 'count': n, 'value': '1M', 'maker': 'M', 'number': 'N1', 'footprint': 'R_0603_1608Metric', 'fitted': fitted}
        tb = {'parts': [row('R1', 1, 'factory'), row('H', 2, 'hand')], 'bare': {'TP1': ''}}
        if change: change(tb)
        try: name_parts(bp, tb)
        except SystemExit as e: return str(e), None
        return '', {f.GetReference(): ([f.GetValue()] + [f.GetFieldText(k) if f.HasField(k) else None for k in FIELDS], marks(f), any(f.GetField(k).IsVisible() for k in FIELDS if f.HasField(k))) for f in bp.GetFootprints()}
    all_ = ('R1', 'H1', 'H2', 'TP1')
    why, got = named(all_)
    res['parts: each is named from the table, its fields hidden; one fitted by hand is not placed, a bare pad is in neither list'] = why == '' and (
        got['R1'] == (['1M', 'M', 'N1', 'factory'], (False, False), False) and got['H2'] == (['1M', 'M', 'N1', 'hand'], (False, True), False) and got['TP1'][1] == (True, True))
    refused = lambda text, refs=all_, change=None: text in named(refs, change)[0]
    res['parts: one the table lacks is refused (planted)'] = refused('C9: 0 rows', (*all_, 'C9'))
    res['parts: one the table has twice is refused (planted)'] = refused('R1: 2 rows', change=lambda q: q['parts'].append(dict(q['parts'][0])))
    res['parts: too few or too many on the board are refused (planted)'] = refused('H: 1 on the board, the table says 2', ('R1', 'H1', 'TP1')) and refused('H: 3 on the board, the table says 2', (*all_, 'H3'))
    res['parts: a bare pad the board lacks is refused (planted)'] = refused('TP1: a bare pad in the table, not on the board', ('R1', 'H1', 'H2'))
    res['parts: another footprint than the table\'s is refused (planted)'] = refused('R1: on R_0603', change=lambda q: q['parts'][0].update(footprint='SOT-23'))
    res['parts: one for the factory with no part number, or no maker, is refused (planted)'] = all(refused('R1: for the factory', change=lambda q: q['parts'][0].update({k: ''})) for k in ('number', 'maker'))
    res['parts: one that says neither factory nor hand is refused (planted)'] = refused('not factory or hand', change=lambda q: q['parts'][1].update(fitted=''))
    # links too close: two tracks 0.25 apart are not, 0.15 apart or crossing (planted) are named; nor are two on different layers, or of one net
    def beside(d, layer=pcbnew.B_Cu, net='B'):
        g5 = Gen.__new__(Gen); g5.b = pcbnew.BOARD(); g5.nets = {}
        g5.track([(0, 0), (10, 0)], 'A', pcbnew.B_Cu); g5.track([(2, d), (8, d)], net, layer); return close_links(g5.b)
    res['close links: 0.25 apart is clear; 0.15 apart, or crossing, is named (planted)'] = beside(W + 0.25) == [] and all(len(q) == 1 and q[0].startswith('A and B on B.Cu') for q in (beside(W + 0.15), beside(0.0)))
    # and the generator writes no board that has one: a track drawn 0.05 from another, its end on that one's pad, by the last rule of a layout (planted)
    class Near(Gen):
        def wire_rest(self, rules):
            super().wire_rest(rules)
            q = next(q for q in self.b.GetTracks() if q.Type() == pcbnew.PCB_TRACE_T and q.GetLayer() == pcbnew.B_Cu and q.GetLength() > pcbnew.FromMM(3))
            x0, y0, x1, y1 = map(pcbnew.ToMM, (q.GetStart().x, q.GetStart().y, q.GetEnd().x, q.GetEnd().y)); n = pcbnew.ToMM(q.GetLength()); dx, dy = (y0 - y1) / n * (W + 0.05), (x1 - x0) / n * (W + 0.05)
            self.track([(x0 + dx, y0 + dy), (x1 + dx, y1 + dy)], 'PLANTED', pcbnew.B_Cu)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, 'left.kicad_pcb')
        try: Near('mikecinq', out, 'left').run(out); why = ''
        except SystemExit as e: why = str(e)
        res['close links: a layout with one is refused, and the file left has no track in it (planted)'] = why.startswith('links closer than') and 'PLANTED' in why and len(pcbnew.LoadBoard(out).GetTracks()) == 0
    res['close links: on the other layer, or of the same net, is clear'] = beside(0.0, pcbnew.F_Cu) == [] and beside(0.1, net='A') == []
    import tempfile
    with tempfile.TemporaryDirectory() as td:                    # (each half as written, so a generator that stops naming its parts, or lets links close up, fails)
        bare = json.load(open(PARTS))['bare']; edge, yards, other, tiny = [], [], [], []; every, wide, room, pegs, below, odd, grounds = [], [], [], [], [], [], []
        for half in ('left', 'right'):
            out = os.path.join(td, half + '.kicad_pcb'); Gen('mikecinq', out, half).run(out); bw = pcbnew.LoadBoard(out)
            every.append(all(f.HasField('Fitted') and f.GetFieldText('Fitted') in ('factory', 'hand') for f in bw.GetFootprints() if f.GetReference() not in bare)); wide.append(close_links(bw) == [])
            s_ = 1 if half == 'left' else -1; o_ = pcbnew.SHAPE_POLY_SET(); bw.GetBoardPolygonOutlines(o_, True); side = pcbnew.ToMM(o_.BBox().GetRight() if s_ > 0 else o_.BBox().GetLeft())
            def by_edge(d):
                t = pcbnew.PCB_TRACK(bw); t.SetStart(V(side - s_ * (d + W / 2), 20)); t.SetEnd(V(side - s_ * (d + W / 2), 24)); t.SetWidth(MM(W)); t.SetLayer(pcbnew.B_Cu); bw.Add(t); n = len(edge_links(bw)); bw.Remove(t); return n
            edge.append((edge_links(bw), by_edge(0.70), by_edge(0.80)))
            def put_by(d, kind):                                 # (other copper with its outer side `d` from the edge)
                x = side - s_ * d; G_ = bw.FindNet('GND')
                if kind == 'a line': g = pcbnew.PCB_SHAPE(bw, pcbnew.SHAPE_T_SEGMENT); g.SetStart(V(x - s_ * 0.1, 20)); g.SetEnd(V(x - s_ * 0.1, 24)); g.SetWidth(MM(0.2)); g.SetLayer(pcbnew.B_Cu)
                elif kind == 'a word': g = pcbnew.PCB_TEXT(bw); g.SetText('GND'); g.SetLayer(pcbnew.F_Cu); g.SetPosition(V(x - s_ * 2, 22)); q = g.GetBoundingBox(); g.Move(pcbnew.VECTOR2I(MM(x) - (q.GetRight() if s_ > 0 else q.GetLeft()), 0))
                else:
                    g = pcbnew.ZONE(bw); ls = pcbnew.LSET(); ls.AddLayer(pcbnew.F_Cu); ls.AddLayer(pcbnew.B_Cu); g.SetLayerSet(ls); g.SetNet(G_); g.SetZoneName('ground'); q = pcbnew.SHAPE_POLY_SET(); q.NewOutline()
                    for u, v in ((x, 20), (x - s_, 20), (x - s_, 24), (x, 24)): q.Append(V(u, v))
                    g.Outline().Append(q); [g.SetFilledPolysList(ly, q) for ly in (pcbnew.F_Cu, pcbnew.B_Cu)]; g.SetIsFilled(True)
                bw.Add(g); w = edge_links(bw); more = [z for z in ground_faults(bw, tuple(map(pcbnew.ToMM, (q0.GetLeft(), q0.GetTop(), q0.GetRight(), q0.GetBottom() - MM(Gen.ANTENNA_PAST))))) if 'nearer the edge' in z] if kind == 'a zone on both sides' else []; bw.Remove(g); return len(w), len(more)
            q0 = next(z for z in bw.Zones() if z.GetIsRuleArea() and z.GetZoneName() == 'antenna').GetBoundingBox(); other.append([put_by(d, k) for d, k in ((0.55, 'a line'), (0.2, 'a word'), (0.55, 'a zone on both sides'))])
            f_ = next(f for f in bw.GetFootprints() if f.GetReference() == 'R1'); own_ = [g for g in f_.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd]; [f_.Remove(g) for g in own_]; p_ = f_.GetPosition()
            t_ = pcbnew.PCB_SHAPE(f_, pcbnew.SHAPE_T_RECT); t_.SetStart(p_ - pcbnew.VECTOR2I(MM(0.1), MM(0.1))); t_.SetEnd(p_ + pcbnew.VECTOR2I(MM(0.1), MM(0.1))); t_.SetLayer(pcbnew.F_CrtYd); t_.SetWidth(MM(0.05)); f_.Add(t_); tiny.append(no_courtyard(bw)); f_.Remove(t_); [f_.Add(g) for g in own_]
            now, bt = no_courtyard(bw), next(f for f in bw.GetFootprints() if f.GetReference() == 'BT1'); mine = [g for g in bt.GraphicalItems() if g.GetLayer() == pcbnew.F_CrtYd]
            for g in mine: bt.Remove(g)
            yards.append((now, no_courtyard(bw))); [bt.Add(g) for g in mine]
            below.append(contacts_below(bw) == []); odd += snags(bw) + under_rib(bw)
            q = next(z for z in bw.Zones() if z.GetIsRuleArea() and z.GetZoneName() == 'antenna').GetBoundingBox(); grounds += ground_faults(bw, tuple(map(pcbnew.ToMM, (q.GetLeft(), q.GetTop(), q.GetRight(), q.GetBottom() - MM(Gen.ANTENNA_PAST)))))
            room.append(hand_room(bw) == [] and thin_rings(bw) == [] and vias_at_pads(bw) == [])
            pegs.append(all(sorted((round(pcbnew.ToMM(p.GetDrillSize().x), 2), round(pcbnew.ToMM(p.GetDrillSize().y), 2)) for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH) == [(1.1, 1.1), (1.1, 1.1), (1.3, 1.3), (1.4, 1.98)] for f in bw.GetFootprints() if f.GetReference().startswith('SW')))
        res['contacts: from below each is bare 0.5 round its hole, on both boards the generator writes'] = all(below)
        res['snags: no short step, odd angle, small jog or doubled link, and nothing under a switch\'s rib, on either board the generator writes'] = odd == []
        def antenna(bs):
            q = next(z for z in bs.Zones() if z.GetIsRuleArea() and z.GetZoneName() == 'antenna').GetBoundingBox(); return tuple(map(pcbnew.ToMM, (q.GetLeft(), q.GetTop(), q.GetRight(), q.GetBottom() - MM(Gen.ANTENNA_PAST))))
        res['ground: on both sides, on every switch\'s frame, clear of the edge and the antenna, bare at the screw hole, on both boards the generator writes'] = grounds == []
        def ground_after(change, fill=True):
            bs = pcbnew.LoadBoard(out); change(bs)
            if fill: pcbnew.ZONE_FILLER(bs).Fill(bs.Zones())
            return ground_faults(bs, antenna(bs))
        pours = lambda bs: [z for z in bs.Zones() if z.GetZoneName() == 'ground']; ring = lambda bs: next(g for g in bs.GetDrawings() if g.GetLayer() == pcbnew.F_Mask)
        def add_box(bs, x0, y0, x1, y1, ly=pcbnew.B_Cu):
            z = pcbnew.ZONE(bs); z.SetLayer(ly); z.SetNet(bs.FindNet('GND')); z.SetZoneName('ground'); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER); z.SetAssignedPriority(3); z.Outline().NewOutline()
            for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)): z.Outline().Append(V(x, y))
            bs.Add(z)
        def off_net(bs): next(p for f in bs.GetFootprints() if f.GetReference() == 'SW3' for p in f.Pads() if p.GetNumber() == '3').SetNet(bs.FindNet('R1'))
        def to_edge(bs): q = bs.GetBoardEdgesBoundingBox(); T = pcbnew.ToMM; add_box(bs, T(q.GetLeft()), T(q.GetTop()), T(q.GetRight()), T(q.GetBottom()))
        def by_antenna(bs): a = antenna(bs); add_box(bs, a[0] - 4, a[3] + 2.2, a[2] + 4, a[3] + 4.5)
        def by_plus(ref):                                        # (copper laid as filled, since the filler keeps the rule)
            def f(bs):
                c = next(p for q in bs.GetFootprints() if q.GetReference() == ref for p in q.Pads() if p.GetNetname() == 'BAT+').GetBoundingBox(); T = pcbnew.ToMM
                add_box(bs, T(c.GetRight()) + 0.6, T(c.GetTop()), T(c.GetRight()) + 1.0, T(c.GetBottom()), pcbnew.F_Cu); z = next(z for z in pours(bs) if z.GetAssignedPriority() == 3); z.SetFilledPolysList(pcbnew.F_Cu, pcbnew.SHAPE_POLY_SET(z.Outline())); z.SetIsFilled(True)
            return f
        for ref in ('BT1', 'U1'):
            res[f'ground: copper 0.6 from the battery\'s plus at {ref} is found (planted)'] = any(f'to {ref} pad' in q for q in ground_after(by_plus(ref), fill=False))
        def link_in_it(bs): t = next(t for t in bs.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T and t.GetNetname() == 'R1' and t.GetLayer() == pcbnew.B_Cu and t.GetLength() > MM(3)); t.Move(pcbnew.VECTOR2I(MM(0.1), MM(0.1)))
        def hole_moved(bs): next(p for f in bs.GetFootprints() if f.GetReference() == 'SW3' for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH).Move(pcbnew.VECTOR2I(MM(0.1), 0))
        def via_in_ring(bs): g = Gen.__new__(Gen); g.b, g.nets = bs, {}; g.net = bs.FindNet; c = ring(bs).GetCenter(); g.via(pcbnew.ToMM(c.x), pcbnew.ToMM(c.y) + 1.95, 'GND')
        res['ground: a via in the ring is found (planted)'] = (lambda w: len(w) == 1 and w[0].startswith('a via in the ring'))(ground_after(via_in_ring, fill=False))
        for what, change, said in (('a link 0.2 from it', link_in_it, 'to another net'), ('a bare hole 0.2 from it', hole_moved, 'to a bare hole')):
            w = ground_after(change, fill=False); res[f'ground: {what} is found (planted)'] = w != [] and all(said in q for q in w)
        for what, change in (('a ring beside its hole', lambda bs: ring(bs).Move(pcbnew.VECTOR2I(MM(-0.3), 0))), ('a ring drawn thin', lambda bs: ring(bs).SetWidth(MM(0.05)))):
            res[f'ground: {what} is found (planted)'] = any('not round the screw hole' in q for q in ground_after(change, fill=False))
        def under_ring(bs): g = Gen.__new__(Gen); g.b, g.nets = bs, {}; g.net = bs.FindNet; c = ring(bs).GetCenter(); g.track([(pcbnew.ToMM(c.x) - 1.9, pcbnew.ToMM(c.y) - 1), (pcbnew.ToMM(c.x) - 1.9, pcbnew.ToMM(c.y) + 1)], 'R1')
        for what, change, said in (('a frame pad on another net', off_net, 'SW3: a frame pad on R1'), ('copper out to the edge', to_edge, 'nearer the edge than'), ('copper by the antenna', by_antenna, 'near the antenna'),
                                   ('a side with none', lambda bs: [bs.Delete(z) for z in pours(bs) if z.GetLayer() == pcbnew.B_Cu], 'B.Cu: 0 mm2'), ('no ring', lambda bs: bs.Delete(ring(bs)), '0 rings'),
                                   ('a link bared in the ring', under_ring, 'bares R1'), ('a ring off the copper', lambda bs: ring(bs).Move(pcbnew.VECTOR2I(MM(-300), 0)), '0% of it')):
            w = ground_after(change); res[f'ground: {what} is found (planted)'] = any(said in q for q in w)
        def odd_one(change):                                     # (the last board with one small shape put in)
            bs = pcbnew.LoadBoard(out); g = Gen.__new__(Gen); g.b, g.nets = bs, {}; g.net = lambda n: bs.FindNet(n); change(bs, g); return snags(bs) + under_rib(bs)
        def step(bs, g):
            p = next(p for f in bs.GetFootprints() if f.GetReference() == 'SW3' for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetNumber() == '1')
            p.DeletePrimitivesList(pcbnew.F_Cu); p.AddPrimitivePoly(pcbnew.F_Cu, pcbnew.VECTOR_VECTOR2I([V(x, y) for x, y in ((-0.9, -1.5), (0.65, -1.5), (0.65, -0.5), (0.74, -0.5), (0.74, 1), (-0.9, 1))]), 0, True)
        for what, change, said in (('a step in a pad', step, 'SW3 pad 1: a step of 0.09'), ('a slanted link', lambda bs, g: g.track([(200, 0), (205, 0.1)], 'R1'), 'degrees'),
                                   ('a small jog', lambda bs, g: g.track([(200, 0), (200, 5), (200.2, 5.2), (200.2, 9)], 'R1'), 'a jog of 0.28'), ('a link under a switch\'s rib', lambda bs, g: (lambda c: g.track([(c.x / 1e6 + 0.43, c.y / 1e6 - 1), (c.x / 1e6 + 0.43, c.y / 1e6 + 1.6)], 'R1'))(next(f for f in bs.GetFootprints() if f.GetReference() == 'SW3').GetPosition()), 'SW3: R1 under the rib'),
                                   ('a link drawn twice', lambda bs, g: (g.track([(200, 0), (200, 5)], 'R1'), g.track([(200, 5), (200, 0)], 'R1')), 'drawn twice')):
            w = odd_one(change); res[f'snags: {what} is found (planted)'] = len(w) == 1 and said in w[0]
        def spoil(change):                                       # (one contact of the last board spoiled by itself, then put back by reading the board again)
            bs = pcbnew.LoadBoard(out); p = next(p for f in bs.GetFootprints() if f.GetReference() == 'SW3' for p in f.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH and p.GetNumber() == '1'); change(p); return contacts_below(bs)
        def of(points): return lambda p: (p.DeletePrimitivesList(pcbnew.B_Cu), p.SetSize(pcbnew.B_Cu, pcbnew.VECTOR2I(MM(0.2), MM(0.2))), p.AddPrimitivePoly(pcbnew.B_Cu, pcbnew.VECTOR_VECTOR2I([V(x, y) for x, y in points]), 0, True))
        def shut(ly):
            def f(p): q = p.GetLayerSet(); q.RemoveLayer(ly); p.SetLayerSet(q)
            return f
        circle = lambda r, a=0, z=360: [(r * math.cos(math.radians(i)), r * math.sin(math.radians(i))) for i in range(a, z, 4)]
        for what, change in (('the whole pad', lambda p: p.Padstack().SetMode(pcbnew.PADSTACK.MODE_NORMAL)), ('a ring of 0.27', of(circle(0.82))), ('half a ring', of(circle(1.05, 0, 184))),
                             ('a wedge', of([(0, 0), *circle(1.05, 250, 292)])), ('a pad too small on both sides', lambda p: (p.Padstack().SetMode(pcbnew.PADSTACK.MODE_NORMAL), p.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE), p.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(MM(1.3), MM(1.3))))), ('one covered from below', shut(pcbnew.B_Mask)), ('one covered on the top', shut(pcbnew.F_Mask)),
                             ('a mask opening smaller than its pad', lambda p: p.SetLocalSolderMaskMargin(MM(-0.3)))):
            res[f'contacts: {what} is found (planted)'] = [w.split(':')[0] for w in spoil(change)][:1] == ['SW3 pad 1']
        res['parts: every part on both boards the generator writes says what it is and who fits it'] = all(every)
        res['close links: none on either board the generator writes'] = all(wide)
        res['edge: no link nearer than 0.75 to the edge on either board; one 0.70 from it is named, one 0.80 is not (planted)'] = edge == [([], 1, 0)] * 2
        res[f'edge: a line drawn on copper, a word, and one ground zone on both sides, each less than 0.75 from the edge, are found; the zone by the ground copper\'s own check too (planted) {other}'] = all(a[0][0] == 1 and a[1][0] == 1 and a[2] == (2, 2) for a in other) and len(other) == 2
        res['courtyards: one of 0.2 by 0.2 in the middle of a resistor is as good as none (planted)'] = tiny == [['R1']] * 2
        res['courtyards: every part on both boards has one that covers its pads; the battery\'s pads without theirs are named (planted)'] = yards == [([], ['BT1'])] * 2
        res['hand room, rings, vias at pads: none on either board the generator writes'] = all(room)
        res['locating holes: a switch\'s four are drawn over what the pegs need, on both boards'] = all(pegs)
    # What a board depends on: this repository's files and the six kinds of footprint it takes from the installed KiCad's libraries (KLIB), so another KiCad may draw another board. Nothing in the
    # environment: no script here or in case/ names a way to read it, whatever it is imported as. (A setting read some other way, from a file outside or a program run, this doesn't see.)
    import ast, glob
    def asks(t):
        said = [n for q in ast.walk(ast.parse(t)) for n in ([q.id] if isinstance(q, ast.Name) else [q.attr] if isinstance(q, ast.Attribute) else [a.name for a in q.names] if isinstance(q, ast.ImportFrom) else [q.value] if isinstance(q, ast.Constant) else [])]
        return any(n in ('environ', 'environb', 'getenv', 'getenvb', 'expandvars') for n in said)
    own = open(os.path.abspath(__file__)).read(); cut = own.index('def selftest():'); files = [f for f in sorted(glob.glob(os.path.join(HERE, '*.py')) + glob.glob(os.path.join(HERE, '..', 'case', '*.py'))) if os.path.abspath(f) != os.path.abspath(__file__)]
    res['environment: no script that makes a board or a case asks it; each of five ways to ask is found (planted)'] = len(files) >= 5 and not asks(own[:cut]) and not any(asks(open(f).read()) for f in files) and all(asks(t) for t in (
        "g = float(os.environ.get('GAP', '3'))", "g = os.getenv('GAP')", 'from os import environ as e', "g = os.path.expandvars('$GAP')", "g = getattr(os, 'environ')['GAP']"))
    for name, v in res.items(): print('ok  ' if v else 'FAIL', name)
    sys.exit(0 if all(res.values()) else 1)

if __name__ == '__main__':
    if sys.argv[1] == '--selftest': selftest()
    preset, out = sys.argv[1], sys.argv[2]
    half = sys.argv[3] if len(sys.argv) > 3 else 'left'
    assert half in ('left', 'right'), 'half must be left or right'
    Gen(preset, out, half).run(out)
    shutil.copyfile(os.path.join(HERE, 'jlc-2layer.kicad_dru'), os.path.splitext(out)[0] + '.kicad_dru')
    print('wrote', out)
