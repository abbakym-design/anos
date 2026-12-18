import gzip
import hashlib
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import unittest


firmware = runpy.run_path(Path(__file__).resolve().parents[2] / "image/firmware-package.py")
BLOCK = firmware["DELTA_BLOCK_SIZE"]


class FirmwareDeltaTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.previous = self.root / "previous.ext4"
        self.previous.write_bytes(b"a" * BLOCK + b"b" * BLOCK + b"c" * 17)
        self.bundle = self.root / "bundle"
        self.bundle.mkdir()
        self.store = self.root / "slots"
        self.store.mkdir()
        self.private = self.root / "private.pem"
        self.public = self.root / "public.pem"
        self.openssl("genpkey", "-algorithm", "Ed25519", "-out", str(self.private))
        self.openssl("pkey", "-in", str(self.private), "-pubout", "-out", str(self.public))

    @staticmethod
    def openssl(*command):
        subprocess.run(["openssl", *command], check=True, capture_output=True)

    def package(self, patch_bytes):
        new_root = b"a" * BLOCK + b"x" * BLOCK + b"z" * 17
        files = {"vmlinuz": b"kernel", "initrd.img": b"initrd", "root.ext4": new_root}
        for name in ("vmlinuz", "initrd.img"):
            (self.bundle / name).write_bytes(files[name])
        manifest = self.bundle / "manifest.json"
        manifest.write_bytes(firmware["encode"]({
            "format": 1, "version": 9,
            "files": {name: {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                      for name, data in files.items()},
        }))
        self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", str(self.private),
                     "-in", str(manifest), "-out", str(self.bundle / "manifest.sig"))
        (self.bundle / "root.delta.gz").write_bytes(gzip.compress(patch_bytes))
        return new_root

    def test_publishes_only_the_reconstructed_signed_image(self):
        original = self.previous.read_bytes()
        expected = self.package(struct.pack(">QI", BLOCK, BLOCK) + b"x" * BLOCK
                                + struct.pack(">QI", 2 * BLOCK, 17) + b"z" * 17)
        installed = firmware["stage"](self.bundle, self.public, self.store, 8, delta_base=self.previous)
        self.assertEqual(installed.joinpath("root.ext4").read_bytes(), expected)
        self.assertEqual(self.previous.read_bytes(), original)
        self.assertFalse(any(self.store.glob(".staging-*")))

    def test_valid_ranges_with_wrong_bytes_do_not_publish(self):
        self.package(struct.pack(">QI", BLOCK, BLOCK) + b"q" * BLOCK)
        with self.assertRaisesRegex(ValueError, "root.ext4: payload does not match"):
            firmware["stage"](self.bundle, self.public, self.store, 8, delta_base=self.previous)
        self.assertEqual(sorted(path.name for path in self.store.iterdir()), [".stage.lock"])

    def test_overlapping_blocks_do_not_publish(self):
        self.package((struct.pack(">QI", BLOCK, BLOCK) + b"x" * BLOCK) * 2)
        with self.assertRaisesRegex(ValueError, "Invalid root delta block"):
            firmware["stage"](self.bundle, self.public, self.store, 8, delta_base=self.previous)
        self.assertEqual(sorted(path.name for path in self.store.iterdir()), [".stage.lock"])


if __name__ == "__main__":
    unittest.main()
