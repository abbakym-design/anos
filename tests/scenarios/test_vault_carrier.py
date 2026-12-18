"""Regression checks for the carrier-backed ANOS session vault."""

import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CarrierBrokerTests(unittest.TestCase):
    def test_boot_log_uses_only_manager_events_and_omits_raw_messages(self):
        broker = load_module("anos_boot_log_test", "image/anos-vault.py")
        allowed = {"_PID": "1", "UNIT": "anos-kiosk.service",
                   "MESSAGE_ID": "be02cf6855d2428ba40df7e9d022f03d",
                   "__MONOTONIC_TIMESTAMP": "9786000", "MESSAGE": "example sensitive text"}
        sample = [
            allowed,
            {**allowed, "UNIT": "unrelated.service"},
            {**allowed, "MESSAGE_ID": "unknown"},
            {**allowed, "__MONOTONIC_TIMESTAMP": "invalid"},
            {**allowed, "_PID": "4242"},
            {**allowed, "UNIT": ["anos-kiosk.service"]},
        ]
        stdout = b"\n".join(json.dumps(record).encode() for record in sample) + b"\ncorrupt"
        with (
            patch.object(broker.subprocess, "run", return_value=SimpleNamespace(stdout=stdout)) as run,
            patch.object(broker, "storage", side_effect=AssertionError("boot log touched vault storage")),
        ):
            result = broker.handle({"action": "boot-log", "unit": "unrelated.service"}, 61000, 61000)
        command = run.call_args.args[0]
        self.assertIn("_PID=1", command)
        self.assertIn("--boot=0", command)
        self.assertNotIn("UNIT=unrelated.service", command)
        self.assertEqual(result, {"events": [{"unit": "anos-kiosk.service", "kind": "start-failed", "ms": 9786}]})

    def test_boot_log_timeout_returns_displayable_error(self):
        broker = load_module("anos_boot_log_timeout_test", "image/anos-vault.py")
        with patch.object(broker.subprocess, "run", side_effect=subprocess.TimeoutExpired("journalctl", 3)):
            self.assertEqual(broker.boot_log(), {"error": "Журнал загрузки недоступен."})

    def test_carrier_backend_uses_existing_anos_store(self):
        broker = load_module("anos_vault_test", "image/anos-vault.py")
        with tempfile.TemporaryDirectory() as temporary:
            broker.CARRIER = Path(temporary) / "carrier"
            broker.CARRIER_LOCK = Path(temporary) / "carrier.lock"
            broker.cmdline_values = lambda name: {
                "anos.carrier": ["254066f1-5143-431e-8594-17f5b8fd6edd"],
                "anos.vault": [],
            }[name]
            broker.run = lambda *args, **kwargs: SimpleNamespace(stdout=b"ext4", returncode=0)
            broker.mounted = lambda _path: True
            broker.verify_mount = lambda _source, _point: None
            broker.secure_directory = lambda *_args, **_kwargs: True
            broker.secure_file = lambda *_args, **_kwargs: False
            with patch.object(Path, "resolve", autospec=True, side_effect=lambda path, **_kwargs: path):
                broker.storage()
            self.assertEqual(broker.BACKEND, "carrier")
            self.assertEqual(broker.STORE, broker.CARRIER / "ANOS" / "session-vault")

    def test_lock_clears_active_marker_and_restores_read_only_mount(self):
        broker = load_module("anos_vault_lock_test", "image/anos-vault.py")
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary) / "run" / "anos-vault"
            base.mkdir(parents=True)
            carrier = Path(temporary) / "carrier"
            (carrier / "ANOS").mkdir(parents=True)
            broker.BASE = base
            broker.CARRIER = carrier
            broker.CARRIER_LOCK = Path(temporary) / "carrier.lock"
            broker.ACTIVE = base / "carrier-open"
            broker.MOUNT = base / "session"
            broker.MOUNT.mkdir()
            broker.BACKEND = "carrier"
            broker.carrier_lock = None
            broker.ACTIVE.touch(mode=0o600)
            mode = ["rw"]
            broker.mounted = lambda path: path == carrier
            broker.carrier_options = lambda: mode.copy()
            broker.remount_carrier = lambda requested: mode.__setitem__(0, requested)
            with patch.object(os, "sync"):
                broker.lock()
            self.assertEqual(mode, ["ro"])
            self.assertFalse(broker.ACTIVE.exists())
            self.assertIsNone(broker.carrier_lock)

    def test_existing_vault_can_open_without_another_vault_sized_free_space(self):
        broker = load_module("anos_vault_existing_test", "image/anos-vault.py")
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            carrier = base / "carrier"
            (carrier / "ANOS").mkdir(parents=True)
            store = carrier / "ANOS" / "session-vault"
            store.mkdir(mode=0o700)
            broker.BASE = base / "run" / "anos-vault"
            broker.BASE.mkdir(parents=True)
            broker.CARRIER = carrier
            broker.STORE = store
            broker.CARRIER_LOCK = base / "carrier.lock"
            broker.ACTIVE = broker.BASE / "carrier-open"
            broker.BACKEND = "carrier"
            broker.carrier_lock = None
            options = ["ro"]
            broker.carrier_options = lambda: options.copy()
            broker.remount_carrier = lambda requested: options.__setitem__(0, requested)
            broker.secure_directory = lambda *_args, **_kwargs: True
            broker.mark_carrier_active = lambda: None
            with patch.object(broker.shutil, "disk_usage", return_value=SimpleNamespace(free=1)) as disk_usage:
                broker.writable_store(reserve_vault=False)
            self.assertEqual(options, ["rw"])
            disk_usage.assert_not_called()
            broker.release_carrier_lock()

    def test_new_vault_requires_two_gibibytes_plus_margin(self):
        broker = load_module("anos_vault_enroll_space_test", "image/anos-vault.py")
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            carrier = base / "carrier"
            (carrier / "ANOS").mkdir(parents=True)
            broker.BASE = base / "run" / "anos-vault"
            broker.BASE.mkdir(parents=True)
            broker.CARRIER = carrier
            broker.STORE = carrier / "ANOS" / "session-vault"
            broker.CARRIER_LOCK = base / "carrier.lock"
            broker.ACTIVE = broker.BASE / "carrier-open"
            broker.BACKEND = "carrier"
            broker.carrier_lock = None
            options = ["ro"]
            broker.carrier_options = lambda: options.copy()
            broker.remount_carrier = lambda requested: options.__setitem__(0, requested)
            broker.secure_directory = lambda *_args, **_kwargs: True
            broker.mark_carrier_active = lambda: None
            low_space = SimpleNamespace(free=broker.SIZE + 64 * 1024**2 - 1)
            with (
                patch.object(broker.shutil, "disk_usage", return_value=low_space),
                patch.object(broker, "lock", side_effect=broker.release_carrier_lock) as lock,
                self.assertRaisesRegex(RuntimeError, "not enough free space"),
            ):
                broker.writable_store(reserve_vault=True)
            lock.assert_called_once_with()

    def test_shutdown_command_runs_direct_cleanup(self):
        broker = load_module("anos_vault_shutdown_test", "image/anos-vault.py")
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary) / "run" / "anos-vault"
            mount = base / "session"
            base.parent.mkdir()
            with (
                patch.object(sys, "argv", ["anos-vault", "shutdown"]),
                patch.object(broker, "BASE", base),
                patch.object(broker, "MOUNT", mount),
                patch.object(broker, "storage") as storage,
                patch.object(broker, "lock") as lock,
            ):
                broker.main()
            self.assertTrue(base.is_dir())
            self.assertTrue(mount.is_dir())
        storage.assert_called_once_with()
        lock.assert_called_once_with()

    def test_broker_service_cleans_up_before_carrier_unmount(self):
        unit = (ROOT / "image/anos-vault.service").read_text()
        kiosk = (ROOT / "image/anos-kiosk-vault.conf").read_text()
        self.assertIn("After=run-anos-firmware.mount", unit)
        self.assertIn("ExecStopPost=/opt/anos/bin/anos-vault shutdown", unit)
        self.assertIn("Requires=anos-vault.socket anos-vault.service", kiosk)
        self.assertIn("After=anos-vault.socket anos-vault.service", kiosk)


