"""Restore the archived tree or one offline analysis into a new directory."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "records.zip"
SHA256 = "58a19a59e7a102d786b0ffd7d3b7f06d5a1bb4f920a558c1923c14f575c0fc28"
FOLDERS = {
    "audit084": "audit-c071405",
    "color_jump": "color084",
    "camera_progress": "diagnosis-c071405",
    "double_matte": "matte084",
    "edge_bank": "edge-bank084",
    "back_check": "reconstruct084",
    "flow_review": "stop084",
    "paired_reuse": "reuse084",
}


def layout(name, path):
    """Keep the original paths for a full restore, or flatten results for replay."""
    if name == "all":
        return path
    if path.parts[0] != name:
        return None
    if len(path.parts) == 2 and path.suffix in {".py", ".hlsl", ".cpp", ".cmd", ".diff"}:
        return Path(path.name)
    if path.parts[1] == "results":
        target = path.relative_to(name, "results")
        return target.with_suffix("") if target.name.endswith(".log.txt") else target
    return None


def restore(name, parent):
    folder = "experiments" if name == "all" else "frayxel-" + FOLDERS[name]
    dest = parent.resolve() / folder
    if HERE.parents[1] in dest.parents:
        raise ValueError("Choose a directory outside the repository")
    payload = ARCHIVE.read_bytes()
    if sha256(payload).hexdigest() != SHA256:
        raise ValueError("records.zip checksum mismatch")
    with ZipFile(BytesIO(payload)) as archive:
        dest.mkdir(parents=True, exist_ok=False)
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            path = Path(entry.filename).relative_to("experiments")
            relative = layout(name, path)
            if relative is None:
                continue
            target = dest / relative
            if dest not in target.resolve().parents:
                raise ValueError(entry.filename)
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as f:
                f.write(archive.read(entry))
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=["all", *FOLDERS])
    parser.add_argument("parent", type=Path)
    options = parser.parse_args()
    restore(options.name, options.parent)
