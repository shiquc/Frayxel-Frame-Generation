"""Reconstruct an experiment's working layout without touching its archive."""
import argparse
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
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


def restore(name, parent):
    source = HERE.parent / name
    dest = parent.resolve() / ("frayxel-" + FOLDERS[name])
    if HERE.parents[1] in dest.parents:
        raise ValueError("Choose a directory outside the repository")
    dest.mkdir(parents=True, exist_ok=False)
    for f in source.iterdir():
        if f.is_file() and f.suffix in {".py", ".hlsl", ".cpp", ".cmd", ".diff"}:
            shutil.copyfile(f, dest / f.name)
    results = source / "results"
    for f in results.rglob("*"):
        if f.is_file():
            target = dest / f.relative_to(results)
            if target.name.endswith(".log.txt"):
                target = target.with_suffix("")
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(f, target)
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", choices=FOLDERS)
    parser.add_argument("parent", type=Path)
    options = parser.parse_args()
    restore(options.name, options.parent)
