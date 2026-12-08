# RecallLedger

**A small local memory lifecycle for applications that must explain what changed.** Propose a fact, explicitly commit it, inspect its revisions, retrieve current evidence, and forget it. SQLite and Python's standard library; no model, account, network service, or external dependency.

An assistant builder or small product team could use this as a starting point when stale preferences need traceability and a removal path. The value is explicit lifecycle control, not a claim of verified business savings or production readiness.

[Português (Brasil)](README.pt-BR.md)

```text
trusted local caller -> propose -> explicit commit -> current facts -> FTS5 search
                               |                 -> revisions + events -> export
                               +-- forget ------> delete logical records and FTS entries
```

## Quickstart

Requires Python 3.13 and SQLite built with FTS5. Run in this directory. The first argument to `Ledger` is **trusted application configuration**, not request input: never forward an untrusted path to it. Pick a private writable directory and restrict OS permissions. This example writes `demo.sqlite3` in the current directory; it contains synthetic data.

```bash
python3.13 - <<'PY'
from recallledger import Ledger
s = Ledger('demo.sqlite3')
print(s.commit('demo', s.propose('demo', 'city', 'Lisbon')))
print('before:', s.active('demo')[0]['value'])
print(s.commit('demo', s.propose('demo', 'city', 'Lisbon')))
print(s.commit('demo', s.propose('demo', 'city', 'Oslo')))
print('after:', s.active('demo')[0]['value'])
print('revisions:', [r['value'] for r in s.export('demo')['revisions']])
print('forgot:', s.forget('demo', 'city'))
print('search after:', s.search('demo', 'Oslo'))
s.close()
PY
python3.13 -m unittest discover -s tests -v
python3.13 evaluation.py
```

Observed in a disposable sandbox: `added`, before `Lisbon`, `skipped`, `updated`, after `Oslo`, revisions `['Lisbon', 'Oslo']`, forgot `True`, search after `[]`. Delete the synthetic demo database when done.

## Callable local API

- `Ledger(database: str)` opens/creates the **trusted-configured** SQLite database. Use `:memory:` for an ephemeral ledger. Call `close()` when finished.
- `propose(scope, key, value, expires_at=None) -> int` records an uncommitted candidate. A timezone-aware ISO 8601 timestamp (e.g. `2030-01-01T00:00:00Z`) is optional; it is normalized to UTC. Proposals do not appear in current retrieval.
- `commit(scope, proposal_id) -> 'added' | 'updated' | 'skipped'` applies the proposal to the exact scope/key and consumes it. An exact value and expiry match is skipped; a changed value or expiry replaces the current fact and appends a timestamped revision. The caller resolves contradictions by choosing a key and explicitly committing; this is not automatic contradiction detection.
- `active(scope)` returns unexpired facts. `search(scope, query)` uses FTS5 BM25 relevance, then newest update and ID to break ties, with at most 20 results. Query terms are treated as terms, not raw FTS syntax. Relevance uses corpus-wide FTS statistics, even though returned rows are scope-filtered.
- `export(scope)` returns current unexpired `active`, plus all retained `revisions`, `events`, and pending `proposals` in that scope. Expired values remain in revisions until forgotten. Returned Python objects are not automatically written to a file.
- `forget(scope, key) -> bool` removes that exact scope/key from current facts, pending proposals, revisions and events; the trigger removes the associated searchable FTS row. It does not retain a forget event because that would preserve the key.

Scope/key/value/query are nonempty UTF-8-encodable strings limited to 128/256/4096/512 characters respectively, with no NUL. Proposal IDs are positive integers; malformed input raises `ValueError`, including timestamps whose UTC conversion is outside Python's datetime range. Expiry is evaluated against the local system UTC clock; expiry hides facts, it does not delete them. Identical facts are duplicates only within the same exact scope/key; no semantic normalization or automatic extraction occurs.

## Evaluation and verification

`evaluation.py` executes eight manually labelled synthetic queries over eight synthetic facts and prints each expected and observed top result. The observed run was **7/8 top-1**; `railway` failed to retrieve `train`. This tiny in-sample lexical exercise is reproducible but is not a representative benchmark, semantic evaluation, latency result, or guarantee. The 13-test suite covers changed/contradictory values, duplicate skipping, expiry, scope-filtered reads and deletes, index updates, forgotten records, persistence, query syntax and invalid input. See the test command above for the current count.

## Boundaries and limitations

- **Scopes are labels, not authentication or a tenant security boundary.** Any caller with this Python object or database access can select another scope and access or delete it. No HTTP endpoint is exposed. Do not put this behind a multi-user service without independently implemented authentication, authorization, storage isolation, and a security review.
- Run as one trusted process and one writer. Concurrent writers, multiprocess consistency, schema migration, backup and recovery are not supported or validated. SQLite files are plaintext; filesystem permissions and encryption at rest are the operator's responsibility. Avoid real sensitive data in the demo.
- Forget is **logical deletion from this live database's application tables and FTS query results**, not guaranteed physical erasure. SQLite free pages, FTS shadow segments, rollback journals/WAL, backups, exports, logs, snapshots and storage media may retain bytes. It cannot erase external copies. Expiry also leaves records in storage. Do not claim secure erasure.
- No semantic similarity, embeddings, model integration, identity service, background expiry cleanup, audit-grade tamper resistance, automatic fact verification, or HTTP API. Current implementation is a small local callable API, not a remote service.
- Search ranking can be influenced by other scopes because FTS statistics are shared. Export/read lists are not paginated; use only with bounded local demo data. No protection against a malicious caller with local DB access.

License: MIT. See `LICENSE`.
