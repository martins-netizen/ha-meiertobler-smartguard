"""Fail closed. Inspect isolation with -I -S before allowing Python startup hooks."""

import base64
import hashlib
import os
import socket
import subprocess
import sys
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
    for directory in ("/fixture", "/work", Path.home()):
        for path in Path(directory).rglob("*"):
            if path.is_file() and path.stat().st_size == 238648:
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
        "meteorjson": "3.13.0",
        "meteorjson-orjson": "0.1.0",
    }.items():
        require(metadata.version(name) == expected, name)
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
        print("Build completed without orjson.")
    else:
        {"network": network, "preflight": preflight, "runtime": runtime}[phase]()
