"""Use inert bytes to verify the isolated test fixture without loading ImageMath."""

import base64
import csv
import hashlib
import runpy
import sysconfig
from pathlib import Path
from unittest.mock import patch

import pytest

PROBE = Path(__file__).resolve().parents[1] / ".github/ha-isolation/check.py"


def test_image_math_quarantine(tmp_path: Path) -> None:
    site = tmp_path / "site"
    dist = site / "pillow-13.0.0.dist-info"
    stash = tmp_path / "stash"
    dist.mkdir(parents=True)
    stash.mkdir()
    package = site / "PIL"
    package.mkdir()
    meta = dist / "METADATA"
    record = dist / "RECORD"
    native = package / ("_imagingmath" + sysconfig.get_config_var("EXT_SUFFIX"))
    wrapper = package / "ImageMath.py"
    normal = package / "Image.py"
    inputs = {
        native: b"native-placeholder",
        wrapper: b"source-placeholder",
        normal: b"ordinary-placeholder",
        meta: b"Metadata-Version: 2.1\nName: pillow\nVersion: 13.0.0\n\n",
    }
    with record.open("w", newline="", encoding="utf-8") as stream:
        rows = csv.writer(stream)
        for path, data in inputs.items():
            path.write_bytes(data)
            raw = hashlib.sha256(data).digest()
            digest = base64.urlsafe_b64encode(raw).decode().rstrip("=")
            rows.writerow([path.relative_to(site), "sha256=" + digest, len(data)])
        rows.writerow([record.relative_to(site), "", ""])

    probe = runpy.run_path(str(PROBE))
    quarantine = probe["quarantine"]
    check = probe["check_pillow"]
    with patch.dict(quarantine.__globals__, {"SITE": site}):
        with pytest.raises(SystemExit, match="ImageMath visible"):
            check()
        wrapper.write_bytes(b"x" * len(inputs[wrapper]))
        with pytest.raises(SystemExit, match="Pillow input hash"):
            quarantine(stash)
        assert native.exists() and not list(stash.iterdir())
        wrapper.write_bytes(inputs[wrapper])
        quarantine(stash)
        assert len(check()) == 2
        for withheld in (native, wrapper):
            assert not withheld.exists()
            assert (stash / withheld.name).read_bytes() == inputs[withheld]
            withheld.write_bytes(inputs[withheld])
            with pytest.raises(SystemExit, match="ImageMath visible"):
                check()
            withheld.unlink()
        normal.write_bytes(b"unexpected")
        with pytest.raises(SystemExit, match="Pillow file"):
            check()
        normal.write_bytes(inputs[normal])
        record.write_text("", encoding="utf-8")
        with pytest.raises(SystemExit, match="Pillow RECORD"):
            check()