class FirmwareConfirmationTests(unittest.TestCase):
    def call_confirm(self, vault_active):
        firmware = load_module("firmware_package_test", "image/firmware-package.py")
        generation = "a" * 64
        remounts = []

        class LockFile:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        original_stat = os.stat

        def fake_stat(path, *args, **kwargs):
            if os.fspath(path) == "/":
                return SimpleNamespace(st_dev=1)
            if os.fspath(path) == "/dev/mapper/anos-root":
                return SimpleNamespace(st_rdev=1)
            return original_stat(path, *args, **kwargs)

        original_read_text = Path.read_text

        def fake_read_text(path, *args, **kwargs):
            if str(path) == "/proc/uptime":
                return "100.0 0.0"
            return original_read_text(path, *args, **kwargs)

        with (
            patch.object(Path, "is_mount", return_value=True),
            patch.object(Path, "is_symlink", return_value=False),
            patch.object(Path, "read_text", fake_read_text),
            patch.object(firmware.os, "stat", side_effect=fake_stat),
            patch.object(firmware, "read_boot_config", return_value=(None, generation, None, None)),
            patch.object(firmware, "running_generation", return_value=generation),
            patch.object(firmware, "read_small", return_value=json.dumps({
                "version": 1,
                "automatic": True,
                "mainStartBootSeconds": 1,
                "chatReadyBootSeconds": 2,
            }).encode()),
            patch.object(firmware, "carrier_vault_active", return_value=vault_active),
            patch("builtins.open", return_value=LockFile()),
            patch.object(firmware.fcntl, "flock"),
            patch.object(firmware.subprocess, "run", side_effect=lambda command, **_kwargs: remounts.append(command)),
            patch.object(firmware, "update_slots", return_value=generation),
        ):
            firmware.confirm_ready(Path("release-public.pem"))
        return remounts

    def test_confirmation_keeps_carrier_writable_while_vault_is_open(self):
        calls = self.call_confirm(True)
        self.assertEqual([call[2] for call in calls], ["remount,rw,nosuid,nodev,noexec"])

    def test_confirmation_restores_read_only_mount_without_open_vault(self):
        calls = self.call_confirm(False)
        self.assertEqual(
            [call[2] for call in calls],
            ["remount,rw,nosuid,nodev,noexec", "remount,ro,nosuid,nodev,noexec"],
        )


