import hashlib
import importlib.util
import json
import unittest
import urllib.error
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    'anos_update_pointer_test', Path(__file__).resolve().parents[2] / 'image/anos-update.py')
u = importlib.util.module_from_spec(spec)
spec.loader.exec_module(u)


class ChannelPointerTests(unittest.TestCase):
    def setUp(self):
        self.raw = b'{"format":1,"version":103,"files":{}}'
        self.sha = hashlib.sha256(self.raw).hexdigest()
        self.base = 'https://example.invalid/immutable-v103'
        self.pointer = json.dumps({'format': 1, 'version': 103, 'base': self.base,
                                   'manifest_sha256': self.sha}).encode()
        self.old_fetch = u._fetch
        self.old_verify = u._verify_signature
        u._verify_signature = lambda raw, sig: True
        self.addCleanup(setattr, u, '_fetch', self.old_fetch)
        self.addCleanup(setattr, u, '_verify_signature', self.old_verify)

    def _fetch(self, pointer=True, bad_sha=False):
        def fetch(source, name):
            if name == 'channel.json' and pointer:
                return self.pointer
            if name == 'manifest.json':
                return b'{}' if bad_sha and 'immutable' in source['url'] else self.raw
            if name == 'manifest.sig':
                return b'x' * 64
            raise urllib.error.URLError('missing')
        u._fetch = fetch

    def test_pointer_switches_source_to_immutable_release(self):
        self._fetch()
        source = {'url': 'https://example.invalid/rolling'}
        raw, sig, manifest = u._remote_manifest(source)
        self.assertEqual(source['url'], self.base)
        self.assertEqual(manifest['version'], 103)

    def test_pointer_manifest_sha_mismatch_is_rejected(self):
        self._fetch(bad_sha=True)
        with self.assertRaises(SystemExit):
            u._remote_manifest({'url': 'https://example.invalid/rolling'})

    def test_no_pointer_keeps_legacy_source(self):
        self._fetch(pointer=False)
        source = {'url': 'https://example.invalid/rolling'}
        raw, sig, manifest = u._remote_manifest(source)
        self.assertEqual(source['url'], 'https://example.invalid/rolling')
        self.assertEqual(manifest['version'], 103)


if __name__ == '__main__':
    unittest.main()
