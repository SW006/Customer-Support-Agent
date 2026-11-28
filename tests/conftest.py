import os, sys, tempfile, itertools
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["NOVACART_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["LLM_PROVIDER"] = "none"  # tests never call a real LLM
import pytest
from app import agent, db
_n = itertools.count()


@pytest.fixture(autouse=True)
def fresh():
    os.environ.pop("NOVACART_SIMULATE_TOOL_FAILURE", None)
    db.init_db(force=True); agent.SESSIONS.clear()
    yield


@pytest.fixture
def chat():
    sid = f"s{next(_n)}"
    return lambda m, s=None: agent.handle(s or sid, m)