class SlotStatusTests(unittest.TestCase):
    def call_save_status(self, vault_active):
        slot_lab = load_module("anos_slot_status_test", "image/anos-acer-slot-lab.py")
        remounts = []
        marker_mode = stat.S_IFREG | 0o600

        class MarkerStat:
            st_mode = marker_mode
            st_uid = 0

        original_lstat = Path.lstat

        class LockFile:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

        def fake_lstat(path, *args, **kwargs):
            if path == slot_lab.VAULT_ACTIVE:
                if vault_active:
                    return MarkerStat()
                raise FileNotFoundError
            return original_lstat(path, *args, **kwargs)

        with (
            patch.object(Path, "iterdir", return_value=iter(())),
            patch.object(Path, "lstat", fake_lstat),
            patch.object(Path, "read_text", return_value="boot"),
            patch.object(Path, "is_dir", return_value=False),
            patch.object(Path, "is_file", return_value=False),
            patch.object(slot_lab, "command", return_value=""),
            patch.object(slot_lab, "write_atomic") as write_atomic,
            patch.object(slot_lab.subprocess, "run", side_effect=lambda command, **_kwargs: remounts.append(command)),
            patch("builtins.open", return_value=LockFile()),
            patch.object(slot_lab.fcntl, "flock"),
        ):
            slot_lab.RUNTIME_PROFILES = Path("/nonexistent")
            slot_lab.PROFILE = "b43"
            slot_lab.REPORT = Path("/status.json")
            slot_lab.CARRIER = Path("/run/anos-firmware")
            slot_lab.save_status("a" * 64)
        write_atomic.assert_called_once()
        return [call[2] for call in remounts]

    def test_status_preserves_carrier_rw_when_vault_is_open(self):
        self.assertEqual(self.call_save_status(True), ["remount,rw,nosuid,nodev,noexec"])

    def test_status_restores_carrier_ro_when_vault_is_closed(self):
        self.assertEqual(
            self.call_save_status(False),
            ["remount,rw,nosuid,nodev,noexec", "remount,ro,nosuid,nodev,noexec"],
        )


if __name__ == "__main__":
    unittest.main()
