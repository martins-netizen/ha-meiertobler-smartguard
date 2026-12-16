#!/bin/bash
set -euo pipefail
cd /work
cp -R /source/. .
export PATH="/fixture/bin:$PATH" UV_NO_CACHE=1 XDG_CACHE_HOME=/tmp/test-cache
python -I -S /probe/check.py preflight
python -I /probe/check.py runtime
python -m pip check
uv pip check --python /fixture/bin/python
python scripts/check_ci_security.py installed --ha-version "$HA_VERSION"
python scripts/validate.py
python -m ruff check .
python -m mypy custom_components/meiertobler_smartguard scripts/release.py \
    scripts/check_ci_security.py scripts/check_release_ha.py \
    scripts/check_quality_coverage.py tests/test_release.py
python -m pytest -q --disable-socket --allow-hosts=127.0.0.1,::1 \
    --cov=custom_components/meiertobler_smartguard --cov-report=term-missing \
    --cov-report=json:coverage.json --cov-fail-under=100
python scripts/check_quality_coverage.py
# Verify the same mounts, metadata and import path again after the suite.
python -I -S /probe/check.py preflight
python -I /probe/check.py runtime
