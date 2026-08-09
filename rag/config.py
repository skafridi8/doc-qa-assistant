"""Central configuration for the RAG assistant, sourced from environment variables."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = PROJECT_ROOT / "data" / "documents"
CHROMA_DIR = PROJECT_ROOT / "data" / "chroma"
OBSERVABILITY_DB = PROJECT_ROOT / "data" / "observability.db"
EVAL_DIR = PROJECT_ROOT / "eval"
EVAL_REPORTS_DIR = EVAL_DIR / "reports"

COLLECTION_NAME = "meridian_documents"

# --- Generation ---------------------------------------------------------------
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "anthropic").lower()
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude-haiku-4-5")

OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:8b")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")

MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", "1024"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "120"))

# --- Retrieval ----------------------------------------------------------------
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))
# Raised from 5 to 8 on evidence from the eval harness, not by taste. A question
# with two intents ("should this be escalated, and is a postmortem required?")
# produces one averaged embedding, and the dominant intent crowds the other one's
# chunk down the ranking -- the escalation rule sat at rank 6 while the postmortem
# section took rank 1. Asked on its own, that same chunk ranks first, so the
# information was always retrievable; the window was just too narrow. Eight fixes
# it for about 800 extra input tokens, roughly $0.0008 a question on Haiku.
TOP_K = int(os.getenv("TOP_K", "8"))

# Similarity floor. If the best-matching chunk scores below this, the question is
# treated as unanswerable from the corpus and we abstain *without* calling the LLM.
#
# Calibrated against the corpus, not guessed. Measured top-1 scores:
#   answerable questions           0.53 - 0.75
#   off-domain ("capital of France", "chocolate cake")   0.07 - 0.11
#   gibberish                      ~0.24
#   on-topic but unanswerable ("Meridian's stock price") ~0.47
#
# So 0.25 cleanly separates off-domain from answerable, but deliberately does NOT
# try to catch that last category -- an unanswerable question phrased in company
# vocabulary retrieves company-flavoured chunks and always will. Catching those is
# the prompt-level grounding instruction's job (see rag/generate.py). Raising this
# threshold to cover them would start rejecting legitimate questions, which is the
# worse failure. Two layers, each doing what it is actually good at.
MIN_RELEVANCE = float(os.getenv("MIN_RELEVANCE", "0.25"))

# --- Guardrails ---------------------------------------------------------------
MIN_QUESTION_CHARS = 3
MAX_QUESTION_CHARS = 1000
MIN_TOP_K = 1
MAX_TOP_K = 10

# The exact string the system emits when it cannot answer from the corpus. Kept as
# a constant because the prompt, the guardrail, and the eval harness all compare
# against it -- three copies of this sentence would drift.
ABSTAIN_ANSWER = "I don't know based on the provided documents."

# --- Serving ------------------------------------------------------------------
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
