"""Synthetic R2 receiver, with real ASGI and in-memory HTTP only."""
from dataclasses import replace
from datetime import timedelta
import io
from socket import AF_UNIX
from ssl import CERT_REQUIRED
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from test_workspace_app import settings
import test_wsf_procurement_reference as base_fixture
from test_wsf_procurement_reference_asgi_fetch import MemorySocket, deny_external
from workspace_app import wsf_procurement_reference as consumer
from workspace_app import wsf_procurement_tls as tls
from workspace_app.access import P704AccessResolver
from workspace_app.main import CSRF_HEADER, RELEASE_HEADER, create_app
from workspace_app.release import load_release
from workspace_app.wsf_manual_context import _json
from workspace_app.wsf_procurement_standing import HEADER, MODE, RECEIPT, SCHEMA, ProcurementStandingPin
from workspace_app.wsf_procurement_standing import SelectedProcurementSource
from wsf_manual_operator import write_new


ORIGIN = "http://127.0.0.1:8769"
API = "/api/app/v1/procurement-reference"


class StandingReceiverTests(unittest.TestCase):
    def setUp(self):
        old = base_fixture.ProcurementReferenceTests(
            "test_real_independent_permission_and_no_state_write"
        )
        self.addCleanup(old.doCleanups)
        old.setUp()
        self.fixture = old
        ids = [f"DL-standing-fixture-{i:02d}" for i in range(12)]
        old.policy["deal_ids"] = ids
        old.admit()
        policy = dict(old.policy, schema=SCHEMA, draft_blob="d" * 40,
                      source_release="e" * 40, expires_at=None, admission_mode=MODE)
        raw = _json(policy)
        digest = consumer.sha
        pin = ProcurementStandingPin(
            contract_blob=policy["draft_blob"], decision="FIXTURE-SUCCESSOR-DECISION",
            policy_sha256=digest(raw), producer_release=policy["source_release"],
            producer_contract_blob="f" * 40, producer_policy_sha256="1" * 64,
            receipt_sha256="",
            legacy_policy_sha256=digest(_json(old.policy)), legacy_manifest_sha256="2" * 64,
        )
        receipt = _json(dict(
            schema=RECEIPT, decision=pin.decision, producer_release=pin.producer_release,
            producer_contract_blob=pin.producer_contract_blob,
            producer_policy_sha256=pin.producer_policy_sha256, consumer_policy_sha256=pin.policy_sha256,
            legacy_manifest_sha256=pin.legacy_manifest_sha256, admitted_count=12, excluded_count=9,
            admission_mode=MODE, expires_at=None,
        ))
        self.pin = replace(pin, receipt_sha256=digest(receipt))
        config = old.root / "config"
        write_new(config / "procurement-reference-successor-policy.json", raw)
        write_new(config / "procurement-reference-successor-receipt.json", receipt)
        self.selected = SelectedProcurementSource(
            pin.producer_release, pin.producer_contract_blob,
            pin.producer_policy_sha256, consumer.SOURCE_PATH,
        )
        invented = dict(old.result, source_release=policy["source_release"],
                        items=[dict(old.result["items"][0], deal_id=i) for i in ids])
        self.body = JSONResponse(invented).body
        self.attempts = []
        self.echo = [self.pin.wire()]
        test = self

        self.current_leaf = b"fictional selected leaf"
        self.offered_leaf = self.current_leaf
        self.return_existing = None
        self.session_reused = False

        class WatchedSocket(MemorySocket):
            family = AF_UNIX
            server_side = False
            server_hostname = "tender-wsf-fixture.invalid"
            context = SimpleNamespace(verify_mode=CERT_REQUIRED, check_hostname=True)

            def fileno(self):
                return -1 if self.closed else 17

            def version(self):
                return "TLSv1.3"

            def getpeercert(self, *, binary_form):
                test.assertIs(binary_form, True)
                self.pin_checked = True
                return self.leaf

            def settimeout(self, seconds):
                test.assertEqual(seconds, 5)

            def sendall(self, value):
                test.assertIs(self.pin_checked, True)
                test.assertEqual(self.leaf, test.current_leaf)
                super().sendall(value)

            def makefile(self, mode, *_a, **_kw):
                socket = self

                class CountBody(io.BytesIO):
                    def read(self, *a, **kw):
                        socket.body_reads += 1
                        return super().read(*a, **kw)
                return CountBody(self.reply)

        def acquire_channel():
            if self.return_existing is not None:
                return self.return_existing
            peer = WatchedSocket(self.body)
            peer.leaf = self.offered_leaf
            peer.session_reused = self.session_reused
            peer.pin_checked = False
            peer.body_reads = 0
            lines = b"".join(HEADER.encode() + b": " + echo.encode() + b"\r\n"
                             for echo in self.echo)
            if lines:
                before, body = peer.reply.split(b"\r\n\r\n", 1)
                peer.reply = before + b"\r\n" + lines + b"\r\n" + body
            self.attempts.append(peer)
            return peer

        self.socket_type = WatchedSocket
        self.channel = tls.ProcurementTLSReceiver(
            tls.ProcurementTLSPeerPin(
                self.selected, WatchedSocket.server_hostname, digest(self.current_leaf),
            ),
            acquire_channel,
        )
        self.runtime = consumer.RuntimeProcurementReference(
            old.root, clock=lambda: old.now, standing_pin=self.pin,
            selected_source=lambda: self.selected, standing_tls=self.channel,
        )
        app = create_app(settings(old.root), access_resolver=P704AccessResolver(old.root),
                         procurement_reference=self.runtime)
        self.client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        headers = {"Origin": ORIGIN, RELEASE_HEADER: load_release().release_id}
        boot = self.client.post("/api/app/v1/session/bootstrap", headers=headers)
        self.assertEqual(boot.status_code, 200)
        self.headers = dict(headers, **{CSRF_HEADER: boot.json()["session"]["csrf_token"]})

    def post(self):
        def reject_plain(*_a, **_kw):
            raise AssertionError("unexpected legacy HTTP transport")
        no_plain = SimpleNamespace(client=SimpleNamespace(HTTPConnection=reject_plain))
        with patch.object(consumer, "http", no_plain), patch.object(tls, "SSLSocket", self.socket_type):
            return self.client.post(API, headers=self.headers)

    def test_exact_echo_is_required_before_any_body_can_be_released(self):
        good = self.post()
        self.assertEqual((good.status_code, good.headers["cache-control"]), (200, "no-store"))
        data = good.json()
        self.assertIs(data["canonical_authority"], False)
        self.assertEqual(len(data["items"]), 12)
        self.assertFalse({"binding_id", "database_binding"} & data.keys())
        request = bytes(self.attempts[-1].sent)
        self.assertTrue(request.startswith(b"GET /api/internal/workspace/procurement-reference HTTP/1.1\r\n"))
        self.assertEqual(request.count(HEADER.encode()+b": "+self.pin.wire().encode()+b"\r\n"), 1)
        self.assertEqual(request.count(b"Authorization: Bearer "), 1)
        self.assertTrue(self.attempts[-1].closed)
        self.assertGreater(self.attempts[-1].body_reads, 0)
        for echoes in ([], ["2:wrong"], [self.pin.wire()] * 2):
            with self.subTest(echoes=len(echoes)):
                self.echo = echoes
                seen = len(self.attempts)
                denied = self.post()
                self.assertEqual((denied.status_code, denied.json()), (503, {"detail": "REFERENCE_UNAVAILABLE"}))
                self.assertEqual(len(self.attempts), seen+1)
                self.assertEqual(self.attempts[-1].body_reads, 0)
                self.assertTrue(self.attempts[-1].closed)

    def test_unselected_or_partial_standing_cannot_fall_back(self):
        self.selected = replace(self.selected, release="3" * 40)
        denied = self.post()
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(self.attempts, [])
        self.runtime.standing_pin = None
        denied = self.post()
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(self.attempts, [])
        self.runtime.selected_source = None
        denied = self.post()
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(self.attempts, [])
        self.runtime.standing_tls = None
        self.runtime.clock = lambda: consumer.MAX_EXPIRY + timedelta(seconds=1)
        denied = self.post()
        self.assertEqual(denied.status_code, 503)
        self.assertEqual(self.attempts, [])


    def test_unbound_or_wrong_release_tls_pin_stops_before_acquire(self):
        self.runtime.standing_tls = None
        self.assertEqual(self.post().status_code, 503)
        bad_source = replace(self.selected, release="3" * 40)
        self.runtime.standing_tls = replace(
            self.channel, pin=replace(self.channel.pin, source=bad_source),
        )
        self.assertEqual(self.post().status_code, 503)
        self.assertEqual(self.attempts, [])

    def test_wrong_leaf_restart_and_resumption_never_write(self):
        for label, offered, resumed in (
            ("other peer", b"same hostname, other fictional leaf", False),
            ("restarted same peer", b"same release, rotated fictional leaf", False),
            ("resumed", self.current_leaf, True),
        ):
            with self.subTest(label=label):
                self.offered_leaf = offered
                self.session_reused = resumed
                denied = self.post()
                self.assertEqual((denied.status_code, denied.json()), (503, {"detail": "REFERENCE_UNAVAILABLE"}))
                self.assertEqual(self.attempts[-1].sent, b"")
                self.assertEqual(self.attempts[-1].body_reads, 0)
                self.assertTrue(self.attempts[-1].closed)

    def test_reusing_same_connection_cannot_send_again_or_reconnect(self):
        self.assertEqual(self.post().status_code, 200)
        peer = self.attempts[0]
        prior = bytes(peer.sent)
        self.return_existing = peer
        self.assertEqual(self.post().status_code, 503)
        self.assertEqual(len(self.attempts), 1)
        self.assertEqual(bytes(peer.sent), prior)
        self.assertTrue(peer.closed)


if __name__ == "__main__":
    sys.addaudithook(deny_external)
    unittest.main()
