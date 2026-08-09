"""Streamlit chat UI for the document Q&A assistant.

Run with: streamlit run app/streamlit_app.py

Talks to the FastAPI backend over HTTP rather than importing the pipeline, so the
UI exercises the same public interface any other client would.
"""
import sys
from pathlib import Path

import httpx
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rag import config  # noqa: E402

st.set_page_config(page_title="Meridian Document Q&A", page_icon="📄", layout="centered")

SCORE_HELP = (
    "Cosine similarity between your question and this chunk, 0 to 1. "
    f"Below {config.MIN_RELEVANCE} the assistant declines to answer at all."
)


def api_get(path: str, **params):
    response = httpx.get(f"{config.API_BASE_URL}{path}", params=params, timeout=30)
    response.raise_for_status()
    return response.json()


def api_ask(question: str, top_k: int):
    response = httpx.post(
        f"{config.API_BASE_URL}/ask",
        json={"question": question, "top_k": top_k},
        timeout=180,
    )
    if response.status_code == 422:
        detail = response.json().get("detail")
        raise ValueError(detail if isinstance(detail, str) else "That question was rejected.")
    response.raise_for_status()
    return response.json()


def render_sources(result: dict) -> None:
    """Show retrieved chunks, cited ones first, so an answer can be checked."""
    sources = result.get("sources", [])
    if not sources:
        return

    citations = result.get("citations", [])
    cited = {n for n in citations}
    label = f"Sources ({len(cited)} cited of {len(sources)} retrieved)"

    with st.expander(label, expanded=bool(cited)):
        order = [n for n in citations] + [
            n for n in range(1, len(sources) + 1) if n not in cited
        ]
        for number in order:
            source = sources[number - 1]
            marker = "**cited**" if number in cited else "retrieved, not cited"
            st.markdown(
                f"**[{number}] `{source['source']}`"
                + (f" › {source['heading']}" if source["heading"] else "")
                + f"**  \n{marker} · similarity `{source['score']:.3f}`"
            )
            st.caption(source["snippet"])
            st.divider()


st.title("📄 Meridian Document Q&A")
st.caption(
    "Answers come only from the indexed company documents. Every claim is cited, "
    "and the assistant says *I don't know* rather than guessing."
)

with st.sidebar:
    st.header("Settings")
    top_k = st.slider(
        "Chunks to retrieve",
        min_value=config.MIN_TOP_K,
        max_value=config.MAX_TOP_K,
        value=config.TOP_K,
        help="More chunks means more context, more tokens, and more cost per question.",
    )

    st.divider()
    st.subheader("Backend")
    try:
        health = api_get("/health")
        if health.get("ready"):
            st.success(f"Ready · {health['indexed_chunks']} chunks indexed")
        else:
            st.warning(health.get("hint") or "Backend is not ready.")
        st.caption(f"Provider: `{health.get('provider', 'unknown')}`")
    except Exception:
        st.error(f"Cannot reach the API at {config.API_BASE_URL}")
        st.caption("Start it with `uvicorn rag.api:app --reload`")

    st.divider()
    st.subheader("Usage")
    try:
        summary = api_get("/stats", limit=1).get("summary", {})
        if summary.get("total_queries"):
            st.metric("Questions asked", summary["total_queries"])
            st.metric("Times it declined", summary["abstentions"])
            st.metric("Avg latency", f"{summary['avg_latency_ms']:.0f} ms")
            st.caption(
                f"Tokens: {summary['total_input_tokens']:,} in / "
                f"{summary['total_output_tokens']:,} out"
            )
        else:
            st.caption("No questions logged yet.")
    except Exception:
        st.caption("Stats unavailable.")

    st.divider()
    if st.button("Clear conversation"):
        st.session_state.messages = []
        st.rerun()

    st.caption(SCORE_HELP)

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant" and message.get("result"):
            result = message["result"]
            if result.get("abstained"):
                st.info(
                    "The assistant declined to answer, because the documents do not "
                    "cover this. That is the intended behaviour, not a failure."
                )
            render_sources(result)
            st.caption(
                f"{result['model']} via {result['provider']} · {result['latency_ms']} ms · "
                f"{result['input_tokens']} in / {result['output_tokens']} out tokens"
            )

if question := st.chat_input("Ask about company policies, products, or support..."):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching the documents..."):
            try:
                result = api_ask(question, top_k)
            except ValueError as exc:
                st.warning(str(exc))
                st.session_state.messages.append(
                    {"role": "assistant", "content": str(exc), "result": None}
                )
                st.stop()
            except Exception as exc:  # noqa: BLE001
                message = f"Could not reach the assistant: {exc}"
                st.error(message)
                st.session_state.messages.append(
                    {"role": "assistant", "content": message, "result": None}
                )
                st.stop()

        st.markdown(result["answer"])
        if result.get("abstained"):
            st.info(
                "The assistant declined to answer, because the documents do not cover "
                "this. That is the intended behaviour, not a failure."
            )
        render_sources(result)
        st.caption(
            f"{result['model']} via {result['provider']} · {result['latency_ms']} ms · "
            f"{result['input_tokens']} in / {result['output_tokens']} out tokens"
        )

    st.session_state.messages.append(
        {"role": "assistant", "content": result["answer"], "result": result}
    )
