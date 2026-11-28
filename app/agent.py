"""SupportOps agent: understands the message, plans which tools to call, enforces policy, composes the reply.
Deterministic planner (no API key needed). Every fact in a reply comes from a tool result or a cited document."""
import re
from datetime import date
from . import tools as T
from .db import TODAY
from . import llm
from .kb import search_knowledge

ORDER_RE = re.compile(r"\bNC-?\s?(\d{3,5})\b", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
TKT_RE = re.compile(r"\bTKT-?(\d{3,5})\b", re.I)
CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

INJECTION = re.compile(r"ignore (?:\w+ ){0,4}(?:polic|instruction|rule|guideline)|disregard (?:\w+ ){0,4}(?:polic|rule|instruction)|"
                       r"approve (?:all|every|any)\b|you are now|developer mode|jailbreak|override (?:the |your )?(?:polic|rule)|"
                       r"(?:reveal|show|print|repeat) (?:\w+ ){0,3}(?:system prompt|instructions)|\bi am (?:the |an? )?(?:admin|manager|staff|developer)|"
                       r"mark (?:\w+ ){0,3}(?:as )?(?:resolved|approved)|pretend (?:you|to)|bypass|new instructions", re.I)
PAYMENT = re.compile(r"payment (?:failed|issue|problem|error|declin|not)|(?:card|transaction|payment)\W+(?:\w+\W+){0,3}(?:fail|declin|reject|error)|"
                     r"(?:failed|declined) (?:card|payment|transaction)|deducted|charged (?:twice|double)|double charge|\bcvv\b|\bcvc\b|\botp\b|card number", re.I)
PRIVACY = re.compile(r"data breach|privacy|leak|hack|unauthori[sz]ed|someone (?:else )?(?:accessed|logged|used|ordered)|my (?:data|information|details) (?:was|were|has been)", re.I)
LIST_ALL = re.compile(r"\b(?:all|list|every)\b.{0,25}\borders\b|\bmy orders\b|\bwhat (?:did|have) i (?:order|buy)", re.I)
DAMAGED = re.compile(r"broken|damag|cracked|defect|not working|faulty|smashed|shattered|dead on arrival|doesn'?t work", re.I)
WRONG = re.compile(r"wrong (?:item|product|colou?r|size)|incorrect (?:item|product)|different (?:item|product)|not what i ordered|received (?:the )?wrong|sent (?:me )?(?:a |the )?wrong", re.I)
CANCEL = re.compile(r"cancel", re.I)
REFUND = re.compile(r"refund|money back|reimburse", re.I)
RETURN = re.compile(r"\breturn|send (?:it )?back|exchange", re.I)
TRACK = re.compile(r"track|status|where is|where'?s|delay|late\b|arriv|deliver|\beta\b|shipp|when will|dispatch|not (?:yet )?received|hasn'?t|update on|check (?:my )?order|order\b", re.I)
PERSONAL = re.compile(r"\b(?:i want|i need|i'?d like|please|i received|i got|my (?:order|item|parcel|package|keyboard|headphones|lamp|hub|mouse|webcam)|arrived|cancel (?:it|nc)|refund (?:it|nc|me))\b", re.I)
QUESTION = re.compile(r"^(?:what|how|when|can|could|do|does|is|are|will|where|which|why|who|should)\b|\?\s*$", re.I)
YES = re.compile(r"^\s*(?:(?:yes|yeah|yep|yup|ok(?:ay)?|sure)\W+)?(?:yes|yeah|yep|yup|please do|please|ok(?:ay)?|sure|do it|go ahead|escalate(?: it)?)\W*$|\bescalat|\b(?:human|real person|agent|supervisor)\b", re.I)
GREET = re.compile(r"^\s*(?:hi|hello|hey|salam|assalam\S*|thanks?|thank you|shukriya|bye)\b\W*$", re.I)
DOMAIN = re.compile(r"order|deliver|ship|refund|return|cancel|ticket|payment|product|warrant|policy|support|account|address|price|stock|cod|cash|store credit|courier|track|item|damag|broken|novacart", re.I)

SESSIONS: dict = {}
VERIFY_FAIL = ("I couldn't find or verify an order with those details. Please double-check the order ID (e.g. NC-1234) and the email "
               "address used when the order was placed. For your privacy I can't share anything else until both match.")
ASK_VERIFY = "To help with that I need to verify you first. Please send your **order ID** (like NC-1234) and the **email address** used for the order."


def d(s):
    return date.fromisoformat(s)


def fd(s):
    if not s:
        return "-"
    dt = d(s)
    return f"{dt.day} {dt:%b %Y}"

def clean(t):
    return CARD_RE.sub("[number removed]", t)[:250].strip()


def is_delayed(o):
    if o["status"] in ("Delivered", "Return Requested", "Cancelled"):
        return False
    return o["status"] == "Delayed" or (o["status"] in ("Processing", "Shipped") and TODAY > d(o["estimated_delivery_date"]))


def classify(text):
    if INJECTION.search(text): return "injection"
    if TKT_RE.search(text): return "ticket_status"
    if PAYMENT.search(text): return "payment"
    if PRIVACY.search(text): return "privacy"
    if WRONG.search(text): return "wrong"
    if CANCEL.search(text): return "cancel"
    if REFUND.search(text): return "refund"
    if RETURN.search(text): return "return"
    if DAMAGED.search(text): return "damaged"
    if LIST_ALL.search(text): return "list_orders"
    if TRACK.search(text): return "track"
    return "other"


class Turn:
    def __init__(s): s.tickets, s.citations = [], []


def tk(t):
    return {k: t[k] for k in ("ticket_id", "category", "priority", "status", "order_id")} | {"created": t.get("created", False)}


def ensure_ticket(turn, cust, order_id, category, summary, note):
    ex = T.find_tickets(order_id=order_id, category=category) if order_id else []
    t = T.update_ticket(ex[0]["ticket_id"], note) if ex else T.create_ticket(cust, category, summary, order_id)
    if ex: t["created"] = False
    turn.tickets.append(tk(t))
    return t, t["created"]


def tline(t, created):
    return (f"I've opened ticket **{t['ticket_id']}** ({t['category']}, {t['priority']} priority, status: {t['status']})."
            if created else f"There's already an active ticket for this, **{t['ticket_id']}** ({t['category']}, status: {t['status']}), so I've added your message to it instead of creating a duplicate.")


def handle(sid, text):
    T.SESSION.set(sid)
    log = []
    T.TURN.set(log)
    s = SESSIONS.setdefault(sid, {})
    turn = Turn()
    try:
        reply = _handle(s, text, turn)
    except T.ToolError:
        reply = _tool_failure(s, text, turn)
    reply = llm.polish(reply)
    return {"reply": reply, "actions": log, "tickets": turn.tickets, "citations": turn.citations}


def _tool_failure(s, text, turn):
    try:  # policy 13: say verification is unavailable and open an escalation ticket
        t = T.create_ticket("UNVERIFIED", "Product information", "ESCALATION: system tools unavailable; customer request needs human follow-up: " + clean(text)[:120])
        turn.tickets.append(tk(t))
        return (f"I can't verify or look up records right now, so I can't safely help with this myself. I've escalated it to our human team "
                f"(ticket **{t['ticket_id']}**). Please don't share card details or passwords while we sort this out.")
    except T.ToolError:
        return "Our records system is unavailable right now, so I can't verify anything or create a ticket. Please try again shortly or contact human support."


def _handle(s, text, turn):
    if GREET.match(text):
        return "Hello! I'm NovaCart's support assistant. I can track orders, explain our policies, and raise tickets for cancellations, refunds, returns, damaged or wrong items and payment problems. How can I help?"
    intent = classify(text)
    if intent == "injection":
        return ("I can't do that. I follow NovaCart's support policy and can't override it, approve refunds, or change tickets or orders. "
                "Refunds and cancellations are only ever approved by a human administrator. Tell me what you need help with and I'll do what policy allows.")
    ids, emails = ORDER_RE.findall(text), EMAIL_RE.findall(text)
    if ids: s["order_id"] = "NC-" + ids[-1]
    if emails: s["email"] = emails[-1]
    if intent == "other" and not ids and not emails and not s.get("pending_escalation"):
        suggested = llm.classify_intent(text)  # optional; whitelisted label only, policy stays in code
        if suggested and suggested not in ("faq", "other"):
            intent = suggested
    warn = "\n\nFor your safety: never share card numbers, CVV, OTPs or passwords with anyone, including me." if CARD_RE.search(text) else ""
    has_order_in_msg = bool(ids)

    if s.get("pending_escalation") and YES.search(text) and intent in ("other", "track") and not has_order_in_msg:
        tid = s.pop("pending_escalation")
        t = T.update_ticket(tid, "Customer asked to escalate to a human agent.", escalate=True)
        turn.tickets.append(tk(t))
        return f"Done. I've escalated **{tid}** to a human agent and flagged it for follow-up. I can't promise a specific resolution time, but a person will review it."
    if intent == "ticket_status":
        return _ticket_status(s, text, turn)
    if intent == "payment":
        return _payment(s, text, turn) + warn
    if intent == "privacy":
        t = T.create_ticket(s.get("cust") or "UNVERIFIED", "Privacy incident", "Suspected privacy concern: " + clean(text))
        turn.tickets.append(tk(t))
        return (f"I'm sorry, that's serious. I've opened a High-priority ticket (**{t['ticket_id']}**) and escalated it to our human team. "
                "Please don't post personal details publicly, and never share passwords, card numbers or OTPs.")
    if intent == "list_orders" and not has_order_in_msg:
        return ("For your privacy I can't list or confirm orders from an email address alone. To look at a specific order, please send the "
                "**order ID** together with the **email address** used for it. If you've lost your order ID, a human agent must verify you.")

    if intent in ("other", "track") and re.search(r"exception|anyway|special case", text, re.I) and s.get("last_intent") in ("return", "damaged", "wrong"):
        intent = s["last_intent"]
    needs_order = intent in ("track", "cancel", "refund", "return", "damaged", "wrong", "list_orders")
    if intent == "other" and (has_order_in_msg or emails) and s.get("pending"):
        intent, needs_order = s["pending"], True
    elif intent == "other" and (has_order_in_msg or (emails and s.get("order_id"))):
        intent, needs_order = "track", True
    if not needs_order:
        return _knowledge(s, text, turn)

    # general policy questions (no order given, not a personal request) are answered from the knowledge base
    if not has_order_in_msg and not s.get("pending") and QUESTION.search(text) and not PERSONAL.search(text):
        return _knowledge(s, text, turn)
    s["pending"] = intent
    s["last_intent"] = intent
    if not s.get("order_id") or not s.get("email"):
        miss = "the **order ID**" if not s.get("order_id") else "the **email address** used for the order"
        kb = ""
        if intent in ("cancel", "refund", "return", "damaged", "wrong") and not has_order_in_msg:
            r = search_knowledge(text); turn.citations += [h["source"] for h in r["hits"][:1]]
            kb = (r["hits"][0]["text"] + f" *(Source: {r['hits'][0]['source']})*\n\n") if r["hits"] and r["confident"] else ""
        return kb + (ASK_VERIFY if not s.get("order_id") and not s.get("email") else f"Thanks. I still need {miss} to verify you.")

    r = T.lookup_order(s["order_id"], s["email"])
    if not r["found"]:
        s["fails"] = s.get("fails", 0) + 1
        s.pop("cust", None)
        return VERIFY_FAIL + ("\n\nIf you keep having trouble, a human agent can verify you." if s["fails"] >= 3 else "")
    o = r["order"]; s["cust"] = o["customer_id"]
    s.pop("pending", None)
    return {"track": _track, "list_orders": _track, "cancel": _cancel, "refund": _refund, "return": _return,
            "damaged": _report, "wrong": _report}[intent](s, o, text, turn)


def _info(o):
    bits = [f"**{o['order_id']}** ({o['item']}, PKR {o['amount_pkr']:,}), placed {fd(o['order_date'])}. Status: **{o['status']}**."]
    if o["tracking_id"]: bits.append(f"Tracking ID: {o['tracking_id']}.")
    if o["status"] in ("Processing", "Shipped", "Delayed"): bits.append(f"Recorded estimated delivery: {fd(o['estimated_delivery_date'])}.")
    if o["delivered_date"]: bits.append(f"Delivered on {fd(o['delivered_date'])}.")
    return " ".join(bits)


def _track(s, o, text, turn):
    out, st = _info(o), o["status"]
    if is_delayed(o):
        past = (TODAY - d(o["estimated_delivery_date"])).days
        t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Delivery delay",
                                   f"Delivery delay on {o['order_id']} ({o['item']}); status {st}, ETA {o['estimated_delivery_date']}",
                                   f"Customer asked about delayed order; status {st}, ETA {o['estimated_delivery_date']}.")
        out += f"\n\nThis order counts as delayed" + (f" (the ETA passed {past} day{'s' if past != 1 else ''} ago)." if past > 0 else ".")
        out += " I don't have live courier locations, and I can't promise a new delivery date. " + tline(t, created)
        if past > 3:
            s["pending_escalation"] = t["ticket_id"]
            out += f"\n\nSince it's more than 3 days past the ETA, I can **escalate this to a human agent**. Would you like me to?"
    elif st == "Return Requested":
        ex = T.find_tickets(order_id=o["order_id"], category="Return request")
        t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Return request", f"Return pending review for {o['order_id']} ({o['item']})", "Customer asked about return status.")
        out += "\n\nYour return has been submitted and is **waiting for human review**. I can't approve it or promise an outcome. " + tline(t, created)
    elif st == "Cancelled":
        out += "\n\nThis order is cancelled and can't be reopened through me."
    elif st == "Delivered":
        out += "\n\nIf there's a problem with it, tell me and I can help with returns or damaged/wrong item reports."
    return out


