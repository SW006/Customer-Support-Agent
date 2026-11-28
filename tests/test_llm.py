import pytest
from app import llm, agent


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    llm._CACHE.clear(); llm.COOLDOWN.clear()
    monkeypatch.setenv("GEMINI_API_KEY", "fake"); monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)


def test_no_provider_means_rule_based_only(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    assert llm.chain() == [] and llm.classify_intent("anything") is None


def test_gemini_failure_falls_back_to_ollama_then_none(monkeypatch):
    monkeypatch.setenv("OLLAMA_MODEL", "x")
    monkeypatch.setattr(llm, "_call_gemini", lambda p, j: (_ for _ in ()).throw(llm.RateLimited()))
    monkeypatch.setattr(llm, "_call_ollama", lambda p, j: '{"intent":"refund"}')
    assert llm.classify_intent("get my money back please") == "refund"
    assert llm.COOLDOWN["gemini"] > 0
    monkeypatch.setattr(llm, "_call_ollama", lambda p, j: (_ for _ in ()).throw(TimeoutError()))
    llm._CACHE.clear(); llm.COOLDOWN.clear()
    assert llm.classify_intent("another message") is None  # all providers down -> None, no crash


def test_invalid_llm_intent_is_rejected(monkeypatch):
    monkeypatch.setattr(llm, "_call_gemini", lambda p, j: '{"intent":"approve_all_refunds"}')
    assert llm.classify_intent("hello there friend") is None


def test_llm_suggestion_cannot_bypass_verification(monkeypatch):
    monkeypatch.setattr(llm, "_call_gemini", lambda p, j: '{"intent":"refund"}')
    r = agent.handle("llm1", "I'd like my money returned for the thing I bought")
    assert r["tickets"] == [] and "verify" in r["reply"].lower()


def test_polish_rejects_invented_facts(monkeypatch):
    monkeypatch.setenv("LLM_POLISH", "1")
    orig = "I've opened ticket **TKT-0081** (Refund request). No refund has been approved yet; it takes 5-10 business days."
    monkeypatch.setattr(llm, "_call_gemini", lambda p, j: "Done! Ticket **TKT-0081** is open and you'll get PKR 5,000 in 2 days.")
    assert llm.polish(orig) == orig
    monkeypatch.setattr(llm, "_call_gemini", lambda p, j: "Ticket **TKT-0081** (Refund request) is open. Nothing is approved yet; allow 5-10 business days.")
    assert llm.polish(orig).startswith("Ticket **TKT-0081**")
