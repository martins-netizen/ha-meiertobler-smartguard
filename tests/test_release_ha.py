"""Test the release-only check of the pinned Home Assistant fixture."""

import io
import json
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from scripts import check_release_ha as check


def _response(body: bytes, url: str = check.LATEST_CORE_RELEASE_URL) -> MagicMock:
    response = MagicMock()
    response.geturl.return_value = url
    response.status = 200
    response.read.return_value = body
    response.__enter__.return_value = response
    return response


class TestReleaseHA(TestCase):
    """Accept only the exact, independently confirmed stable fixture."""

    def test_current_pin_ignores_the_minimum_group(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ci").mkdir()
            (root / "ci" / "pyproject.toml").write_text(
                '[dependency-groups]\n'
                'ci = ["pytest-homeassistant==2026.11.0"]\n'
                'ci-current = ["ruff", "pytest-homeassistant==2026.12.0"]\n',
                encoding="utf-8",
            )
            self.assertEqual(check.locked_current_ha(root), "2026.12.0")

    def test_fails_closed_on_bad_pins(self) -> None:
        cases = [
            'ci-current = ["ruff"]',
            'ci-current = ["pytest-homeassistant>=2026.12.0"]',
            'ci-current = ["pytest-homeassistant==2026.12.0b1"]',
            'ci-current = ["pytest-homeassistant==2026.12.0; python_version > \'3.13\'"]',
            'ci-current = ["pytest-homeassistant==2026.12.0", "pytest-homeassistant==2026.11.3"]',
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "ci").mkdir()
            path = root / "ci" / "pyproject.toml"
            for case in cases:
                with self.subTest(case=case):
                    path.write_text(f"[dependency-groups]\n{case}\n", encoding="utf-8")
                    with self.assertRaisesRegex(check.ReleaseHAError, "exactly one final"):
                        check.locked_current_ha(root)
            path.write_text("[dependency-groups]\n", encoding="utf-8")
            with self.assertRaisesRegex(check.ReleaseHAError, "missing the ci-current"):
                check.locked_current_ha(root)

    def test_fails_closed_on_missing_or_unreadable_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaisesRegex(check.ReleaseHAError, "Could not read"):
                check.locked_current_ha(root)
            (root / "ci").mkdir()
            (root / "ci" / "pyproject.toml").write_text("= broken", encoding="utf-8")
            with self.assertRaisesRegex(check.ReleaseHAError, "Could not read"):
                check.locked_current_ha(root)

    def test_queries_only_the_official_endpoint(self) -> None:
        body = b'{"tag_name":"2026.12.0","draft":false,"prerelease":false}'
        response = _response(body)
        with patch.object(check, "urlopen", return_value=response) as urlopen:
            self.assertEqual(check.latest_stable_ha(), "2026.12.0")
        self.assertEqual(urlopen.call_args.args[0].full_url, check.LATEST_CORE_RELEASE_URL)
        self.assertEqual(urlopen.call_args.kwargs, {"timeout": check.REQUEST_TIMEOUT})
        response.read.assert_called_once_with(check.MAX_RESPONSE_BYTES + 1)

    def test_rejects_nonfinal_or_incomplete_release_metadata(self) -> None:
        base = {"tag_name": "2026.12.0", "draft": False, "prerelease": False}
        cases = [
            {**base, "tag_name": "2026.12.0b3"},
            {**base, "tag_name": "2026.12"},
            {**base, "tag_name": "v2026.12.0"},
            {**base, "draft": True},
            {**base, "prerelease": True},
            {**base, "prerelease": 0},
            {"tag_name": "2026.12.0"},
        ]
        for case in cases:
            with (
                self.subTest(case=case),
                patch.object(check, "urlopen", return_value=_response(json.dumps(case).encode())),
                self.assertRaisesRegex(check.ReleaseHAError, "did not identify a final"),
            ):
                check.latest_stable_ha()

    def test_rejects_invalid_oversized_or_redirected_response(self) -> None:
        cases = [
            (_response(b"<html>"), "not valid JSON"),
            (_response(b"[]"), "not a release object"),
            (_response(b"x" * (check.MAX_RESPONSE_BYTES + 1)), "exceeded the size limit"),
            (_response(b"{}", "https://example.test/"), "unexpected"),
        ]
        for response, message in cases:
            with (
                self.subTest(message=message),
                patch.object(check, "urlopen", return_value=response),
                self.assertRaisesRegex(check.ReleaseHAError, message),
            ):
                check.latest_stable_ha()

    def test_network_errors_are_failures(self) -> None:
        cases = [
            (TimeoutError(), "Could not reach GitHub"),
            (URLError("DNS"), "Could not reach GitHub"),
            (HTTPError(check.LATEST_CORE_RELEASE_URL, 429, "Rate limited", None, None), "GitHub HTTP 429"),
        ]
        for error, message in cases:
            with (
                self.subTest(message=message),
                patch.object(check, "urlopen", side_effect=error),
                self.assertRaisesRegex(check.ReleaseHAError, message),
            ):
                check.latest_stable_ha()

    def test_cli_requires_an_exact_version_match(self) -> None:
        with (
            patch.object(check, "locked_current_ha", return_value="2026.11.3"),
            patch.object(check, "latest_stable_ha", return_value="2026.12.0"),
            redirect_stderr(io.StringIO()) as error,
        ):
            self.assertEqual(check.main(), 1)
        self.assertIn("2026.11.3", error.getvalue())
        self.assertIn("2026.12.0", error.getvalue())
        self.assertIn("Update the pinned fixture", error.getvalue())

    def test_cli_succeeds_when_verified(self) -> None:
        with (
            patch.object(check, "locked_current_ha", return_value="2026.12.0"),
            patch.object(check, "latest_stable_ha", return_value="2026.12.0"),
            redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(check.main(), 0)
        self.assertIn("matches the latest Home Assistant Core release (2026.12.0)", output.getvalue())