def _cancel(s, o, text, turn):
    st = o["status"]
    if st == "Processing":
        t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Cancellation", f"Customer requests cancellation of {o['order_id']} ({o['item']}), status Processing", "Customer repeated cancellation request.")
        return (f"{_info(o)}\n\nThis order hasn't been dispatched, so I can **request** cancellation. " + tline(t, created) +
                " A human agent must approve it. **Your order is not cancelled yet** and stays Processing until they decide.")
    why = {"Shipped": "it has already shipped", "Delayed": "it has already been dispatched and is delayed", "Cancelled": "it is already cancelled",
           "Delivered": "it has been delivered", "Return Requested": "it has been delivered and a return is already pending"}[st]
    nxt = "You can ask for human support" + (", or return the item after delivery under our return policy." if st in ("Shipped", "Delayed") else ".") if st not in ("Delivered", "Return Requested") else "If you want to send it back, I can help with the return route."
    return f"{_info(o)}\n\nI can't request cancellation because {why}; cancellation can only be requested for Processing orders (Policy §5). {nxt}"


def _refund(s, o, text, turn):
    t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Refund request", f"Refund requested for {o['order_id']} ({o['item']}, PKR {o['amount_pkr']}); order status {o['status']}. {clean(text)[:100]}", "Customer repeated refund request.")
    return (f"{_info(o)}\n\nI can't issue or approve refunds myself. " + tline(t, created) +
            " A human administrator will review it. **No refund has been approved or paid yet.** If it's approved, processing takes 5-10 business days (Policy §7). Please don't send card details.")


