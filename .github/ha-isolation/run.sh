#!/bin/bash
# Never mount the checkout, Git credentials or shared caches in the containers.
set -euo pipefail
[[ $# == 1 && ${UV_OFFLINE:-} == true ]] || exit 2
case "$1:${HA_VERSION:-}" in
    ci:2026.12.2|ci-current:2026.12.3) ;;
    *) exit 2 ;;
esac

root=$(mktemp -d "${RUNNER_TEMP:?}/ha-isolation.XXXXXXXX")
trap 'rm -rf -- "$root"' EXIT
mkdir "$root"/{inputs,fixture,empty,origin,withheld,packages,probe,source}
touch "$root/blank"
# Record the actual checkout, including GitHub's prospective merge tree.
printf 'Verified input revision %s tree %s role %s\n' "$(git rev-parse HEAD)" "$(git rev-parse 'HEAD^{tree}')" "$1"
git archive HEAD | tar -x -C "$root/source"
cp "$root/source/.github/ha-isolation/"{build.sh,check.py,fetch.py,original.sh,suite.sh} \
    "$root/source/scripts/check_ci_security.py" "$root/probe/"
uv export --directory "$root/source/ci" --quiet --locked --offline --no-cache --only-group build \
    --no-emit-project --format requirements.txt --output-file "$root/inputs/build.txt"
uv export --directory "$root/source/ci" --quiet --locked --offline --no-cache --only-group "$1" \
    --no-emit-project --format requirements.txt --output-file "$root/inputs/fixture.txt"

image='python:3.14.11-trixie@sha256:40c1ebb9cd00eeb3d5d741f460f7dadeda104d878ea6ee80d3168273e37096f5'
# Stop for review when setup-python selects a newer security patch.
[[ $(python -I -S -c 'import platform; print(platform.python_version())') == 3.14.11 ]] || {
    echo "Review the pinned Python image against the runner patch" >&2
    exit 1
}
# Keep the exact same manifest digest if Docker Hub is unavailable.
if ! docker pull "$image"; then
    image="mirror.gcr.io/library/$image"
    docker pull "$image"
fi
private="rw,exec,nosuid,nodev,mode=0700,uid=$(id -u),gid=$(id -g)"
common=(docker run --rm --pull=never --read-only --user "$(id -u):$(id -g)"
    --cap-drop=ALL --security-opt=no-new-privileges:true --pids-limit=512
    --tmpfs "/tmp:$private,size=3g"
    -e HOME=/tmp -e UV_OFFLINE=true -e PIP_DISABLE_PIP_VERSION_CHECK=1 -e PIP_NO_CACHE_DIR=1
    -e PYTHONDONTWRITEBYTECODE=1 -v "$root/probe:/probe:ro")
offline=("${common[@]}" --network=none -e PIP_NO_INDEX=1)

echo "Acquire hash-locked inputs without running source builds"
"${common[@]}" -v "$root/inputs:/inputs:ro" -v "$root/packages:/packages" \
    -v "$root/origin:/origin" "$image" python -I /probe/fetch.py /packages /origin /inputs

echo "Build the fixture offline without the original wheel"
"${offline[@]}" -v "$root/inputs:/inputs:ro" -v "$root/packages:/packages:ro" \
    -v "$root/fixture:/fixture" "$image" bash /probe/build.sh

echo "Install deferred wheels and quarantine ImageMath offline"
"${offline[@]}" -v "$root/origin:/origin:ro" -v "$root/fixture:/fixture" \
    -v "$root/withheld:/withheld" \
    "$image" bash /probe/original.sh

site=/fixture/lib/python3.14/site-packages
testbox=("${offline[@]}" -v "$root/fixture:/fixture:ro"
    --tmpfs "/work:$private,size=1g")
mask=(-v "$root/empty:$site/orjson:ro")
preflight=("$image" /fixture/bin/python -I -S /probe/check.py preflight)

# Never start site initialization in these controls. A Docker error is not a rejection.
reject() {
    local reason=$1 output status
    shift
    status=0
    output=$("${testbox[@]}" "$@" "${preflight[@]}" 2>&1) || status=$?
    if [[ $status != 1 ]] || ! grep -Fxq "BLOCK: $reason" <<<"$output"; then
        printf 'Unexpected result for %s (%s)\n%s\n' "$reason" "$status" "$output" >&2
        exit 1
    fi
    printf 'Negative control passed: %s\n' "$reason"
}

reject "original visible"
reject "metadata missing" "${mask[@]}" -v "$root/empty:$site/orjson-3.13.0.dist-info:ro"
reject "hook" "${mask[@]}" -v "$root/blank:$site/meteorjson_orjson_startup.pth:ro"
reject "staging or cache" "${mask[@]}" -v "$root/empty:/packages:ro"
reject "native copy" "${mask[@]}" -v "$root$site/orjson/orjson.cpython-314-x86_64-linux-gnu.so:/tmp/copy.dat:ro"
withheld=("$root"/withheld/_imagingmath.*.so)
[[ ${#withheld[@]} -eq 1 && -f ${withheld[0]} && -f "$root/withheld/ImageMath.py" ]]
reject "ImageMath copy" "${mask[@]}" -v "$root/withheld/ImageMath.py:/tmp/source.dat:ro"
reject "ImageMath copy" "${mask[@]}" -v "${withheld[0]}:/tmp/native.dat:ro"

echo "Run the full suite offline for $1 on HA $HA_VERSION"
"${testbox[@]}" "${mask[@]}" -e HA_VERSION -v "$root/source:/source:ro" \
    "$image" bash /probe/suite.sh
printf 'Isolation suite complete for %s\n' "$1"
# Only the host can publish these receipts. A failed command exits before here.
case "$1" in
    ci) output=minimum ;;
    ci-current) output=current ;;
    *) exit 2 ;;
esac
if [[ -n ${GITHUB_OUTPUT:-} ]]; then
    printf '%s=%s:%s:%s:%s:%s:%s\n' "$output" "$1" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT" \
        "$(git rev-parse HEAD)" "$(git rev-parse 'HEAD^{tree}')" "$(date -u +%s)" >> "$GITHUB_OUTPUT"
fi
