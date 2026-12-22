"""SF-056: native fixture process exit/restart; no production resume or dispatch."""
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from arvectum_os_ref.serial_task_checkpoint import (
    CheckpointNextAction, CheckpointReference, prepare_reference_checkpoint, verify_reference_checkpoint,
)
from arvectum_os_ref.serial_task_claim import (
    CLAIM_NAME, HeldReferenceClaimScope, ReferenceClaimState, claim_reference_task,
)
from arvectum_os_ref.serial_task_reference import project_serial_task
from arvectum_os_ref.serial_task_selection import SerialSelection, SerialSelectionState
from test_script_first_serial_task import fictional_task_record


_CHECKPOINT = "fictional-checkpoint.json"


class FictionalBudgetExhausted(Exception):
    """Injected budget stop, not actual host/resource throttling."""


def _scope(root):
    if not root.is_absolute() or root.resolve() != root or not root.name.startswith("script-first-claim-fixture."):
        raise ValueError("only the exact disposable test fixture is supported")
    info = root.stat()
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("private fixture required")
    task = fictional_task_record("restart-reference")
    return task, HeldReferenceClaimScope(
        root=root, device=info.st_dev, inode=info.st_ino, organization=task.organization,
        selected_task=project_serial_task(task).task,
    )


def _read(root, name, cap):
    if name not in (CLAIM_NAME, _CHECKPOINT):
        raise ValueError("only fixed test leaves may be read")
    fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        mode = os.fstat(fd)
        if (
            not stat.S_ISREG(mode.st_mode) or stat.S_IMODE(mode.st_mode) != 0o600
            or mode.st_uid != os.getuid() or mode.st_nlink != 1 or not 1 <= mode.st_size <= cap
        ):
            raise ValueError("invalid fixture leaf")
        return os.read(fd, cap + 1)
    finally:
        os.close(fd)


