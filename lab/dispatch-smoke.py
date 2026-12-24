#!/usr/bin/env python3
"""Dispatch the self-hosted ANOS smoke workflow with the actual package identity.

Run on the VDS (package_dir is the path the runner sees), e.g.:
  python3 lab/dispatch-smoke.py 102 /home/pavel/anos-ci/rebuild/image/out/anos-acer-ab-v102
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
REPO = 'abbakym-design/anos'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('version', type=int)
    ap.add_argument('package', nargs='?')
    args = ap.parse_args()
    package = Path(args.package) if args.package else ROOT / ('image/out/anos-acer-ab-v%d' % args.version)
    manifest = (package / 'manifest.json').read_bytes()
    if json.loads(manifest).get('version') != args.version:
        raise SystemExit('manifest version mismatch')
    sha = hashlib.sha256(manifest).hexdigest()
    token = (ROOT / '.secrets/github-token').read_text().strip()
    body = json.dumps({'ref': 'main', 'inputs': {
        'package_version': str(args.version), 'package_manifest_sha': sha,
        'package_dir': str(package.resolve()),
    }}).encode()
    request = urllib.request.Request(
        'https://api.github.com/repos/%s/actions/workflows/anos-update-smoke.yml/dispatches' % REPO,
        data=body, headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json',
                            'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(request) as response:
        print('dispatched v%d sha=%s status=%d' % (args.version, sha, response.status))


if __name__ == '__main__':
    main()
