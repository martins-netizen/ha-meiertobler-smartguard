# HTTPS qualification for a separate read-only trial

The integration still uses local HTTP. These tests use in-memory TLS peers,
a loopback server, synthetic identifiers and temporary certificates. They
contact no gateway and use no credentials. Passing tests verify this model
in isolation. Gateway compatibility and HTTPS activation remain open.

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

### Separate evidence for one physical gateway

A repeated fingerprint means that the observers saw the same certificate.
It cannot establish who holds the private key. A second device using the same
key and certificate could pass that check. Comparing the returned identifiers
can detect a mix-up, but those identifiers come from the same peer.

Require independent evidence of one key per device, how it is protected and
how its certificate is tied to the intended unit. Prefer a device-generated
key with an operator-managed certificate if supported. Ask how replacement,
reset, revocation and renewal work. Unknown or shared key scope stops the
trial. Never enrol from the first network response or silently learn a new
fingerprint. A new certificate needs fresh approval even with the same key.

Run `tests/test_https_enrolment.py` for the transport experiment. It uses
the real aiohttp client on IPv4 loopback and the integration's anonymous
identity reader. Its test-only request class checks the approved leaf on the
same TLS connection before sending headers. Standard TLS verification remains
enabled. The issuer supplies an independent synthetic record for a manual
renewal exercise. Key scope is an explicit test input, not something TLS
can discover. A wrong serial number or global ID ends the trial after the
single anonymous GET.

This exercises a fresh connection, with no session reuse, authenticated
requests or device data. The request hook depends on the installed aiohttp
version. Recheck that boundary on upgrades. A fingerprint alone or a separate
preflight connection does not implement this policy.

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
