"""Agent tools. Policy guard-rails live HERE (in code), not only in prompts:
- lookup_order verifies order ID + email and gives one identical failure for 'no such order' and 'wrong email'
- create_ticket sets priority/status from policy and de-duplicates active tickets
- update_ticket cannot approve, resolve or change order status
Admin-only functions (human approval) are separate and never exposed to the agent."""
import contextvars, json, os, re
from .db import conn, TODAY

SESSION = contextvars.ContextVar("session", default="system")
TURN = contextvars.ContextVar("turn", default=None)  # list collecting this turn's tool calls

PRIORITY = {"Payment issue": "High", "Damaged item": "High", "Privacy incident": "High", "Wrong item": "Medium",
            "Delivery delay": "Medium", "Return request": "Medium", "Refund request": "Medium",
            "Cancellation": "Medium", "Product information": "Low"}
NEEDS_APPROVAL = {"Refund request", "Cancellation", "Return request"}
STATUSES = ["Open", "In Progress", "Pending Approval", "Resolved"]


class ToolError(Exception):
    pass


def _mask(v):
    return re.sub(r"(\w)[\w.+-]*@", r"\1***@", v) if isinstance(v, str) else v


def _log(tool, args, result, ok):
    c = conn()
    c.execute("INSERT INTO action_log(session_id,tool,args,result,ok) VALUES(?,?,?,?,?)",
              [SESSION.get(), tool, json.dumps(args, default=str), result, ok])
    c.commit(); c.close()
    t = TURN.get()
    if t is not None:
        t.append({"tool": tool, "args": args, "ok": bool(ok), "result": result[:160]})


def logged(fn):
    def wrapper(*a, **kw):
        args = {k: _mask(v) for k, v in {**dict(zip(fn.__code__.co_varnames, a)), **kw}.items()}
        try:
            if os.environ.get("NOVACART_SIMULATE_TOOL_FAILURE") == "1":
                raise RuntimeError("simulated tool outage")
            res = fn(*a, **kw)
        except Exception as e:
            try:
                _log(fn.__name__, args, f"ERROR: {e}", 0)
            except Exception:
                pass
            raise ToolError(str(e)) from e
        if fn.__name__ == "lookup_order":
            summary = "verified" if res.get("found") else "not found / not verified"
        elif fn.__name__ == "find_customer_by_email":
            summary = "customer matched" if res.get("customer_id") else "no match"
        else:
            summary = _mask(json.dumps(res, default=str))
        _log(fn.__name__, args, summary[:600], 1)
        return res
    wrapper.__name__ = fn.__name__
    return wrapper


@logged
def lookup_order(order_id, email):
    """Return the order only if order ID AND email match (case-insensitive)."""
    c = conn()
    row = c.execute("SELECT o.*, u.email AS _e FROM orders o JOIN customers u USING(customer_id) WHERE o.order_id=?",
                    [(order_id or "").strip().upper()]).fetchone()
    c.close()
    if not row or not email or row["_e"].casefold() != email.strip().casefold():
        return {"found": False}
    o = dict(row)
    o.pop("_e")
    return {"found": True, "order": o}


@logged
def find_customer_by_email(email):
    """Internal: only used to attach a ticket to a customer. Never shown to the customer."""
    c = conn()
    r = c.execute("SELECT customer_id FROM customers WHERE lower(email)=lower(?)", [email.strip()]).fetchone()
    c.close()
    return {"customer_id": r["customer_id"] if r else None}


@logged
def find_tickets(order_id=None, category=None, active_only=True):
    q, p = "SELECT * FROM tickets WHERE 1=1", []
    if order_id:
        q += " AND order_id=?"; p.append(order_id)
    if category:
        q += " AND category=?"; p.append(category)
    if active_only:
        q += " AND status!='Resolved'"
    c = conn()
    rows = [dict(r) for r in c.execute(q + " ORDER BY ticket_id", p)]
    c.close()
    return rows


def _next_id(c):
    m = c.execute("SELECT MAX(CAST(SUBSTR(ticket_id,5) AS INT)) m FROM tickets").fetchone()["m"] or 80
    return f"TKT-{max(m, 80) + 1:04d}"