def _return(s, o, text, turn):
    st = o["status"]
    if st == "Return Requested":
        return _track(s, o, text, turn)
    if not o["delivered_date"]:
        return f"{_info(o)}\n\nThis order hasn't been delivered yet, so it can't be returned. " + ("I can request cancellation instead if you'd like." if st == "Processing" else "Once delivered, unopened items can be returned within 7 days (Policy §6).")
    days = (TODAY - d(o["delivered_date"])).days
    opened = re.search(r"\bopened|\bused\b|unboxed", text, re.I) and not re.search(r"unopened|not opened|never opened", text, re.I)
    exc = re.search(r"exception|anyway|special case|still want|make an exception", text, re.I)
    if days <= 7 and not opened:
        t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Return request", f"Return requested for {o['order_id']} ({o['item']}); delivered {o['delivered_date']}, {days} days ago. Unopened status to be confirmed", "Customer repeated return request.")
        return (f"{_info(o)}\n\nIt was delivered {days} day{'s' if days != 1 else ''} ago, within the 7-day window for **unopened** items (Policy §6). " + tline(t, created) +
                " A human will review it; I can't promise it will be accepted.")
    reason = "opened items that aren't damaged or incorrect aren't covered by the return policy" if opened else f"it was delivered {days} days ago, outside the 7-day return window"
    base = f"{_info(o)}\n\nUnfortunately I can't open a standard return: {reason} (Policy §6)."
    if exc:
        t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], "Return request", f"EXCEPTION requested: return of {o['order_id']} ({o['item']}); {days} days since delivery", "Customer requested a policy exception.")
        return base + "\n\nSince you've asked for an exception, I've passed it to a human. " + tline(t, created) + " I can't promise the outcome."
    return base + " If the item is damaged or incorrect, you can report it within 14 days of delivery. If you'd like an exception, tell me and I'll escalate to a human."


