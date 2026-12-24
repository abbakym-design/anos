import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("anos_installer", ROOT / "image" / "anos-installer.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class SelectionTests(unittest.TestCase):
    def test_only_listed_numbers(self):
        for invalid in ("0", "-1", "-2", "4", "", "x", "1_0", "+1"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                installer.menu_item(["A", "B", "C"], invalid)
        self.assertEqual(installer.menu_item(["A", "B", "C"], "1"), "A")
        self.assertEqual(installer.menu_item(["A", "B", "C"], "3"), "C")

    def test_explicit_mode(self):
        from unittest.mock import patch
        with patch.object(installer, "assemble_raids"), patch.object(installer, "say"), \
                patch.object(installer, "ask", side_effect=["", "9", "1"]) as ask, \
                patch.object(installer, "targets", side_effect=AssertionError), \
                patch.object(installer, "quick_install", return_value=0):
            self.assertEqual(installer.main(), 0)
            self.assertEqual(ask.call_count, 3)


class ShrinkPlanTests(unittest.TestCase):
    def test_plan_is_aligned_and_frees_at_least_requested(self):
        start = 2048
        count = 200_000_000
        new_start, new_count, old_end = installer.shrink_plan(start, count, 12)
        self.assertEqual(new_start % 2048, 0)
        self.assertEqual(old_end, start + count - 1)
        self.assertEqual(new_count, new_start - start)
        freed = (count - new_count) * 512
        self.assertGreaterEqual(freed, 12 * 1024 ** 3)
        self.assertLess(freed, 12 * 1024 ** 3 + 1024 ** 2)
        self.assertGreaterEqual(new_count * 512, installer.MIN_INSTALL_BYTES)

    def test_recursive_md_partition_walk(self):
        devs = [{"name": "sda", "children": [
            {"name": "md126", "type": "raid0", "children": [
                {"name": "md126p4", "type": "part", "path": "/dev/md126p4"}]}]}]
        pairs = list(installer._walk_blockdevices(devs))
        hit = [pair for pair in pairs if pair[0].get("name") == "md126p4"]
        self.assertEqual(len(hit), 1)
        self.assertEqual(hit[0][1].get("name"), "md126")

    def test_no_space(self):
        with self.assertRaises(ValueError):
            installer.shrink_plan(2048, 2048, 12)

    def test_default_12gib_is_translation_invariant(self):
        # 103.04 GB NTFS-like partition (value in 512-byte sectors)
        count = 103_040_000_000 // 512
        new_start, new_count, old_end = installer.shrink_plan(1_048_576, count, 12)
        freed = (old_end + 1 - new_start) * 512
        self.assertGreaterEqual(freed, 12 * 1024 ** 3)
        self.assertGreaterEqual(new_count * 512, installer.MIN_INSTALL_BYTES)

    def test_quick_install_disk_inventory_flags_mounted_disk(self):
        old = installer.lsblk
        installer.lsblk = lambda: {"blockdevices": [
            {"name": "zzdisk", "path": "/dev/zzdisk", "type": "disk", "size": 20 * 1024**3,
             "model": "TestDisk", "children": [
                 {"name": "zzdisk1", "path": "/dev/zzdisk1", "type": "part", "mountpoints": [None]},
                 {"name": "zzdisk2", "path": "/dev/zzdisk2", "type": "part", "mountpoints": ["/data"]},
             ]},
        ]}
        try:
            items = installer.all_disks()
        finally:
            installer.lsblk = old
        self.assertEqual(len(items), 1)
        self.assertTrue(items[0]["mounted"])
        self.assertEqual(items[0]["path"], "/dev/zzdisk")



if __name__ == "__main__":
    unittest.main()
