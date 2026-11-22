"""Streamlit entry point: `python -m rca.ui` or `streamlit run src/rca/ui/app.py`."""

import os
import sys
import time
from datetime import date
from pathlib import Path

import streamlit as st

# `streamlit run` puts this file's folder on the path, not the package root; make `rca` importable either way
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rca.core.config import get_settings  # noqa: E402
from rca.ui import screens, views  # noqa: E402
from rca.ui.client import ApiClient  # noqa: E402
from rca.ui.limiter import RateLimiter  # noqa: E402


def build_client() -> ApiClient:
    settings = get_settings()
    return ApiClient(
        os.environ.get("RCA_INVESTIGATOR_URL", f"http://127.0.0.1:{settings.investigator_port}"),
        os.environ.get("RCA_WORLD_URL", f"http://127.0.0.1:{settings.world_port}"),
    )


@st.cache_resource
def _client() -> ApiClient:
    return build_client()


@st.cache_resource
def _encoder():
    """One encoder per process (loading the local model is slow; the hosted client holds a connection pool)."""
    from rca.rag.embed import default_encoder

    return default_encoder()


def _embedder_label(settings) -> str:
    """Which encoder will really be used, so the page never says only "auto"."""
    hosted = settings.embedder == "remote" or (settings.embedder == "auto" and settings.embeddings_configured)
    return "hosted upGrad service (bge-small-en-v1.5)" if hosted else "local model (bge-small-en-v1.5)"


def _search(query: str, *, as_of: date, document_type: str | None, cause: str | None) -> dict:
    from rca.rag.search import search_docs

    settings = get_settings()
    try:
        return search_docs(
            query,
            as_of=as_of,
            db_path=settings.data_dir / "corpus.db",
            document_type=document_type,
            cause=cause,
            encoder=_encoder(),
        )
    except RuntimeError as error:  # the encoder could not start: say so, never fall back silently
        return {"status": "error", "message": f"retrieval unavailable: {error}", "version": None, "results": []}


def main() -> None:
    st.set_page_config(page_title="RCA Investigator", layout="wide")
    if "limiter" not in st.session_state:  # one limiter per browser session: 20 actions a minute
        st.session_state.limiter = RateLimiter(time.monotonic, limit=20, window=60.0)
    limiter, client, settings = st.session_state.limiter, _client(), get_settings()
    health = client.health()
    st.sidebar.title("RCA Investigator")
    st.sidebar.write(f"Investigator: {'up' if health['investigator'] else 'down'}  \nShop: {'up' if health['world'] else 'down'}")
    st.sidebar.caption("Synthetic data, demo shop")
    pages = [
        st.Page(
            lambda: views.monitors_view(client), title="Monitors and incidents", default=True
        ),  # the default page lives at "/"
        st.Page(lambda: screens.start_view(client, limiter), title="Start investigation", url_path="start"),
        st.Page(lambda: views.investigation_view(client), title="Investigation", url_path="investigation"),
        st.Page(lambda: screens.verdict_view(client), title="Verdict", url_path="verdict"),
        st.Page(lambda: screens.evidence_view(client), title="Evidence", url_path="evidence"),
        st.Page(lambda: screens.followup_view(client, limiter), title="Follow-up chat", url_path="followup"),
        st.Page(lambda: screens.approval_view(client, limiter), title="Approval and undo", url_path="approval"),
        st.Page(lambda: screens.replay_view(settings.data_dir / "replays"), title="Replay", url_path="replay"),
        st.Page(
            lambda: views.knowledge_view(_search, limiter, embedder=_embedder_label(settings)),
            title="Knowledge base",
            url_path="knowledge",
        ),
        st.Page(lambda: views.results_view(settings.data_dir / "reports"), title="Results", url_path="results"),
        st.Page(lambda: views.demo_view(client, limiter), title="Demo controls", url_path="demo"),
    ]
    st.navigation(pages).run()


main()
