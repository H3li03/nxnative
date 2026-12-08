#!/usr/bin/env python3
"""Build a separate experimental shader library; never modify the original."""
import argparse
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "dm/tools"))
import shader_lib

p = argparse.ArgumentParser()
p.add_argument("image", type=pathlib.Path)
p.add_argument("output", type=pathlib.Path)
p.add_argument("--scale", type=int, choices=(2, 4), required=True)
a = p.parse_args()
a.output.mkdir(parents=True, exist_ok=True)
dst = a.output / a.image.name
folder = dst.with_suffix("")
if dst.exists() or folder.exists():
    sys.exit("Output already exists; choose a fresh output directory")
shutil.copy2(a.image, dst)
shader_lib.expand(str(dst))
key = "ca0914e6db646d89"
changed = []
for src in sorted(folder.glob(key + "*.metal")):
    lib = src.with_suffix(".metallib")
    if not lib.is_file():
        continue
    code = src.read_text()
    # Scale the final sampling coordinates, including the four tap offsets.
    pattern = r"select\((_311|_443|_457|_471|_485), float2\(0\.0\), isnan\(\1\)\)"
    patched, count = re.subn(pattern, lambda m: "(" + m.group(0) + f" * {a.scale}.0f)", code)
    if not count:
        continue
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        metal = tmp / src.name
        metal.write_text(patched)
        air = tmp / "water.air"
        out = tmp / lib.name
        subprocess.run(["xcrun", "-sdk", "macosx", "metal", "-c", "-O1",
                        "-mmacosx-version-min=26.6", "-fpreserve-invariance", "-fwrapv",
                        str(metal), "-o", str(air)], check=True)
        subprocess.run(["xcrun", "-sdk", "macosx", "metallib", str(air), "-o", str(out)], check=True)
        shutil.copy2(out, lib)
    src.write_text(patched)
    changed.append(src.name)
    print(f"{src.name}: {count} sampling expressions scaled")
if key + "_b.metal" not in changed:
    sys.exit("Expected base shader was not patched; do not use this output")
print("Experimental library:", folder)
print("Launch with DM_MSL_DIR=" + str(a.output.resolve()))
