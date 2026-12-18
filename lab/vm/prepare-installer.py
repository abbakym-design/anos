"""Extract the installer from a local Debian live ISO and inject the preseed."""
from pathlib import Path
import gzip
import os
import secrets
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
iso = Path(sys.argv[1]).resolve(strict=True)
work = root / "installer"
work.mkdir(mode=0o700, exist_ok=True)
password_file = work / "login.txt"
if not password_file.exists():
    with os.fdopen(os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        stream.write(secrets.token_urlsafe(24) + "\n")

password_hash = subprocess.check_output(
    ["openssl", "passwd", "-6", "-stdin"],
    input=password_file.read_bytes(),
).decode().strip()

for member, local in [("install/vmlinuz", "vmlinuz"), ("install/initrd.gz", "initrd.gz")]:
    with (work / local).open("wb") as stream:
        subprocess.run(["tar", "-xOf", str(iso), member], stdout=stream, check=True)

with tempfile.TemporaryDirectory(dir=work) as directory:
    preseed = (root / "preseed.cfg").read_text().replace("@PASSWORD_HASH@", password_hash)
    Path(directory, "preseed.cfg").write_text(preseed)
    archive = subprocess.check_output(["cpio", "-o", "-H", "newc"], input=b"preseed.cfg\n", cwd=directory)
with (work / "initrd.gz").open("ab") as stream:
    stream.write(gzip.compress(archive))
