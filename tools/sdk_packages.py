"""Check the three newest Windows SDK releases and pinned stable releases. Only --prune removes older tracked ZIPs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile, BadZipFile

ROOT = Path(__file__).resolve().parents[1]
WINDOWS_PACKAGES = ROOT / "packages" / "windows"
PINNED = frozenset({"0.7.5"})
BACKENDS = ("D3D11", "D3D12", "Vulkan")
NAME = re.compile(r"Frayxel-SDK-(\d+\.\d+\.\d+)(-dev\d+)?(?:-(D3D11|D3D12|Vulkan))?-win64\.zip")


def verify(path, version, backend):
    with ZipFile(path) as z:
        m = json.loads(z.read("manifest.json"))
        files = m["sha256"]
        if (m["version"] != version or m["backends"] != ([backend] if backend else list(BACKENDS))
                or not files or len(z.namelist()) != len(files)+1
                or set(z.namelist()) != set(files) | {"manifest.json"}):
            raise ValueError(f"Invalid SDK manifest: {path.name}")
        for name, digest in files.items():
            if hashlib.sha256(z.read(name)).hexdigest() != digest:
                raise ValueError(f"Checksum mismatch: {path.name}/{name}")


def plan(folder):
    releases, old = {}, []
    for path in sorted(folder.glob("*.zip")):
        match = NAME.fullmatch(path.name)
        if not match or path.is_symlink():
            raise ValueError(f"Unexpected package: {path.name}")
        version, dev, backend = match.groups()
        if dev:
            old.append(path)
        else:
            releases.setdefault(version, {})[backend] = path
    versions = sorted(releases, key=lambda s: tuple(map(int, s.split("."))), reverse=True)
    if len(versions) < 3:
        raise ValueError("Expected at least three SDK releases")
    missing = PINNED.difference(releases)
    if missing:
        raise ValueError("Missing pinned SDK: " + ", ".join(sorted(missing)))
    keep = versions[:3] + [v for v in versions[3:] if v in PINNED]
    for version in keep:
        if set(releases[version]) != {None, *BACKENDS}:
            raise ValueError(f"Incomplete release: {version}")
        for backend, path in releases[version].items():
            verify(path, version, backend)
    for version in versions[3:]:
        if version not in PINNED:
            old.extend(releases[version].values())
    return keep, old


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--prune", action="store_true", help="Remove obsolete, unmodified ZIPs from packages/windows/")
    args = cli.parse_args()
    folder = WINDOWS_PACKAGES
    try:
        versions, old = plan(folder)
        print("Keep:", ", ".join(versions))
        for path in old:
            print("Obsolete:", path.name)
        if old and args.prune:
            # Check all files against HEAD before removing any. No staged or local changes.
            for path in old:
                name = path.relative_to(ROOT).as_posix()
                original = subprocess.check_output(["git", "show", "HEAD:" + name], cwd=ROOT)
                if original != path.read_bytes() or subprocess.run(
                        ["git", "diff", "--cached", "--quiet", "--", name], cwd=ROOT).returncode:
                    raise ValueError(f"Modified package: {name}")
            for path in old:
                path.unlink()
            print("Removed:", len(old))
        elif old:
            return 1
    except (OSError, ValueError, KeyError, BadZipFile, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
