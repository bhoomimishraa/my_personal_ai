"""In-memory stand-in for the parts of the Supabase client the backend uses."""
import copy
import itertools
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace


class FakeDB:
    def __init__(self):
        self.tables = {"settings": [{"id": 1, "name": "", "about": "",
                                     "answer_style": "Bullet points", "code_language": "Python"}]}
        self.ids = itertools.count(1)

    def table(self, name):
        return Query(self, name)


class Query:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.rows = db.tables.setdefault(name, [])
        self.action, self.payload, self.key = "select", None, None
        self.filters, self.sort, self.count = [], None, None

    def select(self, *_): return self
    def insert(self, data): self.action, self.payload = "insert", data; return self
    def update(self, data): self.action, self.payload = "update", data; return self
    def delete(self): self.action = "delete"; return self
    def upsert(self, data, on_conflict): self.action, self.payload, self.key = "upsert", data, on_conflict; return self
    def eq(self, col, val): self.filters.append(lambda r: r.get(col) == val); return self
    def in_(self, col, vals): self.filters.append(lambda r: r.get(col) in vals); return self
    def order(self, col, desc=False): self.sort = (col, desc); return self
    def limit(self, n): self.count = n; return self

    def _new(self, data):
        stamp = datetime.now(timezone.utc).isoformat()
        row = {"created_at": stamp, "updated_at": stamp} | data
        if self.name == "messages":
            row["id"] = next(self.db.ids)
        elif self.name not in ("feedback", "user_settings"):
            row.setdefault("id", str(uuid.uuid4()))
        self.rows.append(row)
        return row

    def execute(self):
        hits = [r for r in self.rows if all(f(r) for f in self.filters)]
        if self.action == "insert":
            items = self.payload if isinstance(self.payload, list) else [self.payload]
            hits = [self._new(d) for d in items]
        elif self.action == "upsert":
            found = [r for r in self.rows if r.get(self.key) == self.payload[self.key]]
            if found:
                found[0].update(self.payload)
                hits = found
            else:
                hits = [self._new(self.payload)]
        elif self.action == "update":
            for r in hits:
                r.update(self.payload)
        elif self.action == "delete":
            for r in hits:
                self.rows.remove(r)
            if self.name == "conversations":  # mimic ON DELETE CASCADE
                gone = {r["id"] for r in hits}
                msgs = self.db.tables.get("messages", [])
                msgs[:] = [m for m in msgs if m["conversation_id"] not in gone]
        if self.sort:
            hits = sorted(hits, key=lambda r: r[self.sort[0]], reverse=self.sort[1])
        return SimpleNamespace(data=copy.deepcopy(hits[: self.count]))
