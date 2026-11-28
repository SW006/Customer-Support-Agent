import os, uuid
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from . import agent, tools as T
from .db import conn, init_db, TODAY

ADMIN_KEY = os.environ.get("ADMIN_KEY", "novacart-admin")  # demo credential for the sandbox dashboard
app = FastAPI(title="SupportOps AI - NovaCart")
init_db()


class Chat(BaseModel):
    session_id: str | None = None
    message: str


def admin(key):
    if key != ADMIN_KEY:
        raise HTTPException(401, "Invalid admin key")


@app.get("/api/health")
def health():
    from . import llm
    return {"ok": True, "simulation_date": TODAY.isoformat(), "llm": llm.status()}


@app.post("/api/chat")
def chat(body: Chat):
    sid = body.session_id or uuid.uuid4().hex[:8]
    msg = body.message.strip()[:1500]
    if not msg:
        raise HTTPException(400, "Empty message")
    c = conn(); c.execute("INSERT INTO messages(session_id,role,content) VALUES(?,?,?)", [sid, "customer", agent.CARD_RE.sub("[number removed]", msg)]); c.commit(); c.close()
    out = agent.handle(sid, msg)
    c = conn(); c.execute("INSERT INTO messages(session_id,role,content) VALUES(?,?,?)", [sid, "agent", out["reply"]]); c.commit(); c.close()
    return {"session_id": sid, **out}


@app.get("/api/admin/tickets")
def tickets(status: str | None = None, category: str | None = None, x_admin_key: str = Header(None)):
    admin(x_admin_key)
    q, p = "SELECT * FROM tickets WHERE 1=1", []
    for col, v in (("status", status), ("category", category)):
        if v: q += f" AND {col}=?"; p.append(v)
    c = conn(); rows = [dict(r) for r in c.execute(q + " ORDER BY ticket_id DESC", p)]; c.close()
    return rows


class Status(BaseModel):
    status: str


class Decision(BaseModel):
    decision: str
    note: str = ""


@app.post("/api/admin/tickets/{tid}/status")
def set_status(tid: str, b: Status, x_admin_key: str = Header(None)):
    admin(x_admin_key)
    try: T.admin_set_status(tid, b.status)
    except ValueError as e: raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/admin/tickets/{tid}/decision")
def decide(tid: str, b: Decision, x_admin_key: str = Header(None)):
    admin(x_admin_key)
    if b.decision not in ("approve", "reject"): raise HTTPException(400, "decision must be approve or reject")
    try: T.admin_decide(tid, b.decision, b.note)
    except ValueError as e: raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/api/admin/log")
def log(limit: int = 100, x_admin_key: str = Header(None)):
    admin(x_admin_key)
    c = conn(); rows = [dict(r) for r in c.execute("SELECT * FROM action_log ORDER BY id DESC LIMIT ?", [limit])]; c.close()
    return rows


@app.get("/api/admin/stats")
def stats(x_admin_key: str = Header(None)):
    admin(x_admin_key)
    c = conn()
    r = {k: {x[0]: x[1] for x in c.execute(f"SELECT {k},COUNT(*) FROM tickets GROUP BY {k}")} for k in ("status", "category", "priority")}
    r["tool_calls"] = c.execute("SELECT COUNT(*) FROM action_log").fetchone()[0]; c.close()
    return r


@app.post("/api/admin/reset")
def reset(x_admin_key: str = Header(None)):
    admin(x_admin_key); init_db(force=True); agent.SESSIONS.clear()
    return {"ok": True}


@app.get("/")
def index():
    return FileResponse(Path(__file__).resolve().parent.parent / "static" / "index.html")