def _author(root, situation):
    task, held = _scope(root)
    attempt = claim_reference_task(
        SerialSelection(SerialSelectionState.NEXT, "fictional-test", held.selected_task), held=held,
    )
    if attempt.state is not ReferenceClaimState.CLAIMED:
        raise RuntimeError("reference attempt was not independently held")
    code, blocker, action = 0, None, CheckpointNextAction.VERIFY_EVIDENCE
    try:
        if situation == "transient":
            raise TimeoutError("simulated temporary fixture dependency")
        if situation == "budget":
            raise FictionalBudgetExhausted("simulated fixture resource limit")
        if situation != "session-end":
            raise ValueError("unknown test situation")
    except (TimeoutError, FictionalBudgetExhausted) as exc:
        code = 75 if isinstance(exc, TimeoutError) else 76
        blocker, action = str(exc), CheckpointNextAction.AWAIT_REVIEW
    packet = prepare_reference_checkpoint(
        view=project_serial_task(task), independently_held_task=held.selected_task,
        claim_marker=_read(root, CLAIM_NAME, 4096), independently_held_claim_sha=attempt.marker_sha256,
        next_action=action, blocker=blocker,
    )
    fd = os.open(root / _CHECKPOINT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    try:
        if os.write(fd, packet.body) != len(packet.body):
            raise RuntimeError("partial fixture checkpoint")
        os.fsync(fd)
    finally:
        os.close(fd)
    return code, {"pid": os.getpid(), "generation": packet.reference.generation,
                  "packet_sha": packet.reference.sha256, "claim_sha": attempt.marker_sha256}


def _resume(root, held_receipt):
    task, held = _scope(root)
    try:
        if type(held_receipt) is not dict or set(held_receipt) != {"pid", "generation", "packet_sha", "claim_sha"}:
            raise ValueError("held fixture receipt missing")
        packet = verify_reference_checkpoint(
            _read(root, _CHECKPOINT, 8192), view=project_serial_task(task),
            independently_held_reference=CheckpointReference(
                held.selected_task, held_receipt["generation"], held_receipt["packet_sha"],
            ),
            claim_marker=_read(root, CLAIM_NAME, 4096), independently_held_claim_sha=held_receipt["claim_sha"],
        )
    except (OSError, ValueError):
        return 2, {"pid": os.getpid(), "status": "HOLD", "next_action": None}
    shape = json.loads(packet.body)
    return 0, {"pid": os.getpid(), "status": "VERIFIED_RECORD_ONLY", "next_action": shape["next_action"],
               "blocker": shape["blocker"], "packet_sha": packet.reference.sha256}


def _worker(mode, root, situation):
    if mode == "author":
        code, receipt = _author(Path(root), situation)
    elif mode == "resume":
        def read_only(event, args):
            if (
                (event == "open" and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
                or event in {"os.remove", "os.rename", "os.mkdir", "os.rmdir", "os.chmod", "os.link",
                             "os.symlink", "os.truncate", "os.system", "os.fork", "subprocess.Popen"}
                or event.startswith("socket.")
            ):
                raise AssertionError("resume fixture attempted an effect")
        sys.addaudithook(read_only)
        code, receipt = _resume(Path(root), json.load(sys.stdin))
    else:
        raise SystemExit(2)
    print(json.dumps(receipt, sort_keys=True), flush=True)
    raise SystemExit(code)


class SerialFreshProcessRestartTests(unittest.TestCase):
    @staticmethod
    def run_native(mode, root, situation, held=None):
        source = (
            "import sys;sys.path.insert(0,'tests');"
            "from test_script_first_serial_restart import _worker;_worker(*sys.argv[1:])"
        )
        flags = ["-O"] if sys.flags.optimize else []
        result = subprocess.run(
            [sys.executable, "-B", "-E", "-s", *flags, "-c", source, mode, str(root), situation],
            input=json.dumps(held), capture_output=True, text=True, timeout=8, check=False,
        )
        if result.stderr:
            raise AssertionError(result.stderr)
        return result.returncode, json.loads(result.stdout)

    def test_fresh_process_preserves_session_end_transient_and_budget_checkpoint(self):
        for situation, exit_code, next_action in (
            ("session-end", 0, "VERIFY_EVIDENCE"),
            ("transient", 75, "AWAIT_REVIEW"),
            ("budget", 76, "AWAIT_REVIEW"),
        ):
            with self.subTest(situation=situation), TemporaryDirectory(prefix="script-first-claim-fixture.") as temp:
                root = Path(temp).resolve()
                code, held = self.run_native("author", root, situation)
                self.assertEqual(code, exit_code)
                checkpoint, marker = _read(root, _CHECKPOINT, 8192), _read(root, CLAIM_NAME, 4096)
                self.assertEqual(sha256(checkpoint).hexdigest(), held["packet_sha"])
                self.assertEqual(sha256(marker).hexdigest(), held["claim_sha"])
                code, result = self.run_native("resume", root, situation, held=held)
                self.assertEqual((code, result["status"], result["next_action"]), (0, "VERIFIED_RECORD_ONLY", next_action))
                self.assertNotEqual(result["pid"], held["pid"])
                self.assertEqual(result["packet_sha"], held["packet_sha"])
                self.assertEqual(bool(result["blocker"]), bool(exit_code))
                _, claim_scope = _scope(root)
                duplicate = claim_reference_task(
                    SerialSelection(SerialSelectionState.NEXT, "fixture-duplicate", claim_scope.selected_task),
                    held=claim_scope,
                )
                self.assertEqual(duplicate.state, ReferenceClaimState.BUSY)
                self.assertEqual((_read(root, _CHECKPOINT, 8192), _read(root, CLAIM_NAME, 4096)), (checkpoint, marker))

    def test_corrupted_packet_absent_marker_or_lost_receipt_cannot_fallback(self):
        for damage in ("packet", "marker", "lost-receipt"):
            with self.subTest(damage=damage), TemporaryDirectory(prefix="script-first-claim-fixture.") as temp:
                root = Path(temp).resolve()
                code, held = self.run_native("author", root, "session-end")
                self.assertEqual(code, 0)
                if damage == "packet":
                    (root / _CHECKPOINT).write_bytes(b"partial-fixture-packet")
                elif damage == "marker":
                    (root / CLAIM_NAME).unlink()
                else:
                    held = None
                surviving = {p.name: p.read_bytes() for p in root.iterdir()}
                code, result = self.run_native("resume", root, damage, held=held)
                self.assertEqual((code, result["status"], result["next_action"]), (2, "HOLD", None))
                self.assertEqual({p.name: p.read_bytes() for p in root.iterdir()}, surviving)
