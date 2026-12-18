import argparse
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest import mock


firmware = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "image/firmware-package.py")
)


class FirmwareConfirmTest(unittest.TestCase):
    """Confirmation/cancel state machine of the signed A/B slots."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.carrier = self.root / "carrier"
        self.base = self.carrier / "ANOS" / "slots"
        self.base.mkdir(parents=True)
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        self.openssl("genpkey", "-algorithm", "Ed25519", "-out", str(self.private))
        self.openssl("pkey", "-in", str(self.private), "-pubout", "-out", str(self.public))

        # firmware-package calls grub-editenv for the one-shot trial marker.
        tool_dir = self.root / "bin"
        tool_dir.mkdir()
        stub = tool_dir / "grub-editenv"
        stub.write_text(
            '#!/bin/sh\n'
            '[ "$2" = create ] && : > "$1"\n'
            '[ "$2" = set ] && printf \'%s\\n\' "$3" > "$1"\n'
            'exit 0\n'
        )
        stub.chmod(0o755)
        patcher = mock.patch.dict(
            os.environ, {"PATH": str(tool_dir) + os.pathsep + os.environ.get("PATH", "")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def openssl(*command):
        subprocess.run(["openssl", *command], check=True, capture_output=True)

    def package(self, version):
        bundle = self.root / f"package-{version}"
        if bundle.exists():
            return bundle
        bundle.mkdir()
        files = {
            "vmlinuz": f"kernel-{version}".encode(),
            "initrd.img": f"initrd-{version}".encode(),
            "root.ext4": f"root-{version}".encode(),
        }
        for name, data in files.items():
            (bundle / name).write_bytes(data)
        manifest = firmware["encode"]({
            "format": 1,
            "version": version,
            "files": {
                name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                for name, data in files.items()
            },
        })
        (bundle / "manifest.json").write_bytes(manifest)
        self.openssl(
            "pkeyutl", "-sign", "-rawin", "-inkey", str(self.private),
            "-in", str(bundle / "manifest.json"), "-out", str(bundle / "manifest.sig"),
        )
        return bundle

    def slots(self, command, package):
        return firmware["update_slots"](argparse.Namespace(
            command=command, carrier=self.carrier, package=package,
            public_key=self.public,
        ))

    def test_confirm_requires_the_candidate_to_be_running(self):
        active = self.slots("initialize", self.package(10))
        candidate = self.slots("arm", self.package(11))
        before = firmware["read_boot_config"](self.base)
        self.assertEqual(before[0], active)
        self.assertEqual(before[1], candidate)

        # The current generation is not the candidate: confirmation must fail.
        with mock.patch.dict(firmware["update_slots"].__globals__, {"running_generation": lambda: active}):
            with self.assertRaisesRegex(ValueError, "candidate generation is not running"):
                self.slots("confirm", self.package(11))

        with mock.patch.dict(firmware["update_slots"].__globals__, {"running_generation": lambda: candidate}):
            confirmed = self.slots("confirm", self.package(11))
        self.assertEqual(confirmed, candidate)
        after = firmware["read_boot_config"](self.base)
        self.assertEqual(after[0], candidate)
        self.assertIsNone(after[1])

    def test_cancel_returns_to_the_previous_active_slot(self):
        active = self.slots("initialize", self.package(10))
        candidate = self.slots("arm", self.package(11))
        before = firmware["read_boot_config"](self.base)
        self.assertEqual(before[1], candidate)

        cancelled = self.slots("cancel", self.package(11))
        self.assertEqual(cancelled, active)
        after = firmware["read_boot_config"](self.base)
        self.assertEqual(after[0], active)
        self.assertIsNone(after[1])

    def test_boot_config_uses_a_one_shot_trial_then_falls_back(self):
        self.slots("initialize", self.package(10))
        candidate = self.slots("arm", self.package(11))
        raw = (self.base / "boot.cfg").read_text()
        self.assertIn('if [ "$anos_trial" = ready ]; then', raw)
        self.assertIn("set anos_trial=used", raw)
        self.assertIn("anos.generation=%s" % candidate, raw)
        self.assertIn((self.base / candidate / "trial.env").read_bytes(), (b"anos_trial=ready\n",))


class SystemdBootBridgeTest(unittest.TestCase):
    def test_arm_one_shot_and_confirm_promote(self):
        firmware_globals = firmware["update_slots"].__globals__
        with tempfile.TemporaryDirectory() as temporary:
            esp = Path(temporary) / "esp"
            entries = esp / "loader" / "entries"
            entries.mkdir(parents=True)
            (entries / "anos.conf").write_text("old")
            calls = []
            old = "a" * 64
            new = "b" * 64
            with mock.patch.dict(firmware_globals, {
                "SYSTEMD_BOOT_ESP": esp,
                "_cmdline_value": lambda name: "11111111-2222-4333-8444-555555555555",
                "_bootctl": lambda *args: calls.append(args),
            }):
                firmware_globals["systemd_boot_sync"](old, new, "1" * 64, "2" * 64)
                self.assertIn("anos.generation=" + old, (entries / "anos.conf").read_text())
                self.assertIn("anos.generation=" + new, (entries / "anos-candidate.conf").read_text())
                self.assertEqual(calls[-1][0], esp)
                self.assertEqual(calls[-1][1:], ("set-oneshot", "anos-candidate.conf"))
                firmware_globals["systemd_boot_sync"](new, None, "2" * 64, None)
                self.assertFalse((entries / "anos-candidate.conf").exists())
                self.assertIn("anos.generation=" + new, (entries / "anos.conf").read_text())
                self.assertEqual(calls[-1][1:], ("set-oneshot", ""))


if __name__ == "__main__":
    unittest.main()
