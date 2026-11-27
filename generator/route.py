"""Route the links the generator leaves open with Freerouting: on the ortholinear and Ergonaut-like presets, whose layouts
the generator's rules for the controller's last links do not fit. A board with nothing open (mikecinq, the default) is
written unchanged, without running it.

Run with KiCad's own Python:
  "$KICAD_PY" generator/route.py IN.kicad_pcb OUT.kicad_pcb   (FREEROUTING_JAR and JAVA override the defaults)
Every track the generator drew by rule is locked first, so the autorouter only adds what is missing.
"""
import os, shutil, subprocess, sys, tempfile
import pcbnew
from somite_gen import fixed_ids

src, out = sys.argv[1], sys.argv[2]
# The Java build of Freerouting 2.5.0 (its native macOS build fails while serializing board items).
JAR = os.environ.get('FREEROUTING_JAR', os.path.expanduser('~/.local/share/freerouting/2.5.0/freerouting-2.5.0.jar'))
JAVA = os.environ.get('JAVA', '/opt/homebrew/opt/openjdk/bin/java')
MM = pcbnew.FromMM

def load():
    # The router's own rules, above the manufacturing minimums in jlc-2layer.kicad_dru: 0.2 mm tracks, 0.25 mm clearance,
    # and 0.15 mm as the narrowest track, where the router thins a track to reach a small pad.
    bd = pcbnew.LoadBoard(src)
    ds = bd.GetDesignSettings()
    ds.m_TrackMinWidth = MM(0.15)
    nc = ds.m_NetSettings.GetDefaultNetclass(); nc.SetClearance(MM(0.25)); nc.SetTrackWidth(MM(0.2))
    for t in bd.GetTracks(): t.SetLocked(True)
    for f in bd.GetFootprints(): f.SetLocked(True)
    return bd

def fence(bd):
    # The router is only told the outer board edge. Fence every cut-out (the windows under the controller, the switch
    # pin slots) and every drilled mechanical hole with the 0.5 mm copper-to-edge rule, as keep-outs it must route around.
    outl = pcbnew.SHAPE_POLY_SET(); bd.GetBoardPolygonOutlines(outl, False)
    areas = []
    for i in range(outl.OutlineCount()):
        for h in range(outl.HoleCount(i)):
            ps = pcbnew.SHAPE_POLY_SET(); ps.AddOutline(outl.Hole(i, h)); areas.append(ps)
    for f in bd.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                ps = pcbnew.SHAPE_POLY_SET(); p.TransformHoleToPolygon(ps, 0, MM(0.01), pcbnew.ERROR_OUTSIDE); areas.append(ps)
    layers = pcbnew.LSET(); layers.AddLayer(pcbnew.F_Cu); layers.AddLayer(pcbnew.B_Cu)
    for ps in areas:
        ps.Inflate(MM(0.5), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, MM(0.01))
        z = pcbnew.ZONE(bd); z.SetIsRuleArea(True); z.SetLayerSet(layers)
        z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowPads(False); z.SetDoNotAllowZoneFills(True)
        z.Outline().Append(ps); bd.Add(z)              # copy in: SetOutline takes ownership Python cannot give
    return len(areas)

# a board the generator drew whole by rule (mikecinq, both halves) has nothing to route: it is written as it is, and
# Freerouting (and Java) is not run
whole = pcbnew.LoadBoard(src); whole.BuildConnectivity()
if whole.GetConnectivity().GetUnconnectedCount(True) == 0:
    shutil.copyfile(src, out)
    rules = os.path.splitext(src)[0] + '.kicad_dru'
    if os.path.exists(rules): shutil.copyfile(rules, os.path.splitext(out)[0] + '.kicad_dru')
    print('routed ->', out, '| nothing to route: every link drawn by rule; Freerouting not run')
    sys.exit(0)

work = tempfile.mkdtemp(prefix='somite-route-')
dsn, ses = os.path.join(work, 'board.dsn'), os.path.join(work, 'board.ses')
fb = load(); fenced = fence(fb)                 # the fenced copy is only for the router; the saved board has no fences
assert pcbnew.ExportSpecctraDSN(fb, dsn), 'DSN export failed'
b = load()
# one optimiser thread, so the same board file in gives the same routing out (two separately written copies of one
# board can still route differently)
r = subprocess.run([JAVA, '-Djava.awt.headless=true', '--enable-final-field-mutation=ALL-UNNAMED', '-jar', JAR,
                    '-de', dsn, '-do', ses, '-mp', os.environ.get('ROUTE_PASSES', '120'), '-mt', '1', '--gui.enabled=false',
                    '--router.copperToEdgeClearanceUm=500', '--usage_and_diagnostic_data.disable_analytics=true'],
                   capture_output=True, text=True, timeout=900)
log = os.path.join(work, 'freerouting.log'); open(log, 'w').write(r.stdout + r.stderr)
if 'analytics' in (r.stdout + r.stderr).lower() and 'disabled' not in (r.stdout + r.stderr).lower():
    print('warning: Freerouting mentioned analytics; check the log')
if not os.path.exists(ses):
    sys.exit(f'Freerouting wrote no session; log: {log}')
assert pcbnew.ImportSpecctraSES(b, ses), 'SES import failed'

# Freerouting leaves vias that join nothing on one of their layers, and the stubs that lead to them: remove both
def touches(item, pt, layer):
    on = item.IsOnLayer(layer) if item.GetClass() in ('PCB_VIA', 'PAD') else item.GetLayer() == layer
    return on and item.HitTest(pt)
pads = [p for f in b.GetFootprints() for p in f.Pads()]
live = list(b.GetTracks())                    # find them all first: removing items breaks KiCad 10's iterators
dead = []
while True:
    gone = []
    for t in live:
        others = [o for o in live if o is not t and o.GetNetCode() == t.GetNetCode()] + \
                 [p for p in pads if p.GetNetCode() == t.GetNetCode()]
        if t.GetClass() == 'PCB_VIA':
            if sum(any(touches(o, t.GetPosition(), l) for o in others) for l in (pcbnew.F_Cu, pcbnew.B_Cu)) < 2:
                gone.append(t)
        elif not all(any(touches(o, e, t.GetLayer()) for o in others) for e in (t.GetStart(), t.GetEnd())):
            gone.append(t)
    if not gone: break
    live = [t for t in live if t not in gone]; dead += gone
for t in dead: b.Remove(t)
removed = len(dead)
fixed_ids(b)                                   # the router's tracks too: the routed board written the same each time
pcbnew.SaveBoard(out, b)
rules = os.path.splitext(src)[0] + '.kicad_dru'                 # the manufacturing rules travel with the board
if os.path.exists(rules): shutil.copyfile(rules, os.path.splitext(out)[0] + '.kicad_dru')
print('routed ->', out, f'| {fenced} cut-outs and holes fenced | removed {removed} dangling vias and stubs | log:', log)
