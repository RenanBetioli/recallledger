import unittest
import tempfile
from pathlib import Path
from recallledger import Ledger

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.store = Ledger(':memory:')

    def tearDown(self):
        self.store.close()

    def test_stale_proposal_id_cannot_commit_a_later_proposal(self):
        first = self.store.propose('alice', 'drink', 'tea')
        self.store.commit('alice', first)
        later = self.store.propose('alice', 'drink', 'coffee')
        self.assertNotEqual(first, later)
        with self.assertRaises(ValueError):
            self.store.commit('alice', first)
        self.assertEqual(self.store.commit('alice', later), 'updated')

    def test_recency_breaks_equal_relevance_ties(self):
        for key in ('first', 'other'):
            self.store.commit('alice', self.store.propose('alice', key, 'orchid'))
        self.assertEqual([r['key'] for r in self.store.search('alice', 'orchid')], ['other', 'first'])

    def test_search_treats_fts_operators_as_text(self):
        self.store.commit('alice', self.store.propose('alice', 'topic', 'orchid'))
        result = self.store.search('alice', '"orchid" OR *')
        self.assertEqual(result[0]['key'], 'topic')

    def test_persistence_and_updated_search_index(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / 'data.sqlite')
            store = Ledger(path)
            store.commit('alice', store.propose('alice', 'location', 'Lisbon'))
            store.commit('alice', store.propose('alice', 'location', 'Oslo'))
            store.close()
            store = Ledger(path)
            try:
                self.assertEqual(store.search('alice', 'Lisbon'), [])
                self.assertEqual(store.search('alice', 'Oslo')[0]['value'], 'Oslo')
                self.assertEqual(len(store.export('alice')['revisions']), 2)
            finally:
                store.close()

    def test_validation_rejects_invalid_inputs(self):
        for args in [('', 'k', 'v'), ('x', '', 'v'), ('x', 'k', ''), (42, 'k', 'v'), ('x', 'k', 'v' * 4097)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.store.propose(*args)
        for value in ('2020-01-01', 'invalid'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.propose('x', 'k', 'v', expires_at=value)
        with self.assertRaises(ValueError):
            self.store.search('x', 123)
        with self.assertRaises(ValueError):
            self.store.commit('x', True)

    def test_rejects_surrogates_in_all_text_inputs(self):
        bad = 'x\ud800y'
        calls = [
            lambda: self.store.propose(bad, 'k', 'v'),
            lambda: self.store.propose('x', bad, 'v'),
            lambda: self.store.propose('x', 'k', bad),
            lambda: self.store.propose('x', 'k', 'v', expires_at=bad),
            lambda: self.store.commit(bad, 1),
            lambda: self.store.active(bad),
            lambda: self.store.search(bad, 'q'),
            lambda: self.store.search('x', bad),
            lambda: self.store.forget(bad, 'k'),
            lambda: self.store.forget('x', bad),
            lambda: self.store.export(bad),
        ]
        for i, call in enumerate(calls):
            with self.subTest(call=i):
                with self.assertRaises(ValueError) as caught:
                    call()
                self.assertIs(type(caught.exception), ValueError)
        self.assertEqual(self.store.export('x')['proposals'], [])
        self.assertEqual(self.store.commit('é', self.store.propose('é', '鍵', '😀')), 'added')

    def test_expiry_rejects_utc_conversion_outside_datetime_range(self):
        for value in ('0001-01-01T00:00:00+14:00', '9999-12-31T23:59:59-14:00'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.propose('x', 'k', 'v', expires_at=value)
        self.assertEqual(self.store.export('x')['proposals'], [])
        self.store.propose('x', 'k', 'v', expires_at='0001-01-01T14:00:00+14:00')
        self.assertEqual(self.store.export('x')['proposals'][0]['expires_at'], '0001-01-01T00:00:00+00:00')

    def test_cannot_commit_other_scope_proposal(self):
        ident = self.store.propose('alice', 'location', 'Oslo')
        with self.assertRaises(ValueError):
            self.store.commit('bob', ident)
        self.assertEqual(self.store.active('bob'), [])
        self.assertEqual(self.store.commit('alice', ident), 'added')

    def test_forget_removes_proposals_revisions_events_and_index_only_in_scope(self):
        for scope in ('alice', 'bob'):
            self.store.commit(scope, self.store.propose(scope, 'city', 'Lisbon'))
            self.store.commit(scope, self.store.propose(scope, 'city', 'Oslo'))
            self.store.propose(scope, 'city', 'Rome')
        self.assertFalse(self.store.forget('charlie', 'city'))
        self.assertTrue(self.store.forget('alice', 'city'))
        exported = self.store.export('alice')
        for collection in ('active', 'revisions', 'events', 'proposals'):
            self.assertEqual(exported[collection], [])
        self.assertEqual(self.store.search('alice', 'Lisbon Oslo Rome'), [])
        self.assertEqual(self.store.search('bob', 'Oslo')[0]['value'], 'Oslo')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM fact_search').fetchone()[0], 1)

    def test_expiry_and_search_relevance(self):
        self.store.commit('alice', self.store.propose('alice', 'meal', 'spicy noodles', expires_at='2020-01-01T00:00:00Z'))
        self.store.commit('alice', self.store.propose('alice', 'hobby', 'noodles cooking'))
        self.store.commit('bob', self.store.propose('bob', 'meal', 'noodles'))
        self.assertEqual([r['key'] for r in self.store.search('alice', 'noodles')], ['hobby'])
        self.assertEqual([r['key'] for r in self.store.active('alice')], ['hobby'])

    def test_update_and_duplicate_keep_revisions(self):
        self.assertEqual(self.store.commit('alice', self.store.propose('alice', 'drink', 'tea')), 'added')
        self.assertEqual(self.store.commit('alice', self.store.propose('alice', 'drink', 'tea')), 'skipped')
        self.assertEqual(self.store.commit('alice', self.store.propose('alice', 'drink', 'coffee')), 'updated')
        exported = self.store.export('alice')
        self.assertEqual([r['value'] for r in exported['revisions']], ['tea', 'coffee'])
        self.assertEqual(exported['active'][0]['value'], 'coffee')

    def test_propose_and_commit_fact(self):
        proposal = self.store.propose('alice', 'location', 'Lisbon')
        self.assertEqual(self.store.commit('alice', proposal), 'added')
        self.assertEqual(self.store.active('alice')[0]['value'], 'Lisbon')