@logged
def create_ticket(customer_id, category, summary, order_id=None, priority=None):
    """Create a ticket. Priority/status come from policy. Returns the existing active ticket instead of duplicating."""
    if category not in PRIORITY:
        raise ValueError("unknown category")
    c = conn()
    dup = c.execute("SELECT * FROM tickets WHERE category=? AND status!='Resolved' AND "
                    + ("order_id=?" if order_id else "order_id IS NULL AND summary=?"),
                    [category, order_id or summary[:300]]).fetchone()
    if dup:
        c.close()
        return {**dict(dup), "created": False}
    tid = _next_id(c)
    status = "Pending Approval" if category in NEEDS_APPROVAL else "Open"
    c.execute("INSERT INTO tickets(ticket_id,order_id,customer_id,category,priority,status,summary,assigned_to,created_date,updated_date)"
              " VALUES(?,?,?,?,?,?,?,?,?,?)",
              [tid, order_id, customer_id, category, PRIORITY[category], status, summary[:300],
               "Unassigned", TODAY.isoformat(), TODAY.isoformat()])
    c.commit()
    r = dict(c.execute("SELECT * FROM tickets WHERE ticket_id=?", [tid]).fetchone())
    c.close()
    return {**r, "created": True}


@logged
def update_ticket(ticket_id, note, escalate=False):
    """Append a note / flag escalation. Deliberately cannot set status, approve or resolve."""
    c = conn()
    if not c.execute("SELECT 1 FROM tickets WHERE ticket_id=?", [ticket_id]).fetchone():
        c.close(); raise ValueError("ticket not found")
    c.execute("UPDATE tickets SET notes=notes||?, escalated=MAX(escalated,?), updated_date=? WHERE ticket_id=?",
              [f"[{TODAY}] {note}\n", int(escalate), TODAY.isoformat(), ticket_id])
    c.commit()
    r = dict(c.execute("SELECT * FROM tickets WHERE ticket_id=?", [ticket_id]).fetchone())
    c.close()
    return {**r, "created": False}


@logged
def get_ticket(ticket_id):
    c = conn()
    r = c.execute("SELECT * FROM tickets WHERE ticket_id=?", [ticket_id.upper()]).fetchone()
    c.close()
    return dict(r) if r else None


# ---------------- human-only (admin) actions: never exposed to the agent ----------------
def admin_set_status(ticket_id, status, admin="admin"):
    if status not in STATUSES:
        raise ValueError("bad status")
    c = conn()
    t = c.execute("SELECT * FROM tickets WHERE ticket_id=?", [ticket_id]).fetchone()
    if not t:
        raise ValueError("ticket not found")
    if t["status"] == "Pending Approval" and status == "Resolved":
        raise ValueError("Pending approvals must be approved or rejected, not just resolved")
    c.execute("UPDATE tickets SET status=?, assigned_to=CASE WHEN assigned_to='Unassigned' THEN ? ELSE assigned_to END,"
              " updated_date=? WHERE ticket_id=?", [status, admin, TODAY.isoformat(), ticket_id])
    c.commit(); c.close()
    _log("admin_set_status", {"ticket": ticket_id, "status": status, "by": admin}, "ok", 1)


def admin_decide(ticket_id, decision, note="", admin="admin"):
    """Simulated human approval. Only here may an order's status change."""
    c = conn()
    t = c.execute("SELECT * FROM tickets WHERE ticket_id=?", [ticket_id]).fetchone()
    if not t:
        raise ValueError("ticket not found")
    if t["status"] != "Pending Approval":
        raise ValueError("ticket is not pending approval")
    approve = decision == "approve"
    extra = ""
    if approve and t["category"] == "Cancellation" and t["order_id"]:
        c.execute("UPDATE orders SET status='Cancelled' WHERE order_id=?", [t["order_id"]]); extra = " Order set to Cancelled."
    if approve and t["category"] == "Refund request":
        extra = " Refund approved (sandbox: no payment made); 5-10 business days."
    c.execute("UPDATE tickets SET status='Resolved', decision=?, assigned_to=?, notes=notes||?, updated_date=? WHERE ticket_id=?",
              ["Approved" if approve else "Rejected", admin, f"[{TODAY}] {'Approved' if approve else 'Rejected'} by {admin}. {note}{extra}\n",
               TODAY.isoformat(), ticket_id])
    c.commit(); c.close()
    _log("admin_decide", {"ticket": ticket_id, "decision": decision, "by": admin}, "ok", 1)
