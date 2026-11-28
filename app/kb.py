"""Knowledge retrieval: BM25 over policy sections + FAQ items. Returns cited sentences, never free-wheeling text."""
import math, re
from functools import lru_cache
from collections import Counter
from .db import ROOT

STOP = set("a an the is are was were be to of for in on at and or my i me you your do does can how what when it this that with if any have has about from by as we our".split())
SYN = {"delivery": ["shipping", "arrive"], "deliver": ["shipping", "arrive"], "time": ["days", "estimate"], "long": ["days", "estimate"],
       "broken": ["damaged"], "damage": ["damaged"], "money": ["refund"], "back": ["return"], "arrive": ["estimate", "shipping"],
       "late": ["delayed"], "cash": ["payment"], "pay": ["payment"], "paid": ["payment"], "guarantee": ["warranty"]}


def stem(w):
    for s in ("ing", "ed", "es", "s"):
        if w.endswith(s) and len(w) - len(s) >= 4:
            return w[: -len(s)]
    return w


def toks(t, expand=False):
    out = []
    for w in re.findall(r"[a-z0-9]+", t.lower()):
        if w in STOP:
            continue
        out.append(stem(w))
        if expand:
            out += [stem(x) for x in SYN.get(w, [])]
    return out


def _load():
    chunks = []
    pol = (ROOT / "docs" / "NOVACART_POLICIES.md").read_text(encoding="utf-8")
    for m in re.finditer(r"^## (\d+)\. (.+?)\n(.*?)(?=^## |\Z)", pol, re.S | re.M):
        chunks.append({"source": f"Policy §{m[1]} {m[2]}", "kind": "policy", "title": m[2], "text": m[3].strip()})
    faq = (ROOT / "docs" / "NOVACART_FAQ.md").read_text(encoding="utf-8")
    for m in re.finditer(r"^(\d+)\. (.+?\?) (.+)$", faq, re.M):
        chunks.append({"source": f"FAQ #{m[1]}", "kind": "faq", "title": m[2], "text": m[3].strip(), "q": m[2]})
    return chunks


CHUNKS = _load()
for c in CHUNKS:
    c["tok"] = toks(c["title"] + " " + c["title"] + " " + c["text"])
AVG = sum(len(c["tok"]) for c in CHUNKS) / len(CHUNKS)
DF = Counter(t for c in CHUNKS for t in set(c["tok"]))
N = len(CHUNKS)
ESCALATE = re.compile(r"not specified|human must (?:review|verify)|the agent escalates( to a human)?\.|escalates rather", re.I)


def _bm25(q, c, k=1.4, b=0.75):
    tf = Counter(c["tok"]); s = 0.0
    for t in set(q):
        if t in tf:
            s += math.log(1 + (N - DF[t] + .5) / (DF[t] + .5)) * tf[t] * (k + 1) / (tf[t] + k * (1 - b + b * len(c["tok"]) / AVG))
    return s


def _best_sentences(q, text, n=2):
    sents = [s.strip(" -*") for s in re.split(r"(?<=[.!?])\s+|\n", text) if len(s.strip()) > 15]
    qs = set(q)
    ranked = sorted(sents, key=lambda s: -len(qs & set(toks(s))))
    keep = [s for s in sents if s in ranked[:n]]
    return " ".join(keep)


def search_knowledge(query, k=3):
    """Cached search; every call is still written to the action log."""
    res = _search(re.sub(r"\s+", " ", query.strip().lower()), k)
    from .tools import _log
    try:
        _log("search_knowledge", {"query": query[:120]}, "; ".join(h["source"] for h in res["hits"][:2]) or "no match", 1)
    except Exception:
        pass
    return res


@lru_cache(maxsize=512)
def _search(query, k=3):
    q = toks(query, expand=True)
    scored = sorted(((_bm25(q, c), c) for c in CHUNKS), key=lambda x: -x[0])[:k]
    top = scored[0][0] if scored else 0
    hits = []
    for s, c in scored:
        if s >= 0.7 * top and s > 0:
            text = c["text"] if c["kind"] == "faq" else _best_sentences(q, c["text"])
            hits.append({"source": c["source"], "text": text, "score": round(s, 2), "q": c.get("q")})
    overlap = len(set(q) & set(scored[0][1]["tok"])) if scored else 0
    needs = bool(hits) and bool(ESCALATE.search(scored[0][1]["text"])) and scored[0][1]["kind"] == "faq"
    if needs:
        hits = hits[:1]  # unsupported topic: cite only the FAQ that says so
    return {"hits": hits[:2], "confident": top >= 3.0 and overlap >= 2,
            "needs_human": needs}
