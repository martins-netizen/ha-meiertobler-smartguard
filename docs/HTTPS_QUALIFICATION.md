# HTTPS qualification for a separate read-only trial

The integration still uses local HTTP. These tests use in-memory TLS peers,
synthetic identifiers and temporary certificates. No device is contacted and
no credentials are needed. A passing test shows how this proposed trust model
behaves in isolation. It does not establish gateway compatibility or enable HTTPS.

## Test the proposed boundaries

Run `tests/test_https_qualification.py` under the normal offline suite. The
test injects an HTTPS origin and a memory-backed session into a test client.
It exercises the client's GET and status handling. Python TLS peers check a
temporary issuer, validity, endpoint address and approved leaf certificate on
each connection before sending a request. The HTTP responses are simulated.
No alternative path follows an error.

The read catalogue covers device identity, versions, controller and subsystem
configuration, all circuit and global points, optional readings and both
holiday timestamps. It is derived from the data-point definitions. Check
payloads, supported firmware and permissions separately on a test gateway.

## Before a device trial

1. For each supported model and firmware, obtain the expected gateway identity,
   intended address, trust chain and certificate fingerprint through a verified
   independent channel. Record who approved them and when, outside public logs.
   A certificate without a matching subject alternative name cannot pass this
   profile. Resolve this with the supplier before testing. Do not disable peer
   verification.
2. In an isolated test system, bind only the approved HTTPS origin and read
   paths. Require TLS 1.3, a trusted chain, valid dates, a matching endpoint and
   the approved leaf on **every** connection. Keep HTTP fallback, redirects,
   environment proxies, shared cookies and automatic retries disabled.
3. Verify the expected device identity before any authenticated read. Confirm
   the authentication scheme and minimum read permissions with the supplier.
   If identity itself requires authentication, qualify this flow separately.
   Keep any credentials in an approved secret store and restrict them to the
   verified connection. Never include credentials, certificates, identifiers,
   addresses or raw replies in diagnostics, issues or logs.
4. Test each supported read with and without the approved role as applicable.
   Record only the route category, response status, schema validity and whether
   the result matches the intended device. Distinguish 401 from 403. Check
   configuration, circuit discovery and all mandatory readings independently.
   Verify optional readings and holiday points 5226 and 5227 explicitly. Keep
   unsupported features unavailable. A readable mode alone does not establish
   full compatibility.
5. Confirm that loss of trust, a changed identity, an unexpected certificate,
   timeout or server error cannot trigger a downgrade or a write. Rehearse a
   planned certificate renewal and a device replacement separately. Suspend
   access, verify the new identity and trust data independently, obtain approval,
   then repeat the read-only checks. For recovery retain the last approved
   settings only while fully valid. Otherwise stay disconnected.
6. Review residual HTTP access under the independent network workstream.
   Document the result even if HTTPS succeeds. An integration migration and
   any write tests each require separate decisions.

The [Python TLS documentation](https://docs.python.org/3/library/ssl.html)
covers context verification and in-memory TLS. Check
[aiohttp transport behaviour](https://docs.aiohttp.org/en/stable/client_advanced.html#ssl-control-for-tcp-sockets)
before adopting any production transport. The test session implements the
combined verification policy independently of aiohttp.
