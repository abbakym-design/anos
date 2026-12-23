#!/usr/bin/python3
"""State-guard: default backup+apply, customization mode preserves, non-candidate no-op."""
import importlib.util
import json
import os
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location('anos_state_guard', Path(__file__).parents[2] / 'image/anos-state-guard.py')
g = importlib.util.module_from_spec(spec)
root = Path(tempfile.mkdtemp())
(root / 'ANOS/slots').mkdir(parents=True)
active, candidate = 'a' * 64, 'b' * 64
(root / 'ANOS/slots/boot.cfg').write_text('# active=%s\n# candidate=%s\n' % (active, candidate))
for generation, version in ((active, 98), (candidate, 99)):
    slot = root / 'ANOS/slots' / generation
    slot.mkdir()
    (slot / 'manifest.json').write_text(json.dumps({'version': version}))
snap = root / 'snap'; snap.mkdir()
(snap / 'index.html').write_text('new1')
(snap / 'renderer.js').write_text('new2')
app = root / 'app'; app.mkdir()
(app / 'index.html').write_text('user1')
(app / 'renderer.js').write_text('new2')
os.environ['ANOS_GUARD_CARRIER'] = str(root)
os.environ['ANOS_GUARD_SNAPSHOT'] = str(snap)
os.environ['ANOS_GUARD_APP'] = str(app)
spec.loader.exec_module(g)
g._running = lambda: candidate
assert g.main() == 0
assert (app / 'index.html').read_text() == 'new1'
record = json.loads((root / 'ANOS/customizations/latest.json').read_text())
assert record['applied'] and record['files'] == ['index.html']
assert (root / record['backup'] / 'index.html').read_text() == 'user1'
(root / 'ANOS/state-guard-policy.json').write_text('{"preserveCustomizations":true}')
(app / 'index.html').write_text('user1')
assert g.main() == 0 and (app / 'index.html').read_text() == 'user1'
g._running = lambda: None
(app / 'index.html').write_text('user1')
assert g.main() == 0 and (app / 'index.html').read_text() == 'user1'
print('state-guard tests: OK')
