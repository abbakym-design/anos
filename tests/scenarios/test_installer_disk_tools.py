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



class FreeSpaceTests(unittest.TestCase):
    SAMPLE = ("BYT;\n/dev/sda:100s:disk:512:512:gpt:Model:;\n"
              "1:34s:2047s:2014s:free;\n"
              "1:2048s:20000s:17953s:ext4:ANOS:;\n"
              "2:20001s:24000000s:23980000s:free;\n")

    def test_parse_parted_free_only_returns_free(self):
        regions = installer.parse_parted_free(self.SAMPLE)
        self.assertEqual(len(regions), 2)
        self.assertEqual(regions[0], {"start": 34, "end": 2047, "size": 2014 * 512})

    def test_plan_aligns_and_creates_esp_carrier(self):
        start = 2048
        end = start + (11 * 1024 ** 3 // 512) - 1
        plan = installer.plan_free_space(start, end)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["esp_start"] % 2048, 0)
        self.assertEqual(plan["esp_size"], 512 * 1024 ** 2)
        self.assertGreaterEqual(plan["carrier_size"], installer.MIN_INSTALL_BYTES)
        self.assertEqual(plan["esp_end"] + 1, plan["carrier_start"])

    def test_plan_rejects_sub_11gib(self):
        end = 2048 + (11 * 1024 ** 3 // 512) - 2
        self.assertIsNone(installer.plan_free_space(2048, end))

    def test_free_spaces_sees_md_array(self):
        old_lsblk, old_run = installer.lsblk, installer.subprocess.run
        fake = {"blockdevices": [{
            "name": "sda", "path": "/dev/sda", "type": "disk", "model": "Disk",
            "size": 100 * 1024 ** 3, "children": [
                {"name": "md126", "path": "/dev/md126", "type": "raid0",
                 "size": 100 * 1024 ** 3, "children": [
                     {"name": "md126p1", "path": "/dev/md126p1", "type": "part",
                      "start": 2048, "size": 1024 ** 3, "fstype": "ext4"}]}]}]}

        class Result:
            returncode = 0
            stderr = ""

        def fake_run(argv, *args, **kw):
            Result.stdout = self.SAMPLE
            return Result()

        installer.lsblk = lambda: fake
        installer.subprocess.run = fake_run
        try:
            regions = installer.free_spaces()
        finally:
            installer.lsblk, installer.subprocess.run = old_lsblk, old_run
        self.assertTrue(regions)
        self.assertEqual(regions[0]["path"], "/dev/md126")


if __name__ == "__main__":
    unittest.main()
