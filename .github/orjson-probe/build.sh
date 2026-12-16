#!/bin/bash
# No network, checkout, shared caches or original wheel are mounted here.
set -euo pipefail
python -I -S /probe/check.py network
python -I /probe/check_ci_security.py bootstrap
[[ ! -e /origin ]]
python -I -m venv /fixture
py=/fixture/bin/python
install=("$py" -I -m pip install --no-index --no-cache-dir --find-links=/packages --require-hashes --no-deps)
if [[ -f /inputs/constraints.txt ]]; then
    # Only pre-fetched, hash-checked wheels are available to isolated build backends.
    extra=()
    if [[ -f /inputs/typing.txt ]]; then extra=(-r /inputs/typing.txt); fi
    "${install[@]}" --only-binary=:all: --no-binary=pyric,habluetooth \
        -c /inputs/constraints.txt -r /packages/fixture.txt "${extra[@]}"
else
    "${install[@]}" --only-binary=:all: -r /inputs/build.txt
    "${install[@]}" --only-binary=:all: --no-binary=pyric --no-build-isolation -r /packages/fixture.txt
fi
"$py" -I -S /probe/check.py built
