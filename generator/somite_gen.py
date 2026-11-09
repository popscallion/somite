"""Generate a Somite half PCB from a stagger preset.

Run with KiCad's own Python (it carries the pcbnew module):
  "$KICAD_PY" generator/somite_gen.py PRESET OUT.kicad_pcb
The switch, controller and reset footprints come from Delta Omega's tested left board (pcb/), so the parts that
are known to work are reused unchanged, except that each key's diode becomes its own SOD-123 part.
"""
import json, os, sys
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STOCK = os.path.join(REPO, 'pcb', 'delta-omega-rev4-handsolder-left.kicad_pcb')
KLIB = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints'
MM = pcbnew.FromMM
W = 0.2                      # signal track width, as stock
COLS = ['pinky', 'ring', 'middle', 'index', 'inner']

def V(x, y): return pcbnew.VECTOR2I(MM(x), MM(y))

class Gen:
    def __init__(self, preset, out):
        cfg = json.load(open(os.path.join(HERE, 'presets.json')))
        p = cfg['presets'][preset]
        self.px, self.py = cfg['pitch_x'], cfg['pitch_y']
        self.stag, self.indrop = p['stagger'], p['inboard_thumb_drop']
        src = pcbnew.LoadBoard(STOCK)
        # A fresh board with the stock design rules (emptying the stock board breaks KiCad 10's Python iterators).
        self.b = pcbnew.NewBoard(out)
        self.b.SetDesignSettings(src.GetDesignSettings()); self.b.SetCopperLayerCount(2)
        tpl = {f.GetReference(): f for f in src.GetFootprints()}
        self.keep = {}                                           # stock footprints, copied fresh for each use
        for k in ('SW16', 'MCU2', 'RST1', 'TH1'):
            f = pcbnew.FOOTPRINT(tpl[k]); f.SetOrientationDegrees(0); self.keep[k] = f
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

    # ---- keys -------------------------------------------------------------------------------------------
    def key_positions(self):
        k = []
        for c in range(5):
            for r in range(3): k.append((c, r, c * self.px, self.stag[c] + r * self.py))
        ty = self.stag[4] + 3 * self.py
        k.append((3, 3, 3 * self.px, self.stag[3] + 3 * self.py))      # thumb under index
        k.append((4, 3, 4 * self.px, ty))                                # thumb under inner
        k.append((5, 3, 5 * self.px, ty + self.indrop))                  # inboard thumb, own column
        return k

    def add_key(self, i, c, r, x, y):
        sw = self.load('SW16')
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
        d = pcbnew.FootprintLoad(os.path.join(KLIB, 'Diode_SMD.pretty'), 'D_SOD-123')
        d = self.place(d, f'D{i}', x + 0.5, y - 2.65)
        for pd in d.Pads(): pd.SetNet(self.net(row if pd.GetNumber() == '1' else mid))   # pad 1 = cathode = row
        X = lambda dx, dy: (x + dx, y + dy)
        # per-key template, from Delta Omega's key wiring
        self.track([X(2.2, -6.8), X(0.43, -5.03), X(0.43, 1.57), X(-0.5, 2.4)], col)
        self.track([X(-1.15, -2.65), X(-1.2, -6.8), X(-2.51, -8.11), X(-3.09, -8.11)], row)
        self.via(*X(-3.09, -8.11), row)
        self.track([X(-0.5 + 2.3, 2.4), X(1.8, 0.07), X(2.15, -0.33), X(2.15, -2.65)], mid)
        # board area for this key: the whole key cell between neighbours; at the outer edges, copper + 0.55 mm
        # (the stock rule is 0.5 mm copper-to-edge). Top: the row via reaches y - 8.41.
        edge = 0.55
        self.outline.append((x - (7.475 + edge if c == 0 else self.px / 2), y - (8.41 + edge),
                             x + (7.4 + edge if c == 5 else self.px / 2), y + self.py / 2))
        return col, row

    def wire_columns(self, keys):
        bycol = {}
        for (c, r, x, y) in keys: bycol.setdefault(c, []).append((r, x, y))
        for c, ks in bycol.items():
            ks.sort()
            for (r0, x0, y0), (r1, x1, y1) in zip(ks, ks[1:]):
                net = f'C{c+1}'
                # test pad to test pad, up the right side of the upper key (clear of its pin slot), as stock does
                self.track([(x1 + 2.2, y1 - 6.8), (x1 + 4.2, y1 - 6.8), (x0 + 4.2, y0 - 6.8), (x0 + 2.2, y0 - 6.8)], net)

    def wire_rows(self, keys):
        byrow = {}
        for (c, r, x, y) in keys: byrow.setdefault(r, []).append((x, y))
        for r, ks in byrow.items():
            ks.sort()
            for (x0, y0), (x1, y1) in zip(ks, ks[1:]):
                # across, then a vertical step in the gap between the two columns (each row on its own lane, so no
                # two rows' steps can meet whatever the stagger), then across into the next key's row via
                # the step sits inside the HIGHER column's board area, one lane per row (0.6 mm apart), 1 mm in from
                # the column boundary so the rounded board corners stay clear; lanes stay inside the switch locating holes
                side = 1 if y1 < y0 else -1
                gx = (x0 + x1) / 2 + side * (1.0 + 0.6 * (r % 3))
                self.track([(x0 - 3.09, y0 - 8.11), (gx, y0 - 8.11), (gx, y1 - 8.11), (x1 - 3.09, y1 - 8.11)],
                           f'R{r+1}', pcbnew.B_Cu)

    # ---- outline ----------------------------------------------------------------------------------------
    def add_outline(self):
        ps = pcbnew.SHAPE_POLY_SET()
        for (x0, y0, x1, y1) in self.outline:
            ps.NewOutline()
            for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)): ps.Append(MM(x), MM(y))
        ps.Simplify()
        plain = ps.CloneDropTriangulation() if hasattr(ps, 'CloneDropTriangulation') else pcbnew.SHAPE_POLY_SET(ps)
        r, acc, RND = MM(0.8), MM(0.01), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS
        ps.Inflate(r, RND, acc); ps.Simplify(); ps.Deflate(r, RND, acc); ps.Simplify()   # round the inside corners
        ps.Deflate(r, RND, acc); ps.Simplify(); ps.Inflate(r, RND, acc); ps.Simplify()   # and the outside ones
        if ps.IsSelfIntersecting() or ps.OutlineCount() != 1:
            print('outline rounding failed; using square corners'); ps = plain
        s = pcbnew.PCB_SHAPE(self.b); s.SetShape(pcbnew.SHAPE_T_POLY); s.SetPolyShape(ps)
        s.SetLayer(pcbnew.Edge_Cuts); s.SetWidth(MM(0.1)); s.SetFilled(False); self.b.Add(s)

    # ---- controller tower: controller, then battery, beside the inner column, above the inboard thumb
    XIAO_PINS = {'1': 'C1', '2': 'C2', '3': 'C3', '4': 'C4', '5': 'C5', '6': 'R1', '7': 'R2', '8': 'R4', '9': 'R3',
                 '10': 'C6', '11': 'HALL', '12': '3V3', '13': 'GND', '14': 'VBUS', '15': 'BAT+', '21': 'RST'}
    TOWER_GAP = float(os.environ.get('SOMITE_TOWER_GAP', '3.0'))
    BATTERY = (13.5, 37.0)       # pocket for a protected 301230 cell, wires leaving the top end
    def add_tower(self, keys):
        t3 = keys[-1]
        x0 = 4 * self.px + 7.9 + self.TOWER_GAP          # routing channel between the inner column and the tower
        x1 = max(t3[2] + 7.95, x0 + 2 * (9.285 + 0.55))     # controller pads reach 9.285 mm from its centre
        cx = (x0 + x1) / 2
        key_top = min(y for (_, _, _, y) in keys) - 8.96
        t3_top = t3[3] - 7.8
        need = 23.95 + 0.5 + self.BATTERY[1] + 0.5      # controller incl. its lower cut-out, gaps, battery
        top = min(key_top, t3_top - need)
        self.tower_bump = key_top - top                   # how far the tower rises above the keys
        u = self.place(self.load('MCU2'), 'U1', cx, top + 10.9)
        for pd in u.Pads():
            n = self.XIAO_PINS.get(pd.GetNumber())
            if n: pd.SetNet(self.net(n))
        by0 = top + 23.95 + 0.5
        self.battery = (cx - self.BATTERY[0] / 2, by0, cx + self.BATTERY[0] / 2, by0 + self.BATTERY[1])
        r = pcbnew.PCB_SHAPE(self.b); r.SetShape(pcbnew.SHAPE_T_RECT)
        r.SetStart(V(self.battery[0], self.battery[1])); r.SetEnd(V(self.battery[2], self.battery[3]))
        r.SetLayer(pcbnew.F_Fab); r.SetWidth(MM(0.15)); self.b.Add(r)
        bp = self.place(self.load('TH1'), 'BT1', cx, by0 + 2.0)
        for pd in bp.Pads(): pd.SetNet(self.net('GND' if pd.GetNumber() == '1' else 'BAT+'))
        # reset button on the back edge, over the inner column, pushed from the back (as stock)
        rst = self.place(self.load('RST1'), 'SW_RST1', 4 * self.px + 1.0, top + 1.96)
        for pd in rst.Pads(): pd.SetNet(self.net('RST' if pd.GetNumber() in ('1', '3') else 'GND'))
        # magnetic sensor (omnipolar Hall switch, SOT-23) and its 0.1 uF capacitor; final spot follows the case magnet
        h = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'Package_TO_SOT_SMD.pretty'), 'SOT-23'), 'U2',
                       4 * self.px - 5.0, top + 2.2)
        for pd in h.Pads(): pd.SetNet(self.net({'1': '3V3', '2': 'HALL', '3': 'GND'}[pd.GetNumber()]))
        c = self.place(pcbnew.FootprintLoad(os.path.join(KLIB, 'Capacitor_SMD.pretty'), 'C_0603_1608Metric'), 'C1',
                       4 * self.px - 8.0, top + 2.2, 90)
        for pd in c.Pads(): pd.SetNet(self.net('3V3' if pd.GetNumber() == '1' else 'GND'))
        self.outline.append((x0 - 0.8, top, x1, self.battery[3] + 0.5))
        self.outline.append((4 * self.px - 10.5, top, x0, max(self.stag[3], self.stag[4]) - 8.96 + 1.0))

    def run(self, out):
        keys = self.key_positions()
        for i, (c, r, x, y) in enumerate(keys, 1): self.add_key(i, c, r, x, y)
        self.wire_columns(keys); self.wire_rows(keys)
        self.add_tower(keys)
        self.add_outline()
        pcbnew.SaveBoard(out, self.b)
        print(f'tower rises {self.tower_bump:.1f} mm above the keys; battery pocket {self.battery}')
        return keys

if __name__ == '__main__':
    preset, out = sys.argv[1], sys.argv[2]
    Gen(preset, out).run(out)
    print('wrote', out)
