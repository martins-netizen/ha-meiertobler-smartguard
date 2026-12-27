"""Fail closed. Inspect isolation with -I -S before allowing Python startup hooks."""

import base64
import csv
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import sysconfig
import tempfile
from importlib import metadata
from pathlib import Path

SITE = Path("/fixture/lib/python3.14/site-packages")
NATIVE = "4bee75dab47d388fdc3a0d21facc332fe7ed44cd2ea492be27841bd62b7ce8dd"


def require(condition, reason):
    if not condition:
        raise SystemExit(f"BLOCK: {reason}")


def network():
    require(sys.flags.isolated and sys.flags.no_site, "startup mode")
    require(os.geteuid() != 0, "privileged user")
    scratch = Path(tempfile.gettempdir())
    require(scratch == Path.home(), "unexpected temporary directory")
    require(
        scratch.stat().st_uid == os.geteuid()
        and scratch.stat().st_mode & 0o777 == 0o700,
        "temporary directory permissions",
    )
    print("Private temporary directory verified (0700).")
    status = Path("/proc/self/status").read_text().splitlines()
    require(
        "NoNewPrivs:\t1" in status and "CapEff:\t0000000000000000" in status,
        "privileges",
    )
    require(not Path("/var/run/docker.sock").exists(), "host socket")
    require({name for _, name in socket.if_nameindex()} == {"lo"}, "network interfaces")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
    print("Non-root, no effective capabilities, loopback only.")


def pillow_files():
    """Read RECORD directly. Distribution.files can omit absent files."""
    paths = list(SITE.glob("pillow-*.dist-info"))
    require(len(paths) == 1, "Pillow distribution")
    folder = paths[0]
    required = {folder / "METADATA", folder / "RECORD", SITE / "PIL/Image.py"}
    require(
        not folder.is_symlink()
        and all(p.is_file() and not p.is_symlink() for p in required),
        "Pillow metadata",
    )
    dist = metadata.Distribution.at(folder)
    require(
        dist.metadata.get("Name", "").lower() == "pillow" and dist.version == "13.0.0",
        "Pillow version",
    )
    suffix = sysconfig.get_config_var("EXT_SUFFIX")
    names = {"PIL/ImageMath.py", "PIL/_imagingmath" + suffix}
    result = {}
    seen = set()
    with (folder / "RECORD").open(encoding="utf-8", newline="") as stream:
        for name, fingerprint, size in csv.reader(stream, strict=True):
            path = SITE / name
            require(
                name
                and not Path(name).is_absolute()
                and ".." not in Path(name).parts
                and path not in seen
                and path.resolve().is_relative_to(SITE.resolve()),
                "Pillow path",
            )
            seen.add(path)
            if path == folder / "RECORD":
                continue
            algorithm, _, encoded = fingerprint.partition("=")
            require(
                algorithm == "sha256" and len(encoded) == 43 and size.isdecimal(),
                "Pillow digest",
            )
            digest = base64.b64decode(encoded + "=", altchars=b"-_", validate=True)
            require(len(digest) == 32, "Pillow digest")
            if name in names:
                require(int(size) > 0, "Pillow size")
                result[path] = (int(size), digest)
            else:
                require(
                    path.is_file()
                    and not path.is_symlink()
                    and path.stat().st_size == int(size)
                    and hashlib.sha256(path.read_bytes()).digest() == digest,
                    "Pillow file",
                )
    require(len(result) == 2 and required <= seen, "Pillow RECORD")
    return result


def quarantine(target):
    """Run only in the disposable offline installer, never inside HA."""
    require(target.is_dir() and not any(target.iterdir()), "Pillow staging")
    targets = pillow_files()
    for path, (size, digest) in targets.items():
        require(path.is_file() and not path.is_symlink(), "Pillow input")
        require(path.stat().st_size == size, "Pillow input size")
        require(hashlib.sha256(path.read_bytes()).digest() == digest, "Pillow input hash")
    for path in targets:
        shutil.move(str(path), target / path.name)
    print("ImageMath and its native extension withheld from the test fixture.")


def check_pillow():
    require(not Path("/withheld").exists(), "Pillow staging")
    targets = pillow_files()
    require(all(not os.path.lexists(path) for path in targets), "ImageMath visible")
    return set(targets.values())


