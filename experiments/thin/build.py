"""Isolated motion-grid builds, keeping the production pyramid and composition."""
import argparse
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from experiments.coverage.build import prepare
from experiments.flow12.build import edit

NAMES = ("carry", "span")


def specialize(source, name):
    if name not in NAMES:
        raise ValueError(name)
    code = Path(__file__).with_name("carry.hlsl").read_text(encoding="utf8")
    if name == "span":
        # Use the same number of candidates; expand the support rather than
        # chaining neighbouring matches from the current dispatch.
        code = edit(code, "k < 4 ? 2 : 8", "k < 4 ? 4 : 24")
    marker = "#ifdef FX_PROBE_REUSE\n    if (runnerCost == 1e6)"
    return edit(source, marker, code + "\n" + marker)


def build(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as tmp:
        src = Path(tmp)
        prepare(Path(__file__).resolve().parents[2], src)
        shader = src / "frayxel/midpoint.hlsl"
        shader.write_text(specialize(shader.read_text(encoding="utf8"), name), encoding="utf8")
        dest = src / "build"
        subprocess.run(["cmake", "-S", src, "-B", dest, "-A", "x64",
                        "-DFRAYXEL_AUTO_PAN=ON", "-DBUILD_TESTING=ON"], check=True)
        subprocess.run(["cmake", "--build", dest, "--config", "Release", "--target",
                        "frayxel_flow_probe", "--parallel", "3"], check=True)
        shutil.copy2(shader, folder / (name + ".hlsl"))
        shutil.copy2(dest / "Release/frayxel_flow_probe.dll", folder / (name + ".dll"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("name", choices=NAMES)
    args = parser.parse_args()
    build(args.folder.resolve(), args.name)
