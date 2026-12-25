import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('firmware_esp_test', Path(__file__).resolve().parents[2] / 'image/firmware-package.py')
firmware = importlib.util.module_from_spec(spec)
spec.loader.exec_module(firmware)


class EspGenerationCleanupTest(unittest.TestCase):
    def test_keeps_only_active_and_candidate_generations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            esp = root / 'esp'
            entries = esp / 'loader' / 'entries'
            entries.mkdir(parents=True)
            active, candidate, old = 'a' * 64, 'b' * 64, 'c' * 64
            for generation in (active, candidate, old):
                (esp / 'ANOS' / generation).mkdir(parents=True)
                (esp / 'ANOS' / generation / 'vmlinuz').write_bytes(b'old-kernel')
            slots = root / 'carrier' / 'ANOS' / 'slots'
            for generation in (active, candidate):
                (slots / generation).mkdir(parents=True)
                (slots / generation / 'vmlinuz').write_bytes(b'kernel-' + generation[:1].encode())
                (slots / generation / 'initrd.img').write_bytes(b'initrd-' + generation[:1].encode())

            old_find, old_cmdline, old_bootctl = (firmware._find_esp, firmware._cmdline_value, firmware._bootctl)
            firmware._find_esp = lambda: (esp, False)
            firmware._cmdline_value = lambda name: '/dev/carrier' if name == 'anos.carrier' else None
            firmware._bootctl = lambda *args: None
            try:
                firmware.systemd_boot_sync(active, candidate, '1' * 64, '2' * 64, slots)
            finally:
                firmware._find_esp, firmware._cmdline_value, firmware._bootctl = (
                    old_find, old_cmdline, old_bootctl)

            self.assertFalse((esp / 'ANOS' / old).exists())
            self.assertEqual((esp / 'ANOS' / candidate / 'vmlinuz').read_bytes(), b'kernel-b')
            self.assertTrue((esp / 'ANOS' / active / 'vmlinuz').exists())
            self.assertIn('anos-candidate.conf', [p.name for p in entries.iterdir()])


if __name__ == '__main__':
    unittest.main()
