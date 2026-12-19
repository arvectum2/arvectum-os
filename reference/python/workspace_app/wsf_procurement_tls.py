"""One already-authenticated local TLS connection per WSF-07B standing read."""
from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import hmac
import re
from socket import AF_UNIX
from ssl import CERT_REQUIRED, SSLSocket
from threading import Lock
from weakref import WeakSet

from .wsf_manual_context import ManualContextError
from .wsf_procurement_standing import SelectedProcurementSource


# The socket object is transferred to the reader; do not allow shared/pool use.
_seen = WeakSet()
_claim_lock = Lock()
_dns = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?[.])+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


@dataclass(frozen=True, slots=True)
class ProcurementTLSPeerPin:
    """Independent approval of this release/route and current producer instance leaf."""
    source: SelectedProcurementSource
    server_hostname: str
    leaf_sha256: str


@dataclass(frozen=True, slots=True)
class ProcurementTLSReceiver:
    """Reviewed composition only.

    The provider returns an exclusively owned, newly handshaken TLS client over
    a protected local Unix stream. There is no endpoint input and it receives
    no application credential. It owns mTLS trust/issuance, key custody and
    handshake timeout. Every producer instance requires a fresh approved leaf.
    """
    pin: ProcurementTLSPeerPin
    connect_once: Callable[[], SSLSocket]

    def require_pin(self, expected: SelectedProcurementSource) -> None:
        pin = self.pin
        if (type(pin) is not ProcurementTLSPeerPin or
                type(pin.source) is not SelectedProcurementSource or pin.source != expected or
                type(pin.server_hostname) is not str or len(pin.server_hostname) > 253 or
                _dns.fullmatch(pin.server_hostname) is None or
                type(pin.leaf_sha256) is not str or re.fullmatch(r"[a-f0-9]{64}", pin.leaf_sha256) is None or
                not callable(self.connect_once)):
            raise ManualContextError("standing TLS source not selected")

    def borrow_verified(self, expected: SelectedProcurementSource) -> SSLSocket:
        self.require_pin(expected)
        peer = self.connect_once()
        if type(peer) is not SSLSocket:
            raise ManualContextError("standing TLS connection missing")
        with _claim_lock:
            if peer in _seen:
                # The first reader owns this socket; never close or write it here.
                raise ManualContextError("standing TLS connection already used")
            _seen.add(peer)
        try:
            if (peer.family != AF_UNIX or peer.fileno() < 0 or peer.server_side is not False or
                    peer.server_hostname != self.pin.server_hostname or
                    peer.context.verify_mode != CERT_REQUIRED or peer.context.check_hostname is not True or
                    peer.version() != "TLSv1.3" or peer.session_reused is not False):
                raise ManualContextError("standing TLS connection not authenticated")
            der = peer.getpeercert(binary_form=True)
            if (type(der) is not bytes or not der or not
                    hmac.compare_digest(hashlib.sha256(der).hexdigest(), self.pin.leaf_sha256)):
                raise ManualContextError("standing TLS identity mismatch")
            peer.settimeout(5)
            return peer
        except BaseException:
            peer.close()
            raise
