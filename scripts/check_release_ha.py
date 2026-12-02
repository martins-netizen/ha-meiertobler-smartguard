"""Require the latest published Home Assistant Core fixture before packaging."""

import json
import re
import sys
import tomllib
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LATEST_CORE_RELEASE_URL = "https://api.github.com/repos/home-assistant/core/releases/latest"
REQUEST_TIMEOUT = 10
MAX_RESPONSE_BYTES = 1024 * 1024
_VERSION = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
_FIXTURE_PIN = re.compile(rf"pytest-homeassistant\s*==\s*({_VERSION})")


class ReleaseHAError(ValueError):
    """The pinned fixture or authoritative release could not be verified."""


def locked_current_ha(root: Path = ROOT) -> str:
    """Read the exact current Home Assistant fixture pin from the CI project."""
    try:
        with (root / "ci" / "pyproject.toml").open("rb") as source:
            project = tomllib.load(source)
    except (OSError, ValueError) as err:
        raise ReleaseHAError("Could not read ci/pyproject.toml.") from err

    groups = project.get("dependency-groups")
    requirements = groups.get("ci-current") if isinstance(groups, dict) else None
    if not isinstance(requirements, list):
        raise ReleaseHAError("ci/pyproject.toml is missing the ci-current dependency group.")

    fixtures = [
        requirement.strip()
        for requirement in requirements
        if isinstance(requirement, str)
        and re.match(r"\s*pytest[-_.]+homeassistant\b", requirement, re.IGNORECASE)
    ]
    if len(fixtures) == 1 and (match := _FIXTURE_PIN.fullmatch(fixtures[0])):
        return match[1]
    raise ReleaseHAError(
        "ci-current must contain exactly one final pytest-homeassistant==X.Y.Z pin."
    )


def latest_stable_ha() -> str:
    """Read the final release tag published by the official Core repository."""
    request = Request(
        LATEST_CORE_RELEASE_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "Cache-Control": "no-cache",
            "User-Agent": "SmartGuard-Release-Gate",
        },
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            if response.geturl() != LATEST_CORE_RELEASE_URL or response.status != 200:
                raise ReleaseHAError("GitHub returned an unexpected latest Core release response.")
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as err:
        raise ReleaseHAError(
            f"Could not verify the latest Home Assistant Core release: GitHub HTTP {err.code}."
        ) from err
    except (OSError, HTTPException) as err:
        raise ReleaseHAError(
            "Could not reach GitHub to verify the latest Home Assistant Core release."
        ) from err

    if len(body) > MAX_RESPONSE_BYTES:
        raise ReleaseHAError("GitHub's latest Core release response exceeded the size limit.")
    try:
        release = json.loads(body)
    except ValueError as err:
        raise ReleaseHAError("GitHub's latest Core release response was not valid JSON.") from err
    if not isinstance(release, dict):
        raise ReleaseHAError("GitHub's latest Core release response was not a release object.")
    tag = release.get("tag_name")
    if (
        not isinstance(tag, str)
        or re.fullmatch(_VERSION, tag) is None
        or release.get("draft") is not False
        or release.get("prerelease") is not False
    ):
        raise ReleaseHAError("GitHub did not identify a final Home Assistant Core release.")
    return tag


def main() -> int:
    """Check that the pinned current tests used the latest published Core."""
    try:
        pinned = locked_current_ha()
        latest = latest_stable_ha()
        if pinned != latest:
            raise ReleaseHAError(
                f"ci-current tests Home Assistant Core {pinned}, but the latest published "
                f"release is {latest}. Update the pinned fixture and rerun validation."
            )
    except ReleaseHAError as err:
        print(f"Release gate: {err}", file=sys.stderr)
        return 1
    print(f"Release gate: ci-current matches the latest Home Assistant Core release ({latest}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
