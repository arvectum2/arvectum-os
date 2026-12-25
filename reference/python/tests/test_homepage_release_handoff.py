import copy
import hashlib
import json
import unittest
from arvectum_os_ref.homepage_release_handoff import observe_transition, prepare_handoff


def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def digest(d): return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(',', ':')).encode()).hexdigest()

def fixture():
    old = {'renderer_sha256':sha('old renderer'), 'reader_sha256':sha('old reader')}
    new = {'renderer_sha256':sha('new renderer'), 'reader_sha256':sha('new reader')}
    body = {'schema':'awm.homepage.paired-release-review/1','previous':old,'candidate':new,'rollback_reference':dict(old),
            'mode':'OFFLINE_REVIEW_ONLY','activation':False,'compatibility_verified':False,'authority_verified':False}
    return {**body,'release_review_sha256':digest(body)}


class HomepageHandoffTests(unittest.TestCase):
    def setUp(self):
        self.r = fixture(); self.old = self.r['previous']; self.new = self.r['candidate']
        self.none = {k:None for k in self.old}

    def test_one_reference(self):
        a = prepare_handoff(self.r); self.assertEqual(a, prepare_handoff(self.r))
        self.assertEqual(a['review_sha256'], self.r['release_review_sha256'])
        self.assertEqual(a['roles'], {'beelink':'renderer','mac_mini':'reader'})
        self.assertEqual(a['rollback_reference'], self.old)
        self.assertFalse(a['authority_verified']); self.assertFalse(a['activation'])

    def test_reject_supplied_authority_or_extra_scope(self):
        for edit in ({'activation':True},{'authority_verified':True},{'target':'arbitrary'},{'rollback_reference':self.new}):
            r={**self.r,**edit};body=dict(r);body.pop('release_review_sha256',None);r['release_review_sha256']=digest(body)
            with self.subTest(edit=edit),self.assertRaises(ValueError):prepare_handoff(r)

    def test_tamper(self):
        a = copy.deepcopy(self.r);a['candidate']['renderer_sha256']=sha('different')
        with self.assertRaises(ValueError):prepare_handoff(a)

    def check(self,active,staged,state,failure=False):
        got=observe_transition(self.r,active,staged,failure_reported=failure)
        self.assertEqual(got['state'],state);self.assertFalse(got['operational_go']);self.assertFalse(got['observations_authenticated'])
        self.assertEqual(got['rollback_reference'],self.old)

    def test_prepare_and_one_decision(self):
        self.check(self.old,self.none,'AWAIT_STAGING_OBSERVATIONS')
        self.check(self.old,self.new,'STAGED_AWAIT_EXISTING_RELEASE_DECISION')
        self.check(self.old,self.old,'STOP_STAGING_MISMATCH')

    def test_fixture_transition_and_failure(self):
        # Model only: these hash changes are synthetic observations, not commands.
        self.check(self.old,self.new,'STAGED_AWAIT_EXISTING_RELEASE_DECISION')
        for k in self.old:
            partial=dict(self.old);partial[k]=self.new[k]
            self.check(partial,self.new,'STOP_PARTIAL_TRANSITION')
            self.check(partial,self.new,'RECONCILE_PREVIOUS_PAIR_REQUIRED',True)
            self.check(self.old,self.new,'PREVIOUS_PAIR_MATCHED_AFTER_FAILURE',True)
        self.check(self.new,self.new,'CANDIDATE_PAIR_MATCHED_AWAIT_REAL_VERIFICATION')
        self.check(self.new,self.new,'RECONCILE_PREVIOUS_PAIR_REQUIRED',True)

    def test_unknown_failure_does_not_issue_rollback(self):
        self.check(self.none,self.new,'STOP_UNKNOWN_ACTIVE_VERSION',True)
        self.check({'renderer_sha256':sha('alien'),'reader_sha256':self.old['reader_sha256']},self.new,'STOP_UNKNOWN_ACTIVE_VERSION')

    def test_report_shape(self):
        with self.assertRaises(ValueError):observe_transition(self.r,{},self.new)
        with self.assertRaises(ValueError):observe_transition(self.r,self.old,self.new,failure_reported=1)

if __name__=='__main__':unittest.main()