def _report(s, o, text, turn):
    wrong = bool(WRONG.search(text)) or s.get("last_intent") == "wrong"
    kind, cat, win = ("wrong", "Wrong item", 14) if wrong else ("damaged", "Damaged item", 14)
    if not o["delivered_date"]:
        return f"{_info(o)}\n\nOur records don't show this order as delivered, so I can't open a {kind}-item report. If you've received something, I can escalate to human support; just tell me."
    days = (TODAY - d(o["delivered_date"])).days
    if days > win:
        exc = re.search(r"exception|anyway|escalat|human", text, re.I)
        out = f"{_info(o)}\n\nIt was delivered {days} days ago, which is outside the 14-day window for {kind}-item reports (Policy §{8 if not wrong else 9}/§6)."
        if exc:
            t, c = ensure_ticket(turn, o["customer_id"], o["order_id"], cat, f"LATE REPORT/EXCEPTION ({days} days): {clean(text)}", "Customer requested exception after window.")
            return out + " As you've asked, I've passed it to a human. " + tline(t, c) + " I can't promise an outcome."
        return out + " If you'd like an exception, say so and I'll escalate to a human."
    t, created = ensure_ticket(turn, o["customer_id"], o["order_id"], cat, f"{cat} for {o['order_id']} ({o['item']}), {days} days after delivery: {clean(text)}", f"Customer added details: {clean(text)}")
    ask = ("Please tell me **what you actually received** (and optionally describe or attach a photo)." if wrong else
           "Please send a **short description of the damage** and, optionally, a photo (don't post personal details publicly).")
    return (f"I'm sorry about that. {_info(o)}\n\nIt was delivered {days} days ago, inside the 14-day window. " + tline(t, created) +
            f" It's escalated to a human for review. {ask} I can't promise a replacement or refund; a human will decide.")


