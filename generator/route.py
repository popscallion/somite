"""Route the links the generator leaves open (controller fan-out, reset, sensor, battery) with Freerouting.

Run with KiCad's own Python:
  FREEROUTING=/path/to/freerouting-cli "$KICAD_PY" generator/route.py IN.kicad_pcb OUT.kicad_pcb
Every track the generator drew by rule is locked first, so the autorouter only adds what is missing.
Needs the Java build of Freerouting: the 2.5.0 native macOS build fails while serializing board items.
"""
import os, subprocess, sys, tempfile
import pcbnew

src, out = sys.argv[1], sys.argv[2]
fr = os.environ.get('FREEROUTING', os.path.expanduser('~/.local/share/freerouting/2.5.0/freerouting-cli'))
b = pcbnew.LoadBoard(src)
for t in b.GetTracks(): t.SetLocked(True)
for f in b.GetFootprints(): f.SetLocked(True)
work = tempfile.mkdtemp(prefix='somite-route-')
dsn, ses = os.path.join(work, 'board.dsn'), os.path.join(work, 'board.ses')
assert pcbnew.ExportSpecctraDSN(b, dsn), 'DSN export failed'
r = subprocess.run([fr, '-de', dsn, '-do', ses, '-mp', '40', '--router.copperToEdgeClearanceUm=500',
                    '--usage_and_diagnostic_data.disable_analytics=true'],
                   capture_output=True, text=True, timeout=900)
log = os.path.join(work, 'freerouting.log'); open(log, 'w').write(r.stdout + r.stderr)
if not os.path.exists(ses):
    sys.exit(f'Freerouting wrote no session; log: {log}')
assert pcbnew.ImportSpecctraSES(b, ses), 'SES import failed'
pcbnew.SaveBoard(out, b)
print('routed ->', out, '| log:', log)
