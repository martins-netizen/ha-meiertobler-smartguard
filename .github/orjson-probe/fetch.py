"""Fetch pinned files only. Never run an sdist backend in the networked phase."""

import hashlib
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

# These two package sets must never share a mount in the build container.
wheels, original, inputs = map(Path, sys.argv[1:])
lock = (inputs / "fixture.txt").read_text()
parts = re.split(r"(?m)(?=^[a-zA-Z0-9])", lock)
sources = {
    "pyric": "08/64/a99f27d3b4347486c7bfc0aa516016c46dc4c0f380ffccbd742a61af1eda/PyRIC-0.1.6.3.tar.gz",
}
if (inputs / "constraints.txt").exists():
    sources["habluetooth"] = (
        "fe/45/726ea93f1614cedc4554d4bac9d511acd2020ecdfc677ebad4917210c70e/habluetooth-7.2.2.tar.gz"
    )
origin = "25/de/a82acf93bdcca0c79ccff25ef0c6868d24ccbc2e72f21fae39c8cabce4f1/orjson-3.13.0-cp314-cp314-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"


def download(relative, entry, directory):
    """Only accept files whose hash is in the original fixture."""
    with urllib.request.urlopen(
        "https://files.pythonhosted.org/packages/" + relative, timeout=60
    ) as response:
        data = response.read(16 * 1024 * 1024)
    digest = hashlib.sha256(data).hexdigest()
    if digest not in re.findall(r"--hash=sha256:([0-9a-f]{64})\b", entry):
        raise SystemExit("File does not match the lock")
    (directory / Path(relative).name).write_bytes(data)


def take(name):
    matches = [p for p in parts if p.startswith(name + "==")]
    if len(matches) != 1:
        raise SystemExit(f"Expected a single {name} entry")
    return matches[0]


item = take("orjson")
if not item.startswith("orjson==3.13.0 "):
    raise SystemExit("Unexpected original version")
download(origin, item, original)
parts.remove(item)
(wheels / "fixture.txt").write_text("".join(parts))
for name, path in sources.items():
    item = take(name)
    download(path, item, wheels)
    parts.remove(item)

(wheels / "binary.txt").write_text("".join(parts))
cmd = [
    sys.executable,
    "-I",
    "-m",
    "pip",
    "download",
    "--no-cache-dir",
    "--no-deps",
    "--only-binary=:all:",
    "--require-hashes",
    "--dest",
    str(wheels),
    "-r",
    str(wheels / "binary.txt"),
    "-r",
    str(inputs / "build.txt"),
]
if (inputs / "typing.txt").exists():
    cmd.extend(["-r", str(inputs / "typing.txt")])
subprocess.run(cmd, check=True)
if list(wheels.glob("orjson-*")):
    raise SystemExit("Original package leaked into build inputs")
