"""Local, trusted-process fact ledger; scope identifiers are not authentication."""
import re
import sqlite3
from datetime import datetime, timezone

def _text(value, name, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum or '\x00' in value:
        raise ValueError(f'{name} must be non-empty text up to {maximum} characters without NUL')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise ValueError(f'{name} must be valid UTF-8 text') from exc
    return value

class Ledger:
    def __init__(self, database: str):
        self.db = sqlite3.connect(database)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS proposals (id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT, key TEXT, value TEXT, expires_at TEXT);
        CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY, scope TEXT, key TEXT, value TEXT, expires_at TEXT, updated_at TEXT, UNIQUE(scope,key));
        CREATE TABLE IF NOT EXISTS revisions (id INTEGER PRIMARY KEY, scope TEXT, key TEXT, value TEXT, expires_at TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, scope TEXT, key TEXT, action TEXT, created_at TEXT);
        CREATE VIRTUAL TABLE IF NOT EXISTS fact_search USING fts5(key, value);
        CREATE TRIGGER IF NOT EXISTS fact_insert AFTER INSERT ON facts BEGIN INSERT INTO fact_search(rowid,key,value) VALUES (new.id,new.key,new.value); END;
        CREATE TRIGGER IF NOT EXISTS fact_delete AFTER DELETE ON facts BEGIN DELETE FROM fact_search WHERE rowid=old.id; END;
        CREATE TRIGGER IF NOT EXISTS fact_update AFTER UPDATE ON facts BEGIN DELETE FROM fact_search WHERE rowid=old.id; INSERT INTO fact_search(rowid,key,value) VALUES (new.id,new.key,new.value); END;
        ''')

    def propose(self, scope: str, key: str, value: str, expires_at: str | None = None) -> int:
        _text(scope, 'scope', 128)
        _text(key, 'key', 256)
        _text(value, 'value', 4096)
        if expires_at is not None:
            _text(expires_at, 'expires_at', 64)
            parsed = datetime.fromisoformat(expires_at.replace('Z', '+00:00'))
            if parsed.tzinfo is None:
                raise ValueError('expires_at requires timezone')
            try:
                expires_at = parsed.astimezone(timezone.utc).isoformat()
            except OverflowError as exc:
                raise ValueError('expires_at is outside the UTC datetime range') from exc
        with self.db:
            return self.db.execute('INSERT INTO proposals(scope,key,value,expires_at) VALUES (?,?,?,?)', (scope,key,value,expires_at)).lastrowid

    def commit(self, scope: str, proposal: int) -> str:
        _text(scope, 'scope', 128)
        if type(proposal) is not int or proposal <= 0 or proposal > 2**63 - 1:
            raise ValueError('proposal must be a positive integer')
        row = self.db.execute('SELECT * FROM proposals WHERE scope=? AND id=?', (scope,proposal)).fetchone()
        if row is None:
            raise ValueError('proposal not found')
        with self.db:
            old = self.db.execute('SELECT * FROM facts WHERE scope=? AND key=?', (scope,row['key'])).fetchone()
            result = 'added' if old is None else 'skipped' if (old['value'],old['expires_at']) == (row['value'],row['expires_at']) else 'updated'
            if result != 'skipped':
                now = datetime.now(timezone.utc).isoformat()
                self.db.execute('INSERT INTO facts(scope,key,value,expires_at,updated_at) VALUES (?,?,?,?,?) ON CONFLICT(scope,key) DO UPDATE SET value=excluded.value,expires_at=excluded.expires_at,updated_at=excluded.updated_at', (scope,row['key'],row['value'],row['expires_at'],now))
                self.db.execute('INSERT INTO revisions(scope,key,value,expires_at,created_at) VALUES (?,?,?,?,?)', (scope,row['key'],row['value'],row['expires_at'],now))
            self.db.execute('INSERT INTO events(scope,key,action,created_at) VALUES (?,?,?,?)', (scope,row['key'],result,datetime.now(timezone.utc).isoformat()))
            self.db.execute('DELETE FROM proposals WHERE id=?', (proposal,))
        return result

    def active(self, scope: str) -> list[dict]:
        _text(scope, 'scope', 128)
        now = datetime.now(timezone.utc).isoformat()
        return [dict(row) for row in self.db.execute('SELECT * FROM facts WHERE scope=? AND (expires_at IS NULL OR expires_at>?) ORDER BY id', (scope,now))]

    def search(self, scope: str, query: str) -> list[dict]:
        _text(scope, 'scope', 128)
        _text(query, 'query', 512)
        tokens = re.findall(r'\w+', query, re.UNICODE)
        if not tokens:
            return []
        match = ' OR '.join('"'+word+'"' for word in tokens)
        now = datetime.now(timezone.utc).isoformat()
        return [dict(r) for r in self.db.execute('''SELECT facts.*,bm25(fact_search) AS rank FROM fact_search JOIN facts ON facts.id=fact_search.rowid WHERE fact_search MATCH ? AND facts.scope=? AND (facts.expires_at IS NULL OR facts.expires_at>?) ORDER BY rank, facts.updated_at DESC, facts.id DESC LIMIT 20''', (match,scope,now))]

    def forget(self, scope: str, key: str) -> bool:
        _text(scope, 'scope', 128)
        _text(key, 'key', 256)
        count = 0
        with self.db:
            for table in ('proposals', 'facts', 'revisions', 'events'):
                count += self.db.execute(f'DELETE FROM {table} WHERE scope=? AND key=?', (scope,key)).rowcount
        return count > 0

    def export(self, scope: str) -> dict:
        result = {'active': self.active(scope)}
        for table in ('revisions', 'events', 'proposals'):
            result[table] = [dict(r) for r in self.db.execute(f'SELECT * FROM {table} WHERE scope=? ORDER BY id', (scope,))]
        return result

    def close(self):
        self.db.close()
