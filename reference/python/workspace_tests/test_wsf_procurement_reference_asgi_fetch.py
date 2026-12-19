"""WSF-07B consumer contract: ASGI and real HTTP adapter without sockets."""
import http.client
import io
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from test_workspace_app import settings
import test_wsf_procurement_reference as runtime_fixture
from workspace_app import wsf_procurement_reference as reference
from workspace_app.access import P704AccessResolver
from workspace_app.main import CSRF_HEADER, RELEASE_HEADER, create_app
from workspace_app.release import load_release


HTTP_CONNECTION = http.client.HTTPConnection
ORIGIN = "http://127.0.0.1:8769"
API = "/api/app/v1/procurement-reference"


class MemorySocket:
    """Expose the exact request bytes to the test and return canned HTTP/1.1."""

    def __init__(self, body: bytes):
        self.sent = bytearray()
        self.closed = False
        self.reply = (
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            b"Connection: close\r\nContent-Length: "
            + str(len(body)).encode("ascii")
            + b"\r\n\r\n"
            + body
        )

    def sendall(self, data: bytes) -> None:
        self.sent.extend(data)

    def makefile(self, mode: str, *_args, **_kwargs):
        if mode != "rb":
            raise AssertionError("unexpected memory stream mode")
        return io.BytesIO(self.reply)

    def close(self) -> None:
        self.closed = True


def deny_external(event, _args):
    if event in {"socket.connect", "socket.bind", "socket.sendto", "socket.getaddrinfo"}:
        raise AssertionError("test attempted real socket I/O")


class ProcurementASGIFetchTests(unittest.TestCase):
    def _run_case(self, *, wrong_release: bool) -> bytes:
        fixture = runtime_fixture.ProcurementReferenceTests(
            "test_real_independent_permission_and_no_state_write"
        )
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        # These are invented bytes. A mismatched policy must reject the identical
        # JSONResponse body, not a changed upstream response.
        body = JSONResponse(fixture.result).body
        if wrong_release:
            fixture.policy["source_release"] = "d" * 40
        fixture.admit()
        case = self
        opened = []

        class MemoryConnection(HTTP_CONNECTION):
            def __init__(self, host, port, *, timeout):
                case.assertEqual((host, port, timeout), ("127.0.0.1", 8001, 5))
                super().__init__(host, port, timeout=timeout)
                self.memory = MemorySocket(body)
                opened.append(self.memory)

            def connect(self):
                self.sock = self.memory

        no_network = SimpleNamespace(client=SimpleNamespace(HTTPConnection=MemoryConnection))
        app = create_app(
            settings(fixture.root),
            access_resolver=P704AccessResolver(fixture.root),
            procurement_reference=fixture.runtime,
        )
        client = TestClient(app, base_url=ORIGIN, client=("127.0.0.1", 50000))
        self.addCleanup(client.close)
        headers = {"Origin": ORIGIN, RELEASE_HEADER: load_release().release_id}
        with patch.object(reference, "http", no_network):
            boot = client.post("/api/app/v1/session/bootstrap", headers=headers)
            self.assertEqual(boot.status_code, 200)
            self.assertEqual(opened, [])
            signed = {**headers, CSRF_HEADER: boot.json()["session"]["csrf_token"]}
            response = client.post(API, headers=signed)
        self.assertEqual(len(opened), 1)
        wire = opened[0]
        request, separator, data = bytes(wire.sent).partition(b"\r\n\r\n")
        self.assertEqual((separator, data), (b"\r\n\r\n", b""))
        first, *raw_headers = request.split(b"\r\n")
        self.assertEqual(first, b"GET /api/internal/workspace/procurement-reference HTTP/1.1")
        headers_out = {k.lower(): val.strip() for k, val in
                       (line.split(b":", 1) for line in raw_headers)}
        self.assertEqual(headers_out[b"accept"], b"application/json")
        self.assertEqual(headers_out[b"authorization"], ("Bearer " + fixture.token).encode())
        self.assertNotIn(b"cookie", headers_out)
        self.assertTrue(wire.closed)
        if wrong_release:
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "REFERENCE_UNAVAILABLE"})
            print("synthetic wrong expected release: 503, no payload, one in-memory GET")
        else:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "no-store")
            result = response.json()
            self.assertEqual(result["project_id"], fixture.project)
            self.assertEqual([entry["deal_id"] for entry in result["items"]], ["DL-fixture"])
            self.assertIs(result["canonical_authority"], False)
            self.assertFalse({"binding_id", "database_binding"} & result.keys())
            print("synthetic valid release: 200, no-store, non-authoritative, one in-memory GET")
        return body

    def test_two_cases_use_identical_source_bytes(self):
        positive = self._run_case(wrong_release=False)
        denied = self._run_case(wrong_release=True)
        self.assertEqual(denied, positive)


if __name__ == "__main__":
    sys.addaudithook(deny_external)
    unittest.main()
