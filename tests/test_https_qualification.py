"""Offline TLS qualification model. No changes to the integration transport."""

from __future__ import annotations

import hashlib
import ipaddress
import json
import ssl
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from yarl import URL

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardConnectionError,
    SmartGuardInvalidResponseError,
)
from custom_components.meiertobler_smartguard.const import (
    CIRCUIT_DATA_POINTS,
    EXPECTED_DEVICE_TYPE,
    GLOBAL_DATA_POINTS,
    MODULE_LABEL_KEYS,
    OPTIONAL_DATA_POINTS,
)

from .test_api import FakeResponse

_LOOPBACK = "127.0.0.1"
_SERIAL = "synthetic"
_IDENTITY = "/api/v1/system/device/identity"
_BASE = f"/api/v1/{EXPECTED_DEVICE_TYPE}/{_SERIAL}"
_MODE = f"{_BASE}/1/2/datapoints/5004"
_READ_PATHS = frozenset(
    {
        _IDENTITY,
        "/api/v1/system/device/versions",
        *(
            f"{_BASE}/{key[0]}/{key[1]}/config" if key else f"{_BASE}/config"
            for key in MODULE_LABEL_KEYS
        ),
        *(
            point.path(_SERIAL)
            for point in (*GLOBAL_DATA_POINTS, *OPTIONAL_DATA_POINTS)
        ),
        *(
            point.path(_SERIAL)
            for points in CIRCUIT_DATA_POINTS.values()
            for point in points
        ),
    }
)


def _tls_contexts(directory, scenario):
    """Use a temporary CA and two different certificates for the same endpoint."""
    now = datetime.now(UTC)
    signer = ec.generate_private_key(ec.SECP256R1())
    issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test issuer")])
    base = (
        x509.CertificateBuilder()
        .issuer_name(issuer)
        .not_valid_before(now - timedelta(days=2))
    )
    ca = (
        base.subject_name(issuer)
        .public_key(signer.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_after(now + timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(False, False, False, False, False, True, True, None, None),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(signer.public_key()),
            critical=False,
        )
        .sign(signer, hashes.SHA256())
    )
    address = "192.0.2.1" if scenario == "wrong-name" else _LOOPBACK
    key = ec.generate_private_key(ec.SECP256R1())
    leaf = (
        base.subject_name(
            x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "lab.invalid")])
        )
        .public_key(key.public_key())
        .not_valid_after(now + timedelta(days=-1 if scenario == "expired" else 1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(signer.public_key()),
            critical=False,
        )
    )
    if scenario != "missing-san":
        leaf = leaf.add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address(address))]
            ),
            critical=False,
        )
    approved = leaf.serial_number(x509.random_serial_number()).sign(
        signer, hashes.SHA256()
    )
    current = approved
    if scenario == "reissued":
        current = leaf.serial_number(x509.random_serial_number()).sign(
            signer, hashes.SHA256()
        )
    path = directory / "test-only.pem"
    path.touch(mode=0o600)
    try:
        path.write_bytes(
            current.public_bytes(serialization.Encoding.PEM)
            + key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.load_cert_chain(path)
    finally:
        path.unlink()
    client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    client.hostname_checks_common_name = False
    if scenario != "untrusted":
        client.load_verify_locations(
            cadata=ca.public_bytes(serialization.Encoding.PEM).decode()
        )
    client.minimum_version = server.minimum_version = ssl.TLSVersion.TLSv1_3
    # The test issuer provides both records independently of the TLS connection.
    return (
        server,
        client,
        approved.fingerprint(hashes.SHA256()),
        current.fingerprint(hashes.SHA256()),
    )


class _MemorySession:
    """Bridge the real client's GET method to two TLS peers entirely in memory."""

    def __init__(self, server, client, approved):
        self._server = server
        self._client = client
        self._approved = approved
        self.status = 200
        self.received = []

    def get(self, url, *, headers, timeout, allow_redirects):
        """Authenticate the peer before sending anything on this connection."""
        assert url.origin() == URL("https://127.0.0.1")
        assert url.path in _READ_PATHS
        assert not allow_redirects
        assert timeout.total > 0
        assert headers == {"Accept": "application/json"}
        incoming, outgoing, peer_in, peer_out = (ssl.MemoryBIO() for _ in range(4))
        client = self._client.wrap_bio(incoming, outgoing, server_hostname=_LOOPBACK)
        server = self._server.wrap_bio(peer_in, peer_out, server_side=True)
        completed = set()
        for _ in range(10):
            for side in (client, server):
                try:
                    side.do_handshake()
                    completed.add(side)
                except ssl.SSLWantReadError:
                    pass
            peer_in.write(outgoing.read())
            incoming.write(peer_out.read())
            if len(completed) == 2:
                break
        else:
            pytest.fail("TLS handshake incomplete")
        assert client.version() == "TLSv1.3"
        if (
            hashlib.sha256(client.getpeercert(binary_form=True)).digest()
            != self._approved
        ):
            raise ssl.SSLCertVerificationError("certificate changed")
        request = f"GET {url.path} HTTP/1.1\r\nHost: {_LOOPBACK}\r\n\r\n".encode()
        client.write(request)
        peer_in.write(outgoing.read())
        self.received.append(server.read().split(b"\r\n")[0])
        server.write(b'{"test":true}')
        incoming.write(peer_out.read())
        return FakeResponse(self.status, json.loads(client.read()))


@pytest.fixture
def lab(tmp_path, request):
    """Substitute the HTTPS origin for this test instance only."""
    server, context, approved, _ = _tls_contexts(tmp_path, getattr(request, "param", None))
    session = _MemorySession(server, context, approved)
    client = SmartGuardApiClient(_LOOPBACK, session)
    client._base_url = URL("https://127.0.0.1")
    return session, client


@pytest.mark.parametrize(
    "lab",
    ["wrong-name", "missing-san", "expired", "untrusted", "reissued"],
    indirect=True,
)
async def test_reject_peer_before_any_http_request(lab):
    """A valid reissue by the same CA still requires explicit re-enrolment."""
    session, client = lab
    with pytest.raises(ssl.SSLCertVerificationError):
        await client._async_get_json(_IDENTITY)
    assert not session.received


async def test_read_paths_over_authenticated_tls(lab):
    """Exercise the complete read catalogue without any production endpoint."""
    session, client = lab
    assert {
        _IDENTITY,
        _MODE,
        f"{_BASE}/1/2/datapoints/5226",
        f"{_BASE}/1/2/datapoints/5227",
    } <= _READ_PATHS
    for path in sorted(_READ_PATHS):
        assert await client._async_get_json(path) == {"test": True}
    assert session.received == [
        f"GET {path} HTTP/1.1".encode() for path in sorted(_READ_PATHS)
    ]


@pytest.mark.parametrize(
    ("path", "status"),
    [
        (_MODE, 401),
        (f"{_BASE}/1/2/datapoints/5226", 403),
        (f"{_BASE}/1/2/datapoints/5227", 403),
        (_IDENTITY, 302),
        (_IDENTITY, 503),
    ],
)
async def test_no_redirect_retry_or_downgrade(lab, path, status):
    session, client = lab
    session.status = status
    expected = (
        SmartGuardConnectionError if status >= 500 else SmartGuardInvalidResponseError
    )
    with pytest.raises(expected):
        await client._async_get_json(path)
    assert session.received == [f"GET {path} HTTP/1.1".encode()]
