"""Finite WSF-07B at the real Workspace ASGI entry; synthetic data only."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
import p7_04_persistent_access as p704
import test_wsf_procurement_reference as historic_fixture
from test_workspace_app import settings
from test_wsf_procurement_reference_asgi_fetch import MemorySocket
from workspace_app import wsf_procurement_finite as finite
from workspace_app import wsf_procurement_reference as receiver
from workspace_app import wsf_procurement_reference_routes as routes
from workspace_app import wsf_procurement_tls as tls
from workspace_app.access import P704AccessResolver
from workspace_app.main import CSRF_HEADER, RELEASE_HEADER, create_app
from workspace_app.release import load_release
from workspace_app.wsf_manual_context import _json
from workspace_app.wsf_procurement_standing import HEADER, ProcurementStandingPin, SelectedProcurementSource
from wsf_manual_operator import write_new


ORIGIN = "http://127.0.0.1:8769"
API = "/api/app/v1/procurement-reference"


class FiniteProcurementTests(unittest.TestCase):
    def setUp(self):
        old = historic_fixture.ProcurementReferenceTests("test_real_independent_permission_and_no_state_write")
        self.addCleanup(old.doCleanups)
        old.setUp()
        self.old = old
        old.policy["deal_ids"] = ["DL-fixture", "DL-synthetic-other-eligible"]
        old.admit()
        self.start = datetime(2027, 1, 2, tzinfo=timezone.utc)
        self.end = self.start + timedelta(hours=1)
        self.now = self.start + timedelta(minutes=30)
        self.review_due = self.end + timedelta(minutes=5)
        self.token = "7" * 64
        p704.revoke_grant(old.root, old.grant)
        self.new_grant = p704.grant_access(
            old.root, old.a.actor, operation=receiver.OPERATION, resource=receiver.RESOURCE, access_paths=("local",),
        )
        write_new(old.root / "secrets" / "procurement-reference-finite.secret", self.token.encode("ascii"))
        self.policy = dict(
            old.policy, schema=finite.SCHEMA, draft_blob="d" * 40, source_release="e" * 40,
            grant_id=self.new_grant, deal_ids=["DL-fixture"], admission_mode=finite.MODE,
            starts_at=self.start.isoformat(), expires_at=self.end.isoformat(),
            source_credential_sha256=receiver.sha(self.token.encode("ascii")),
        )
        self.leaf = b"fictional selected finite source leaf"
        self.offered = self.leaf
        self.attempts = []
        self.on_peer = lambda: None
        self.on_body = lambda: None
        self.override_echo = None
        self.source = dict(old.result, source_release=self.policy["source_release"], observed_at=self.now.isoformat(),
                           items=[dict(old.result["items"][0], updated_at=self.now.isoformat())])
        self.channel_calls = 0
        test = self

        class WatchedSocket(MemorySocket):
            family = tls.AF_UNIX
            server_side = False
            server_hostname = "tender-finite-fixture.invalid"
            context = SimpleNamespace(verify_mode=tls.CERT_REQUIRED, check_hostname=True)
            session_reused = False

            def fileno(self):
                return -1 if self.closed else 17

            def version(self):
                return "TLSv1.3"

            def getpeercert(self, *, binary_form):
                test.assertIs(binary_form, True)
                self.pin_checked = True
                test.on_peer()
                return test.offered

            def settimeout(self, seconds):
                test.assertEqual(seconds, 5)

            def sendall(self, value):
                test.assertIs(self.pin_checked, True)
                super().sendall(value)

            def makefile(self, mode, *_args, **_kwargs):
                peer = self

                class CountBody(io.BytesIO):
                    def read(self, *a, **kw):
                        peer.body_reads += 1
                        test.on_body()
                        return super().read(*a, **kw)

                return CountBody(self.reply)

        self.socket_type = WatchedSocket
        self.install()
        self.runtime = receiver.RuntimeProcurementReference(
            old.root, clock=lambda: self.now, finite_selection=self.choice,
        )
        # Synthetic input for a separately approved current manual review window;
        # the actual P7.04 operation and project store are real isolated fixtures.
        self.runtime.manual.review_signal = lambda _a: {"due_at": self.review_due.isoformat()}
        app = create_app(settings(old.root), access_resolver=P704AccessResolver(old.root),
                         procurement_reference=self.runtime)
        self.client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000))
        self.addCleanup(self.client.close)
        headers = {"Origin": ORIGIN, RELEASE_HEADER: load_release().release_id}
        boot = self.client.post("/api/app/v1/session/bootstrap", headers=headers)
        self.assertEqual(boot.status_code, 200)
        self.headers = dict(headers, **{CSRF_HEADER: boot.json()["session"]["csrf_token"]})

    def acquire(self):
        self.channel_calls += 1
        body = JSONResponse(self.source).body
        peer = self.socket_type(body)
        peer.pin_checked = False
        peer.body_reads = 0
        echoes = [self.pin.wire()] if self.override_echo is None else self.override_echo
        head, tail = peer.reply.split(b"\r\n\r\n", 1)
        echo_bytes = b"".join(b"\r\n" + HEADER.encode() + b": " + echo.encode() for echo in echoes)
        peer.reply = head + echo_bytes + b"\r\n\r\n" + tail
        self.attempts.append(peer)
        return peer

    def install(self, changes=None, receipt_changes=None):
        p = dict(self.policy, **(changes or {}))
        raw = _json(p)
        pin = ProcurementStandingPin(
            contract_blob=p["draft_blob"], decision="FIXTURE-ONE-RECORD-DECISION",
            policy_sha256=receiver.sha(raw), producer_release=p["source_release"],
            producer_contract_blob="f" * 40, producer_policy_sha256="1" * 64, receipt_sha256="",
            legacy_policy_sha256=receiver.sha(_json(self.old.policy)), legacy_manifest_sha256="2" * 64,
        )
        receipt = dict(
            schema=finite.RECEIPT, decision=pin.decision, producer_release=pin.producer_release,
            producer_contract_blob=pin.producer_contract_blob, producer_policy_sha256=pin.producer_policy_sha256,
            consumer_policy_sha256=pin.policy_sha256, legacy_manifest_sha256=pin.legacy_manifest_sha256,
            admitted_count=1, admission_mode=finite.MODE, starts_at=p["starts_at"], expires_at=p["expires_at"],
        )
        receipt.update(receipt_changes or {})
        raw_receipt = _json(receipt)
        self.pin = replace(pin, receipt_sha256=receiver.sha(raw_receipt))
        for name,data in (("procurement-reference-finite-policy.json", raw),
                          ("procurement-reference-finite-receipt.json", raw_receipt)):
            path = self.old.root / "config" / name
            path.unlink(missing_ok=True)
            write_new(path, data)
        self.selected = SelectedProcurementSource(pin.producer_release, pin.producer_contract_blob,
                                                   pin.producer_policy_sha256, receiver.SOURCE_PATH)
        channel = tls.ProcurementTLSReceiver(
            tls.ProcurementTLSPeerPin(self.selected, self.socket_type.server_hostname, receiver.sha(self.leaf)),
            self.acquire,
        )
        self.choice = finite.ProcurementFiniteSelection(self.pin, lambda: self.selected, channel)
        if hasattr(self, "runtime"):
            self.runtime.finite_selection = self.choice

    def post(self):
        def no_legacy(*_args, **_kwargs):
            raise AssertionError("finite mode tried legacy transport")
        with patch.object(receiver, "http", SimpleNamespace(client=SimpleNamespace(HTTPConnection=no_legacy))), \
                patch.object(tls, "SSLSocket", self.socket_type):
            return self.client.post(API, headers=self.headers)

    def denied(self):
        response = self.post()
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json(), {"detail": "REFERENCE_UNAVAILABLE"})
        self.assertNotIn("DL-fixture", response.text)

    def test_asgi_one_record_and_exact_wire_after_identity(self):
        with patch.object(receiver.p704, "authorize_from_credential_file",
                          wraps=receiver.p704.authorize_from_credential_file) as grant:
            result = self.post()
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.headers["cache-control"], "no-store")
        payload = result.json()
        self.assertEqual(payload["schema"], "arvectum.workspace.internal-procurement-reference/1")
        self.assertIs(payload["canonical_authority"], False)
        self.assertEqual(payload["project_id"], self.old.project)
        self.assertEqual([row["deal_id"] for row in payload["items"]], ["DL-fixture"])
        for private in ("binding_id", "database_binding", "source_credential_sha256", "grant_id", "admission_mode"):
            self.assertNotIn(private, payload)
        self.assertEqual(self.channel_calls, 1)
        procurement_calls = [call for call in grant.call_args_list
                             if call.kwargs["operation"] == receiver.OPERATION]
        self.assertEqual(len(procurement_calls), 5)
        for call in procurement_calls:
            self.assertEqual((call.kwargs["resource"], call.kwargs["access_path"]), (receiver.RESOURCE, "local"))
        peer = self.attempts[0]
        self.assertTrue(peer.pin_checked and peer.closed)
        request = bytes(peer.sent)
        self.assertIn(("Authorization: Bearer " + self.token + "\r\n").encode(), request)
        self.assertIn((HEADER + ": " + self.pin.wire() + "\r\n").encode(), request)

    def test_pre_request_policy_and_receipt_fail_closed_with_matching_byte_pins(self):
        for changes, receipt in (
            ({"deal_ids": ["DL-fixture", "DL-synthetic-other-eligible"]}, None),
            ({"deal_ids": ["DL-not-admitted"]}, None),
            ({"database_binding": "0"*64}, None),
            ({"project_id": "PRJ-" + "0"*32}, None),
            ({"grant_id": self.old.grant}, None),
            ({"source_credential_sha256": self.old.policy["source_credential_sha256"]}, None),
            ({"expires_at": (self.end + timedelta(seconds=1)).isoformat()}, None),
            ({"expires_at": "2027-01-02T02:00:00+01:00"}, None),
            ({"starts_at": self.end.isoformat()}, None),
            ({}, {"admitted_count": True}),
            ({}, {"excluded_count": 9}),
            ({}, {"expires_at": self.start.isoformat()}),
            ({}, {"legacy_manifest_sha256": "0"*64}),
        ):
            with self.subTest(changes=changes, receipt=receipt):
                self.install(changes, receipt)
                self.denied()
        self.assertEqual(self.channel_calls, 0)

    def test_missing_or_mixed_selection_and_expiry_never_open_channel(self):
        self.runtime.finite_selection = None
        self.denied()
        self.runtime.finite_selection = self.choice
        self.runtime.standing_pin = self.pin
        with patch.object(self.runtime, "_gate", side_effect=AssertionError("fallback")):
            self.denied()
        self.runtime.standing_pin = None
        self.now = self.end
        self.denied()
        self.assertEqual(self.channel_calls, 0)

    def test_revoke_after_peer_authentication_before_send_leaks_no_credential(self):
        self.on_peer = lambda: p704.revoke_grant(self.old.root, self.new_grant)
        self.denied()
        peer = self.attempts[0]
        self.assertTrue(peer.pin_checked and peer.closed)
        self.assertFalse(peer.sent)
        self.assertEqual(peer.body_reads, 0)

    def test_expiry_during_response_denies_projection(self):
        def expire():
            self.now = self.end
        self.on_body = expire
        self.denied()
        self.assertEqual(self.channel_calls, 1)
        self.assertTrue(self.attempts[0].sent)
        self.assertGreater(self.attempts[0].body_reads, 0)
        self.denied()
        self.assertEqual(self.channel_calls, 1)

    def test_revoke_during_response_denies_projection(self):
        self.on_body = lambda: p704.revoke_grant(self.old.root, self.new_grant)
        self.denied()
        self.assertEqual(self.channel_calls, 1)
        self.assertGreater(self.attempts[0].body_reads, 0)
        self.denied()
        self.assertEqual(self.channel_calls, 1)

    def test_wrong_peer_and_non_singleton_echo_do_not_open_body(self):
        self.offered = b"wrong fictional producer leaf"
        self.denied()
        self.assertFalse(self.attempts[-1].sent)
        self.offered = self.leaf
        for echoes in ([], ["2:wrong"], [self.pin.wire(), self.pin.wire()]):
            self.override_echo = echoes
            self.denied()
            self.assertEqual(self.attempts[-1].body_reads, 0)

    def test_extra_or_different_returned_record_cannot_extend_policy(self):
        single = self.source["items"][0]
        extra = dict(single, deal_id="DL-synthetic-other-eligible")
        for items in ([extra], [single, extra]):
            with self.subTest(size=len(items)):
                self.source = dict(self.source, items=items)
                self.denied()

    def test_parent_deadline_must_cover_entire_finite_window(self):
        self.review_due = self.end - timedelta(microseconds=1)
        self.denied()
        self.assertEqual(self.channel_calls, 0)

    def _deny_after_preparing_value(self, stage, transition):
        transitions = []

        def change(payload):
            self.assertEqual([r["deal_id"] for r in payload["items"]], ["DL-fixture"])
            transitions.append(stage)
            if transition == "revoke":
                p704.revoke_grant(self.old.root, self.new_grant)
            else:
                self.now = self.end

        if stage == "parse":
            real = receiver.validate_source

            def mark(*args, **kwargs):
                payload = real(*args, **kwargs)
                change(payload)
                return payload

            affected, name = receiver, "validate_source"
        else:
            real = routes._FiniteProcurementJSONResponse.render

            def mark(response, payload):
                serialized = real(response, payload)
                self.assertIs(type(serialized), bytes)
                change(payload)
                return serialized

            affected, name = routes._FiniteProcurementJSONResponse, "render"

        with patch.object(affected, name, mark):
            self.denied()
        self.assertEqual(transitions, [stage])
        self.assertEqual(self.channel_calls, 1)
        self.assertTrue(self.attempts[0].closed)
        self.assertGreater(self.attempts[0].body_reads, 0)

    def test_revoke_inside_actual_validation_denies_before_response(self):
        self._deny_after_preparing_value("parse", "revoke")

    def test_expire_inside_actual_validation_denies_before_response(self):
        self._deny_after_preparing_value("parse", "expire")

    def test_revoke_after_serialized_json_denies_before_asgi_send(self):
        self._deny_after_preparing_value("serialization", "revoke")

    def test_expire_after_serialized_json_denies_before_asgi_send(self):
        self._deny_after_preparing_value("serialization", "expire")