def preflight():
    network()
    require(os.statvfs(SITE).f_flag & os.ST_RDONLY, "writable fixture")
    require(os.statvfs(SITE / "orjson").f_flag & os.ST_RDONLY, "writable mask")
    require(not any((SITE / "orjson").iterdir()), "original visible")
    require((SITE / "orjson-3.13.0.dist-info/METADATA").is_file(), "metadata missing")
    hook = SITE / "meteorjson_orjson_startup.pth"
    require(
        hook.read_text().strip()
        == "import _meteorjson_orjson; _meteorjson_orjson.install()",
        "hook",
    )
    for folder in (
        "/origin",
        "/packages",
        "/inputs",
        "/root/.cache",
        Path.home() / ".cache",
    ):
        require(not Path(folder).exists(), "staging or cache")
    protected = check_pillow()
    sizes = {size for size, _ in protected}
    for directory in ("/fixture", "/work", Path.home()):
        for path in Path(directory).rglob("*"):
            if not path.is_file():
                continue
            size = path.stat().st_size
            if size in sizes:
                require(
                    (size, hashlib.sha256(path.read_bytes()).digest()) not in protected,
                    "ImageMath copy",
                )
            if path.suffix == ".pyc":
                require(
                    path.name.split(".")[0] not in {"ImageMath", "_imagingmath"},
                    "ImageMath bytecode",
                )
            if size == 238648:
                require(
                    hashlib.sha256(path.read_bytes()).hexdigest() != NATIVE,
                    "native copy",
                )
    print("Pre-site filesystem checks passed.")


def runtime():
    ha_version = os.environ.get("HA_VERSION")
    require(ha_version in {"2026.12.2", "2026.12.3"}, "HA version")
    for name, expected in {
        "homeassistant": ha_version,
        "pytest-homeassistant": ha_version,
        "orjson": "3.13.0",
        "pillow": "13.0.0",
        "meteorjson": "3.13.0",
        "meteorjson-orjson": "0.1.0",
    }.items():
        require(metadata.version(name) == expected, name)
    check_pillow()
    for name in ("orjson", "meteorjson", "meteorjson-orjson"):
        dist = metadata.distribution(name)
        for item in dist.files:
            if name == "orjson" and str(item).startswith("orjson/"):
                require(not item.locate().exists(), "unmasked file")
            elif item.hash:
                digest = base64.urlsafe_b64encode(
                    hashlib.sha256(item.locate().read_bytes()).digest()
                )
                require(
                    item.hash.mode == "sha256"
                    and digest.decode().rstrip("=") == item.hash.value,
                    "RECORD",
                )
    child = """
import orjson, meteorjson, sys
import importlib.util
from PIL import Image
for name in ("PIL.ImageMath", "PIL._imagingmath"):
    if name in sys.modules or importlib.util.find_spec(name) is not None:
        raise SystemExit("unexpected ImageMath module")
if Image.new("L", (1, 1), 7).getpixel((0, 0)) != 7:
    raise SystemExit("Pillow smoke test failed")
from homeassistant.util.json import json_loads
if not (orjson is meteorjson and orjson.orjson is meteorjson.meteorjson
        and sys.modules['orjson.orjson'] is meteorjson.meteorjson):
    raise SystemExit('unexpected module')
if json_loads(orjson.dumps({'n': 1})) != {'n': 1}:
    raise SystemExit('JSON round trip failed')
if '/orjson/orjson.' in open('/proc/self/maps').read():
    raise SystemExit('unexpected native module')
"""
    for flags in ([], ["-I"]):
        subprocess.run([sys.executable, *flags, "-c", child], check=True)
    print("ImageMath unavailable and basic Pillow operations passed in both modes.")
    print(
        "Distribution hashes, module identities and HA JSON passed in normal and isolated mode."
    )


if __name__ == "__main__":
    (phase,) = sys.argv[1:]
    if phase == "built":
        network()
        require(
            not (SITE / "orjson").exists()
            and not list(SITE.glob("orjson-*.dist-info")),
            "build contamination",
        )
        require(
            not (SITE / "PIL").exists() and not list(SITE.glob("pillow-*.dist-info")),
            "Pillow build contamination",
        )
        print("Build completed without orjson or Pillow.")
    elif phase == "quarantine":
        network()
        quarantine(Path("/withheld"))
    else:
        {"network": network, "preflight": preflight, "runtime": runtime}[phase]()
