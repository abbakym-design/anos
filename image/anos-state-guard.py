#!/usr/bin/python3
"""One-shot protection for user-modified AI Shell files after an A/B update.

The state overlay's upper layer wins over the new root.  A file edited by the
user (through the chat/operator) must not silently hide the new system UI.
On the first unlock of a freshly booted candidate, compare the app files with
the pre-unlock snapshot of the new root.  By default save the user's old
versions into the carrier and install the new root versions.  If the owner
enabled customization in Advanced settings, keep the user's versions.
"""
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

CARRIER = Path(os.environ.get("ANOS_GUARD_CARRIER", "/run/anos-firmware"))
SLOTS = CARRIER / "ANOS" / "slots"
APP = Path(os.environ.get("ANOS_GUARD_APP", "/opt/anos/apps/ai-shell"))
SNAP = Path(os.environ.get("ANOS_GUARD_SNAPSHOT", "/run/anos-kiosk/ui-root"))
CUSTOM = CARRIER / "ANOS/customizations"
LATEST = CUSTOM / "latest.json"
POLICY = CARRIER / "ANOS/state-guard-policy.json"
GEN = re.compile(r"^[a-f0-9]{64}$")


def _json(path, default=None):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, (dict, list)) else default
    except (OSError, ValueError):
        return default


def _atomic_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".%d.tmp" % os.getpid())
    with open(tmp, "w", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def _boot_config():
    try:
        raw = (SLOTS / "boot.cfg").read_text(encoding="utf-8")
    except OSError:
        return None, None
    active = re.search(r"^# active=([a-f0-9]{64})$", raw, re.M)
    candidate = re.search(r"^# candidate=([a-f0-9]{64})$", raw, re.M)
    return (active.group(1) if active else None, candidate.group(1) if candidate else None)


def _running():
    try:
        values = [a.split("=", 1)[1] for a in Path("/proc/cmdline").read_text().split()
                  if a.startswith("anos.generation=")]
        return values[0] if len(values) == 1 and GEN.fullmatch(values[0]) else None
    except OSError:
        return None


def _version(generation):
    if not generation:
        return None
    data = _json(SLOTS / generation / "manifest.json", {}) or {}
    value = data.get("version")
    return value if isinstance(value, int) and value > 0 else None


def _preserve_policy():
    data = _json(POLICY, {}) or {}
    return data.get("preserveCustomizations") is True


def main():
    active, candidate = _boot_config()
    # Only act on the very first unlock of the candidate we are confirming.
    if not candidate or _running() != candidate or not SNAP.is_dir():
        return 0
    sources = [p for p in sorted(SNAP.iterdir()) if p.is_file()]
    changed = []
    for source in sources:
        try:
            current = (APP / source.name).read_bytes()
        except OSError:
            current = None
        if current != source.read_bytes():
            changed.append(source.name)
    if not changed:
        return 0
    from_version = _version(active) or 0
    to_version = _version(candidate) or 0
    record = {
        "version": 1, "time": int(time.time()), "from": from_version,
        "to": to_version, "files": changed, "applied": False,
    }
    if _preserve_policy():
        record["preserved"] = True
        _atomic_json(LATEST, record)
        print("anos-state-guard: customization preserved: " + ", ".join(changed), flush=True)
        return 0
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = CUSTOM / ("%s-to-%s-%s" % (from_version, to_version, stamp)) / "ai-shell"
    backup.mkdir(parents=True, exist_ok=True)
    for source in sources:
        old = APP / source.name
        if old.is_file():
            shutil.copy2(old, backup / source.name)
    for name in changed:
        target = APP / name
        tmp = target.with_name(".guard-" + name + ".tmp")
        with open(tmp, "wb") as stream:
            stream.write((SNAP / name).read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, target)
    record["applied"] = True
    record["backup"] = str(backup.relative_to(CARRIER))
    _atomic_json(LATEST, record)
    print("anos-state-guard: saved user versions and applied new UI: " + ", ".join(changed), flush=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        print("anos-state-guard: %s" % error, file=sys.stderr, flush=True)
        sys.exit(1)
