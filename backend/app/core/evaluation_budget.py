"""Durable, fail-closed API accounting for an explicitly enabled evaluation.

USD is stored as integer nanodollars. Unknown usage retains the full reservation.
No prompts, credentials, model reasoning or farm evidence belong in this ledger.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from contextlib import contextmanager
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
from uuid import uuid4


class BudgetBlocked(RuntimeError):
    pass


LIMITS = {
    "task": (8, 2_000_000, 500_000),
    "judge": (6, 14_300_000, 2_000_000),
    "audit": (2, 400_000, 100_000),
    "embedding": (1, None, None),
}
SCALE = 1_000_000_000


def money(value):
    return int((Decimal(str(value)) * SCALE).to_integral_value(rounding=ROUND_CEILING))


class BudgetLedger:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS requests (
                  id TEXT PRIMARY KEY, category TEXT NOT NULL, case_key TEXT,
                  input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                  cached_tokens INTEGER, reasoning_tokens INTEGER,
                  cost_nano INTEGER NOT NULL, status TEXT NOT NULL,
                  model TEXT NOT NULL, pricing_hash TEXT NOT NULL,
                  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS cache (
                  key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS notices (
                  key TEXT PRIMARY KEY, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS case_tool_counts (
                  case_key TEXT PRIMARY KEY, used INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS caps (
                  category TEXT PRIMARY KEY, usd_nano INTEGER NOT NULL);
            """)

    def set_cap(self, category, usd):
        """Store a per-ledger USD cap. It can only tighten LIMITS, never loosen them,
        and a stored cap can only be lowered."""
        if category not in LIMITS:
            raise BudgetBlocked("Invalid accounting category")
        value = money(usd)
        if value <= 0 or value > money(LIMITS[category][0]):
            raise BudgetBlocked("A ledger cap must be positive and may only tighten the category limit")
        with self.transaction() as db:
            old = db.execute("SELECT usd_nano FROM caps WHERE category=?", (category,)).fetchone()
            if old is not None and value > old[0]:
                raise BudgetBlocked("A stored ledger cap can only be lowered")
            db.execute("INSERT OR REPLACE INTO caps(category, usd_nano) VALUES(?,?)", (category, value))
        return value / SCALE

    def category_usage(self, category):
        with self.transaction() as db:
            row = db.execute("SELECT COALESCE(SUM(cost_nano),0) c, COUNT(*) n FROM requests WHERE category=?", (category,)).fetchone()
            by = {r[0]: r[1] / SCALE for r in db.execute(
                "SELECT status, SUM(cost_nano) FROM requests WHERE category=? GROUP BY status", (category,))}
            cap = db.execute("SELECT usd_nano FROM caps WHERE category=?", (category,)).fetchone()
        return {"usd_including_reserved": row[0] / SCALE, "requests": row[1], "usd_by_status": by,
                "ledger_cap_usd": cap[0] / SCALE if cap else None}

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            if db.in_transaction:
                db.commit()
        except BaseException:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def reserve(self, category, input_tokens, output_tokens, pricing, case_key=None):
        if category not in LIMITS or min(input_tokens, output_tokens) < 0:
            raise BudgetBlocked("Invalid accounting category or token bounds")
        if pricing.get("verification") not in {"subscription_verified", "retail_ceiling_user_approved"}:
            raise BudgetBlocked("Subscription pricing has not been verified")
        for field in ("model", "version", "deployment", "type", "region", "verified_at", "source", "subscription"):
            if not pricing.get(field):
                raise BudgetBlocked(f"Missing pricing identity: {field}")
        rates = [Decimal(str(pricing[k])) for k in ("input_per_million", "output_per_million")]
        if any(not r.is_finite() or r <= 0 for r in rates):
            raise BudgetBlocked("Invalid unit price")
        cost = money((input_tokens * rates[0] + output_tokens * rates[1]) / 1_000_000)
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM requests WHERE status='usage_bound_violation' LIMIT 1").fetchone():
                raise BudgetBlocked("Prior usage bound violation requires reconciliation")
            current = db.execute("SELECT category, SUM(cost_nano) c, SUM(input_tokens) i, SUM(output_tokens) o FROM requests GROUP BY category").fetchall()
            usage = {r["category"]: r for r in current}
            group = usage.get(category, {"c": 0, "i": 0, "o": 0})
            usd, inp, out = LIMITS[category]
            cap = db.execute("SELECT usd_nano FROM caps WHERE category=?", (category,)).fetchone()
            limit_nano = min(money(usd), cap[0]) if cap else money(usd)
            if group["c"] + cost > limit_nano:
                raise BudgetBlocked(f"{category} USD limit reached")
            if inp is not None and (group["i"] + input_tokens > inp or group["o"] + output_tokens > out):
                raise BudgetBlocked(f"{category} token limit reached")
            # Reserve is never silently available. Authorized groups total $17.
            if sum(r["c"] for r in current) + cost > money(20):
                raise BudgetBlocked("Total hard cap reached")
            active = db.execute("SELECT COUNT(*) FROM requests WHERE category=? AND status='reserved'", (category,)).fetchone()[0]
            if active >= (2 if category == "judge" else 1):
                raise BudgetBlocked(f"{category} concurrency or unresolved reservation limit")
            if category == "task" and case_key:
                count = db.execute("SELECT COUNT(*) FROM requests WHERE category='task' AND case_key=?", (case_key,)).fetchone()[0]
                if count >= 6:
                    raise BudgetBlocked("Case model decision limit reached (including retries/resume)")
            identifier = str(uuid4())
            digest = hashlib.sha256(json.dumps(pricing, sort_keys=True).encode()).hexdigest()
            db.execute("INSERT INTO requests(id,category,case_key,input_tokens,output_tokens,cost_nano,status,model,pricing_hash) VALUES(?,?,?,?,?,?,'reserved',?,?)",
                       (identifier, category, case_key, input_tokens, output_tokens, cost, pricing["model"], digest))
            for threshold in (50, 75, 90):
                if (group["c"] + cost) * 100 >= limit_nano * threshold:
                    db.execute("INSERT OR IGNORE INTO notices(key) VALUES(?)", (f"{category}:{threshold}%",))
            if sum(r["c"] for r in current) + cost >= money(10):
                db.execute("INSERT OR IGNORE INTO notices(key) VALUES('total:$10 checkpoint')")
            return identifier

    def reconcile(self, identifier, usage, pricing):
        # completion_tokens ALREADY includes reasoning. Cached input billed at full rate.
        inp = int(usage["prompt_tokens"])
        out = int(usage["completion_tokens"])
        cached = int((usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0)
        reasoning = int((usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0) or 0)
        if min(inp, out, cached, reasoning) < 0 or cached > inp or reasoning > out:
            raise BudgetBlocked("Invalid provider usage; reservation retained")
        cost = money((Decimal(str(pricing["input_per_million"])) * inp + Decimal(str(pricing["output_per_million"])) * out) / 1_000_000)
        with self.transaction() as db:
            old = db.execute("SELECT * FROM requests WHERE id=?", (identifier,)).fetchone()
            if not old or old["status"] != "reserved":
                raise BudgetBlocked("Unknown or already reconciled reservation")
            if inp > old["input_tokens"] or out > old["output_tokens"] or cost > old["cost_nano"]:
                # Record actual overage, then block further use pending investigation.
                status = "usage_bound_violation"
            else:
                status = "actual"
            db.execute("UPDATE requests SET input_tokens=?,output_tokens=?,cached_tokens=?,reasoning_tokens=?,cost_nano=?,status=? WHERE id=?",
                       (inp, out, cached, reasoning, cost, status, identifier))
        if status != "actual":
            raise BudgetBlocked("Usage exceeded reservation; evaluation must stop")

    def record_http_failure(self, identifier, status_code):
        """A completed HTTP failure is not an in-flight request, but costs stay held.

        Even a 401 is not assumed free. It consumes reserved USD/tokens until an
        authoritative billing/usage reconciliation is available.
        """
        if not 400 <= int(status_code) <= 599:
            raise ValueError("Only completed HTTP error receipts are accepted")
        with self.transaction() as db:
            db.execute("UPDATE requests SET status=? WHERE id=? AND status='reserved'",
                       (f"unreconciled_http_{int(status_code)}", identifier))

    def snapshot(self):
        with self.transaction() as db:
            rows = [dict(r) for r in db.execute("SELECT * FROM requests ORDER BY created_at,id")]
            notices = [r[0] for r in db.execute("SELECT key FROM notices ORDER BY created_at,key")]
        return {"requests": rows, "total_usd_including_reserved": sum(r["cost_nano"] for r in rows) / SCALE, "notices": notices}

    def consume_business_tool(self, case_key):
        if not case_key:
            raise BudgetBlocked("Evaluation business tools need a durable conversation identity")
        with self.transaction() as db:
            row = db.execute("SELECT used FROM case_tool_counts WHERE case_key=?", (case_key,)).fetchone()
            used = row[0] if row else 0
            if used >= 5:
                raise BudgetBlocked("Case business tool execution cap reached (including resume)")
            db.execute("INSERT INTO case_tool_counts VALUES(?,?) ON CONFLICT(case_key) DO UPDATE SET used=excluded.used", (case_key, used + 1))
            return used + 1

    def cache_get(self, key):
        with self.transaction() as db:
            row = db.execute("SELECT value FROM cache WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def cache_put(self, key, value):
        score = value.get("score")
        if not isinstance(score, (int, float)) or not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("Only successful finite metric scores may be cached")
        with self.transaction() as db:
            db.execute("INSERT OR REPLACE INTO cache VALUES(?,?)", (key, json.dumps(value, ensure_ascii=False, allow_nan=False)))


def cache_key(*, sample, reference, metric, model, version, prompt_config, implementation):
    payload = dict(sample=sample, reference=reference, metric=metric, model=model,
                   version=version, prompt_config=prompt_config, implementation=implementation)
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()).hexdigest()
