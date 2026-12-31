"""Exercise the proposed trust boundary on real, loopback-only TLS connections."""

from __future__ import annotations

import hashlib
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import aiohttp
import pytest
import pytest_socket
from yarl import URL

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardConnectionError,
    SmartGuardIdentity,
    SmartGuardInvalidResponseError,
)

from .test_https_qualification import _IDENTITY, _LOOPBACK, _tls_contexts

_EXPECTED = SmartGuardIdentity("fixture-id", "unit-a", "1001")
_REPLY = {"globalDeviceId": "fixture-id", "serialNumber": "unit-a", "deviceType": 1001}


async def _trial(origin, context, approved, key_scope):
    """Read only the anonymous identity. Key scope is external evidence."""
    if key_scope != "individual":
        raise PermissionError("unverified key scope")

    class BoundRequest(aiohttp.ClientRequest):
        async def send(self, conn):
            # Inspect the actual connection before aiohttp writes HTTP headers.
            transport = conn.transport
            peer = transport.get_extra_info("ssl_object") if transport else None
            if peer is None or peer.context is not context:
                raise aiohttp.ClientConnectionError("missing verified TLS")
            if hashlib.sha256(peer.getpeercert(binary_form=True)).digest() != approved:
                raise aiohttp.ClientConnectionError("unexpected certificate")
            return await super().send(conn)

    connector = aiohttp.TCPConnector(ssl=context, force_close=True)
    async with aiohttp.ClientSession(
        connector=connector,
        request_class=BoundRequest,
        cookie_jar=aiohttp.DummyCookieJar(),
        trust_env=False,
    ) as session:
        client = SmartGuardApiClient(_LOOPBACK, session)
        client._base_url = origin
        identity = await client.async_get_identity()
        if identity != _EXPECTED:
            raise SmartGuardInvalidResponseError("unexpected identity")
        return identity


@pytest.fixture
def endpoint(tmp_path, request, socket_enabled):
    """Serve synthetic data on loopback only, including deliberate TLS failures."""
    pytest_socket.socket_allow_hosts([_LOOPBACK])
    tls, context, approved, issued = _tls_contexts(
        tmp_path, getattr(request, "param", None)
    )
    received = []
    requests_started = 0
    reply = _REPLY.copy()

    class LocalServer(HTTPServer):
        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(3)
            return tls.wrap_socket(sock, server_side=True), addr

    class Handler(BaseHTTPRequestHandler):
        def handle(self):
            # Count even a partial request, without retaining its contents.
            nonlocal requests_started
            if self.rfile.peek(1):
                requests_started += 1
                super().handle()

        def parse_request(self):
            if not super().parse_request():
                return False
            received.append((self.command, self.path, "Authorization" in self.headers))
            return True

        def do_GET(self):
            body = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args):
            """Keep requests out of logs."""

    with LocalServer((_LOOPBACK, 0), Handler) as server:
        origin = URL.build(scheme="https", host=_LOOPBACK, port=server.server_port)
        thread = Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield (origin, context, approved), received, reply, issued
        finally:
            observed = len(received)
            server.shutdown()
            thread.join(timeout=5)
            assert not thread.is_alive()
            assert requests_started == len(received) == observed


async def test_anonymous_identity_over_verified_tls(endpoint):
    trial, received, _, _ = endpoint
    assert await _trial(*trial, "individual") == _EXPECTED
    assert received == [("GET", _IDENTITY, False)]


@pytest.mark.parametrize("scope", ["unknown", "shared"])
async def test_require_independent_key_evidence(endpoint, scope):
    trial, received, _, _ = endpoint
    with pytest.raises(PermissionError, match="key scope"):
        await _trial(*trial, scope)
    assert not received


@pytest.mark.parametrize(
    "endpoint",
    ["untrusted", "wrong-name", "missing-san", "expired"],
    indirect=True,
)
async def test_transport_stops_before_http(endpoint):
    trial, received, _, _ = endpoint
    with pytest.raises(SmartGuardConnectionError) as failure:
        await _trial(*trial, "individual")
    assert isinstance(failure.value.__cause__, aiohttp.ClientConnectorCertificateError)
    assert not received


@pytest.mark.parametrize("endpoint", ["reissued"], indirect=True)
async def test_reissue_requires_a_separate_approval(endpoint):
    """The same CA, SAN and key cannot authorise an unexpected new certificate."""
    trial, received, _, issued = endpoint
    origin, context, previous = trial
    assert previous != issued
    for _ in range(2):
        with pytest.raises(SmartGuardConnectionError) as failure:
            await _trial(*trial, "individual")
        assert str(failure.value.__cause__) == "unexpected certificate"
    assert not received

    # Simulate explicit re-enrolment using the issuer's independent record.
    assert await _trial(origin, context, issued, "individual") == _EXPECTED
    assert received == [("GET", _IDENTITY, False)]


@pytest.mark.parametrize("field", ["serialNumber", "globalDeviceId"])
async def test_correct_certificate_wrong_unit(endpoint, field):
    trial, received, reply, _ = endpoint
    reply[field] = "other-unit"
    with pytest.raises(SmartGuardInvalidResponseError, match="unexpected identity"):
        await _trial(*trial, "individual")
    assert received == [("GET", _IDENTITY, False)]