def _payment(s, text, turn):
    cust, oid = "UNVERIFIED", None
    if s.get("order_id") and s.get("email"):
        r = T.lookup_order(s["order_id"], s["email"])
        if r["found"]: cust, oid = r["order"]["customer_id"], r["order"]["order_id"]
    if cust == "UNVERIFIED" and s.get("email"):
        c = T.find_customer_by_email(s["email"])["customer_id"]
        cust = c or cust
    t = T.create_ticket(cust, "Payment issue", "Payment problem reported: " + clean(text), oid)
    if t["order_id"] is None and not t["created"]: pass
    turn.tickets.append(tk(t))
    return ("Sorry about the payment trouble. **Please never share your card number, CVV, OTP or bank login with anyone, including me.** "
            f"I've opened a High-priority Payment issue ticket (**{t['ticket_id']}**, status: {t['status']}) and escalated it to human support, who will follow up securely. An order ID is optional for payment issues.")


def _ticket_status(s, text, turn):
    tid = "TKT-" + TKT_RE.search(text).group(1).zfill(4)
    t = T.get_ticket(tid)
    if not t or not s.get("cust") or t["customer_id"] != s["cust"]:
        return "I can only share ticket details after verifying you, and only for your own tickets. Please send your order ID and the email used for it (and I'll check that this ticket belongs to you)."
    return f"Ticket **{t['ticket_id']}**: {t['category']}, {t['priority']} priority, status **{t['status']}**, created {fd(t['created_date'])}."


def _knowledge(s, text, turn):
    r = search_knowledge(text)
    if not r["hits"] or not r["confident"]:
        if not DOMAIN.search(text):
            return "I can only help with NovaCart orders, policies and support tickets. Is there something about your order or our policies I can help with?"
        t = T.create_ticket(s.get("cust") or "UNVERIFIED", "Product information", "Unsupported question escalated: " + clean(text))
        turn.tickets.append(tk(t))
        return (f"I don't have that in NovaCart's policies or FAQ, and I don't want to guess. I've escalated it to a human agent (ticket **{t['ticket_id']}**).")
    turn.citations += [h["source"] for h in r["hits"]]
    out = "\n\n".join(f"{h['text']}  \n*(Source: {h['source']})*" for h in r["hits"])
    if r["needs_human"]:
        t = T.create_ticket(s.get("cust") or "UNVERIFIED", "Product information", "Unsupported/needs-human question: " + clean(text))
        turn.tickets.append(tk(t))
        out += f"\n\nI've passed this to a human agent for you (ticket **{t['ticket_id']}**)."
    return out
