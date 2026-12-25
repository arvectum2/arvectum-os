# AWM paired homepage release handoff (OS reference adapter)

This adapter is the source-only boundary between AWM's paired-release review and the established Arvectum OS authorized release workflow. One deterministic handoff identifies the Beelink renderer, Mac mini reader, and exact prior pair used as the rollback reference. It does not grant authority; the existing release authority must separately authenticate the exact handoff and permit the fixed transition.

## Workflow

1. AWM produces `awm.homepage.paired-release-review/1`, after ordinary component tests and independent review. The OS reference adapter validates the schema and review digest; it rejects partially specified, tampered or extra-scope records. It emits `arvectum.os.awm.homepage-release-handoff/1`, scoped only to the existing public homepage observation version. This is one handoff, not a new admission or an executable command.
2. The existing authorized read-only inventory supplies the active and staged renderer/reader digests. The adapter describes the state. When both staged components match and both active components match the previous pair, it reports `STAGED_AWAIT_EXISTING_RELEASE_DECISION`. Only the existing authenticated release executor is responsible for approving and performing the actual transition. No new target, command, credential, schedule or authority is implied.
3. During a transition, a mixed or unknown active pair stops automatic progress. If a failure is reported, the reference retains the known previous pair for the existing authorized recovery process; an unknown state must be reconciled rather than blindly retried. When the new pair matches, the adapter still reports that real verification is required. No state emits operational GO. Real fresh receipts and panel verification remain with the established chain.

Two machines cannot be atomically switched by a local reference function. The
product transaction and native authorization binding below are separate from
the actual fixed-service deployment and recovery implementation. Do not
substitute this handoff for the running hourly coordinator or change its
trust/admission files by hand.

## Native owner-local authorization binding

Constitution consulted: 1.2.0. Classification: product_contract (bounded AWM
extension; no platform-kernel lifecycle change). RFC-0003, RFC-0004,
RFC-0005 and RFC-0006 v1.0.0 apply. No canonical roadmap or platform grant
changes are made by this source change.

`reference/python/awm_homepage_release_ref/native_provider.py` implements
the public AWM transaction provider boundary from the exact AWM source
revision `c820e6d4a585dad34624e6a8025178f3a801723a`. It reuses stock
P7.04 access and stock P2.04 Governed Execution rather than issuing any new
decision, grant, credential, operation registration or product contract.

- P7.04 re-authenticates the established owner-local human and checks the
  existing exact product release operation/resource grant. A Workspace,
  observation or other product's grant is not a release grant. The binding
  never provisions or expands permissions.
- A trusted current authority source must resolve the actual non-revoked
  owner decision for the complete review/previous/candidate pair, the
  existing grant, the approved contract/workflow and the three fixed
  release operations. The decision reference uses the entire canonical
  OS Version Identity (namespace, value, scope), not a value-only alias.
  A chat statement, hash, textual decision label or read-only decision
  reference projection is never synthesized into an execution approval.
- Dispatch requires the current exact governed execution, the two pinned
  release/command material records, fixed operation, organization/actor and
  all six independent gates. The authorization, organizational authority
  and consequential approval basis references are distinct and bound
  to the resolved current grant and owner decision. Access and approval
  are rechecked before the fixed native service method is called.
- Native service methods are only prepare, switch and rollback, alongside
  authenticated readbacks. The registered service must also revalidate the
  current grant, non-revoked/non-expired decision and exact execution
  atomically at the effect boundary, fence each operation ID, retain the
  old pair, verify both service states, and preserve existing target,
  receipt, history, schedule, TLS and access controls.
- Ordinary status reads do not cancel or dispatch operations. An explicit
  `reconcile_pre_effect` native path can close an unstarted attempt only
  after the service verifies the authentic exact pending journal claim
  and owner-local reconciliation request, proves zero effects and durably fences late dispatch
  of that exact ID. No missing result is treated as denial or cancellation.
  The coordinator's next ordinary reconcile must see the same authentic
  terminal record; ambiguous results remain pending.
- Receipt verification delegates only to the authenticated native first
  naturally scheduled cycle and the panel. The binding does not manufacture
  or reinterpret a receipt; AWM checks fresh matching evidence and retention.

### Product material and trust boundary

The trusted, registered authority integration must resolve the current
canonical review and command material records with these exact product
semantic types and scope, and actual approved Product Contract/Workflow
versions. It must not construct their governance significance from arbitrary
request bytes. Review material binds the review digest and the four component
digests. Command material binds the same review digest, full decision
reference, fixed action, and operation ID matching AWM's transaction.
No service URLs, commands, paths, credential sources or providers are selected
by either material record. The runtime host supplies the pre-registered
authority source, already-authorized fixed service, and authenticated local
access context through trusted composition only.

The owner confirmed independent source acceptance and the simplified paired
release mechanism on 2026-12-25. This source change records that scope but
does not assert an OS-authenticated operation approval, issue an admission
or modify the current production access store.

### Verification and remaining native integration

From `reference/python`:

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p 'test_homepage*.py' -v

Tests use a disposable stock P7.04 access store and stock P2.04 execution
objects, with test-only authority and service bindings. The cross-repository
contract tests use the actual AWM transaction implementation at the exact
source revision specified above (provide its checked-out repository root):

    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="<AWM_ROOT>:$PWD:$PWD/tests" \
      python3 -m unittest discover -s crosschecks -p test_awm_homepage_release_provider.py -v

**Operational HOLD:** the owner-local authorization binding is implemented,
but an actual live current approval/execution source for this exact release
contract and an authenticated fixed native service that can prepare, switch,
rollback and read the true outcomes have not been identified or installed.
The running homepage service only has its observation run/read role.
No new service is registered, no production authority is provisioned,
no observer or reader switched, and no first-cycle receipt or live rollback
is established by these tests. A native host must bind the authorized
service and decision source before deployment. Neither another fixture nor
direct changes to protected control state satisfy that requirement.

## Reference verification

From `reference/python`:

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -p test_homepage_release_handoff.py -v

The fixtures model ready, mixed, failed, restored, unknown, tampered and candidate states. They never execute remote operations. A current staged pair can be classified with read-only inventory without changing it. The digest of the handoff is a binding reference, not a signature or permission.

## One source-bundle preparation command

The source-only packager can reproduce a private review directory from one review JSON and the four explicit source artifacts. The destination must not already exist. It checks every component against the review before creating anything and writes non-executable, owner-only source files plus the manifest. It does not produce a deployment script, authorization ticket, runtime configuration or admission.

From `reference/python` with isolated source copies:

    python3 -B -m arvectum_os_ref.homepage_release_bundle --review /review/PAIR-REVIEW.json --previous-renderer /review/old-renderer.py --previous-reader /review/old-reader.py --candidate-renderer /review/new-renderer.py --candidate-reader /review/new-reader.py --output /review/new-source-bundle

If the version pair is mismatched, the command rejects before writing. If a write fails, an incomplete review directory is not an accepted bundle and is not overwritten. The installed files, service ownership, real receipts and previous working configuration are not modified by this command. It is intentionally not the authorized runtime activator.
