"""Route the links the generator leaves open (controller fan-out, reset, sensor, battery) with Freerouting.

Run with KiCad's own Python:
  "$KICAD_PY" generator/route.py IN.kicad_pcb OUT.kicad_pcb   (FREEROUTING_JAR and JAVA override the defaults)
Every track the generator drew by rule is locked first, so the autorouter only adds what is missing.
"""
import os, subprocess, sys, tempfile
import pcbnew

src, out = sys.argv[1], sys.argv[2]
# The Java build of Freerouting 2.5.0 (its native macOS build fails while serializing board items).
JAR = os.environ.get('FREEROUTING_JAR', os.path.expanduser('~/.local/share/freerouting/2.5.0/freerouting-2.5.0.jar'))
JAVA = os.environ.get('JAVA', '/opt/homebrew/opt/openjdk/bin/java')
b = pcbnew.LoadBoard(src)
# Rules for the router and the check: 0.2 mm tracks, 0.25 mm clearance (the hole-clearance rule), and 0.15 mm as the
# narrowest track, where the router thins a track to reach a small pad (JLC's own minimum is 0.10 mm).
ds = b.GetDesignSettings()
ds.m_TrackMinWidth = pcbnew.FromMM(0.15)
nc = ds.m_NetSettings.GetDefaultNetclass(); nc.SetClearance(pcbnew.FromMM(0.25)); nc.SetTrackWidth(pcbnew.FromMM(0.2))
for t in b.GetTracks(): t.SetLocked(True)
for f in b.GetFootprints(): f.SetLocked(True)
work = tempfile.mkdtemp(prefix='somite-route-')
dsn, ses = os.path.join(work, 'board.dsn'), os.path.join(work, 'board.ses')
assert pcbnew.ExportSpecctraDSN(b, dsn), 'DSN export failed'
r = subprocess.run([JAVA, '-Djava.awt.headless=true', '--enable-final-field-mutation=ALL-UNNAMED', '-jar', JAR,
                    '-de', dsn, '-do', ses, '-mp', os.environ.get('ROUTE_PASSES', '120'), '--gui.enabled=false',
                    '--router.copperToEdgeClearanceUm=500', '--usage_and_diagnostic_data.disable_analytics=true'],
                   capture_output=True, text=True, timeout=900)
log = os.path.join(work, 'freerouting.log'); open(log, 'w').write(r.stdout + r.stderr)
if 'analytics' in (r.stdout + r.stderr).lower() and 'disabled' not in (r.stdout + r.stderr).lower():
    print('warning: Freerouting mentioned analytics; check the log')
if not os.path.exists(ses):
    sys.exit(f'Freerouting wrote no session; log: {log}')
assert pcbnew.ImportSpecctraSES(b, ses), 'SES import failed'
pcbnew.SaveBoard(out, b)
print('routed ->', out, '| log:', log)
