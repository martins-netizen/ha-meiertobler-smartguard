#!/bin/bash
# Use the clean base interpreter in a separate offline container.
# The fixture interpreter never sees the unmasked wheel.
set -euo pipefail
python -I -S /probe/check.py network
site=/fixture/lib/python3.14/site-packages
wheel=(/origin/orjson-*.whl)
pillow=(/origin/pillow-*.whl)
[[ ${#wheel[@]} -eq 1 && ${#pillow[@]} -eq 1 ]]
echo "e91c2b1cbeae768c98752e67e717e283d68dae45717b41f2d91eaee648e37b7d  ${pillow[0]}" | sha256sum -c -
echo "58a9619d88f8818d9ab6b39d70d203789457ba13c1ed5d274f33ce9ae7e81a36  ${wheel[0]}" | sha256sum -c -
python -I -m pip install --only-binary :all: --no-index --no-deps --no-compile --no-cache-dir --target "$site" "${wheel[0]}" "${pillow[0]}"
echo "4bee75dab47d388fdc3a0d21facc332fe7ed44cd2ea492be27841bd62b7ce8dd  $site/orjson/orjson.cpython-314-x86_64-linux-gnu.so" | sha256sum -c -
python -I -S /probe/check.py quarantine
