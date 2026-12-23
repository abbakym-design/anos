#!/usr/bin/env python3
"""Mandatory gate before publishing an ANOS OTA package.

Checks: production signature + payload verify; manifest version; Node and
Python suites; latest successful self-hosted update-smoke workflow for HEAD;
for stable also requires the canary channel manifest to equal this one.
Use: python3 lab/update_gate.py VERSION [--channel canary|stable]
"""
import argparse, glob, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = 'abbakym-design/anos'
TAGS = {'canary': 'anos-updates-canary', 'stable': 'anos-updates'}

def api(url):
    tok = (ROOT/'.secrets/github-token').read_text().strip()
    out = subprocess.check_output(['curl','-sS','--max-time','30','-H','Authorization: Bearer '+tok,
        '-H','Accept: application/vnd.github+json', url])
    return json.loads(out)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('version', type=int)
    ap.add_argument('--channel', choices=['canary','stable'], default='canary')
    a = ap.parse_args()
    pkg = ROOT/'image/out'/('anos-acer-ab-v%d' % a.version)
    mf = pkg/'manifest.json'
    if not mf.is_file(): sys.exit('GATE FAIL: package missing: %s' % pkg)
    manifest = json.loads(mf.read_text())
    if manifest.get('version') != a.version: sys.exit('GATE FAIL: manifest version mismatch')
    pub = ROOT/'lab/vm/installer/acer-ab-lab/release-public.pem'
    subprocess.run([sys.executable, str(ROOT/'image/firmware-package.py'), 'verify',
                    str(pkg), str(pub)], check=True)
    subprocess.run(['node','--test'] + sorted(glob.glob(str(ROOT/'tests/scenarios/*.test.cjs'))), check=True)
    subprocess.run([sys.executable,'-m','compileall','-q',str(ROOT/'image'),str(ROOT/'services'),str(ROOT/'tests')], check=True)
    for t in ('test_firmware_delta.py','test_firmware_confirm.py','test_installer_disk_tools.py','test_state_guard.py','test_update_fallback.py'):
        subprocess.run([sys.executable, str(ROOT/'tests/scenarios'/t)], check=True)
    try:
        head = subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'], text=True).strip()
    except Exception:
        ref = (ROOT/'.git/HEAD').read_text().strip()
        head = (ROOT/'.git'/ref.split(' ',1)[1]).read_text().strip() if ref.startswith('ref: ') else ref
    runs = api('https://api.github.com/repos/%s/actions/workflows/anos-update-smoke.yml/runs?branch=main&status=success&per_page=5' % REPO)
    good = [r for r in runs.get('workflow_runs',[]) if r.get('head_sha') == head]
    if not good: sys.exit('GATE FAIL: no successful anos-update-smoke run at HEAD %s' % head[:12])
    if a.channel == 'stable':
        curl = ('https://github.com/%s/releases/download/%s/manifest.json' %
                (REPO, TAGS['canary']))
        try:
            canary = json.loads(subprocess.check_output(['curl','-fsSL','--max-time','30',curl]))
        except Exception as ex: sys.exit('GATE FAIL: cannot read canary manifest: %s' % ex)
        if canary != manifest: sys.exit('GATE FAIL: canary manifest differs from stable candidate')
    print('GATE PASS:', 'v%d' % a.version, a.channel, 'smoke run', good[0]['id'], 'head', head[:12])
    return 0

if __name__ == '__main__': sys.exit(main())
