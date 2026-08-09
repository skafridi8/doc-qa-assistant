"""Run the evaluation set through the pipeline and score the answers.

    python -m eval.run_eval                 # LLM-as-judge (default)
    python -m eval.run_eval --scorer facts  # deterministic, no API key required

Two scorers, because they measure different things.

`judge` sends the question, the expected answer, and the actual answer to Claude
and asks for a 1-5 grade. It is the closest thing to a human reading the output,
and the only scorer that catches an answer which is fluent, well-cited, and wrong.

`facts` checks whether the specific facts listed in `must_include` appear in the
answer. Deterministic, instant, free, and reproducible by anyone -- which is what
makes it the right scorer for CI.

This started as an embedding-similarity scorer. It was replaced after measuring
it: across a run, answers that were *correct* scored anywhere from 0.30 to 0.95
cosine against the expected text, while the single genuinely *wrong* answer scored
0.51. There is no threshold that separates those populations, so the scorer was
not measuring correctness -- it was measuring phrasing overlap. Fact coverage
tests the thing the question is actually asking for.
"""
import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import yaml

from rag import config
from rag.llm import LLMError, get_provider
from rag.pipeline import AskResult, RagPipeline

# A lookup answer that misses one of two required facts is a partial answer, not a
# pass. Require all of them.
FACT_COVERAGE_PASS = 1.0
JUDGE_PASS_SCORE = 3  # on a 1-5 scale

_JUDGE_SCORE = re.compile(r"SCORE:\s*([1-5])", re.IGNORECASE)
_JUDGE_REASON = re.compile(r"REASON:\s*(.+)", re.IGNORECASE)

JUDGE_SYSTEM = """You are grading a document Q&A assistant. You will be given a \
question, the expected answer, and the assistant's actual answer.

Grade whether the actual answer is factually consistent with the expected answer \
and actually answers the question.

Scoring, 1 to 5:
5 - fully correct; all key facts present and accurate
4 - correct, with a minor omission that does not mislead
3 - partially correct; a key fact is missing or vague, but nothing stated is wrong
2 - mostly wrong, or omits the central point
1 - wrong, or contradicts the expected answer

Judge facts, not phrasing. Different wording, extra correct context, and inline \
citation markers like [1] are all fine. Penalise a stated fact that is wrong far \
more heavily than one that is missing -- a confident wrong answer is the worst \
outcome for this system.

Reply in exactly this format, nothing else:

SCORE: <1-5>
REASON: <one sentence>"""


@dataclass
class EvalCase:
    """One question from the eval set."""

    id: str
    question: str
    expected: str
    category: str = "lookup"
    expect_abstain: bool = False
    must_include: list[list[str]] = field(default_factory=list)


@dataclass
class EvalOutcome:
    """A graded result for one case."""

    case: EvalCase
    result: AskResult
    passed: bool
    score: float
    reasoning: str = ""
    missing: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    """The full run."""

    outcomes: list[EvalOutcome] = field(default_factory=list)
    scorer: str = ""
    provider: str = ""
    model: str = ""
    judge_model: str = ""
    started_at: str = ""

    @property
    def passed(self) -> int:
        return sum(1 for o in self.outcomes if o.passed)

    @property
    def total(self) -> int:
        return len(self.outcomes)

    @property
    def pass_rate(self) -> float:
        return (self.passed / self.total * 100) if self.total else 0.0

    @property
    def failures(self) -> list[EvalOutcome]:
        return [o for o in self.outcomes if not o.passed]

    def by_category(self) -> dict[str, tuple[int, int]]:
        counts: dict[str, list[int]] = {}
        for outcome in self.outcomes:
            bucket = counts.setdefault(outcome.case.category, [0, 0])
            bucket[1] += 1
            if outcome.passed:
                bucket[0] += 1
        return {name: (p, t) for name, (p, t) in counts.items()}

    @property
    def total_tokens(self) -> tuple[int, int]:
        return (
            sum(o.result.input_tokens for o in self.outcomes),
            sum(o.result.output_tokens for o in self.outcomes),
        )

    @property
    def avg_latency_ms(self) -> float:
        if not self.outcomes:
            return 0.0
        return sum(o.result.latency_ms for o in self.outcomes) / len(self.outcomes)

    @property
    def hallucination_rate(self) -> float:
        """Share of unanswerable questions the system answered anyway.

        The single most important number here. Everything else measures how good
        the answers are; this measures whether the system knows when to shut up.
        """
        cases = [o for o in self.outcomes if o.case.expect_abstain]
        if not cases:
            return 0.0
        return sum(1 for o in cases if not o.result.abstained) / len(cases) * 100


def load_cases(path: Path) -> list[EvalCase]:
    """Read the eval set from YAML."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for entry in data["questions"]:
        # Normalise `must_include` so every requirement is a list of alternatives,
        # letting the YAML use a bare string where there is only one spelling.
        requirements = [
            [item] if isinstance(item, str) else list(item)
            for item in entry.get("must_include", [])
        ]
        cases.append(
            EvalCase(
                id=entry["id"],
                question=entry["question"],
                expected=entry["expected"].strip(),
                category=entry.get("category", "lookup"),
                expect_abstain=bool(entry.get("expect_abstain", False)),
                must_include=requirements,
            )
        )
    return cases


def _normalise(text: str) -> str:
    """Lowercase and collapse whitespace so matching ignores formatting.

    Markdown emphasis is stripped because models bold their key facts -- `**22
    days**` should satisfy a requirement for "22 days".
    """
    text = text.replace("*", "").replace("`", "").replace("—", " ")
    return re.sub(r"\s+", " ", text).strip().lower()


def score_facts(case: EvalCase, result: AskResult) -> tuple[bool, float, str, list[str]]:
    """Score by checking the required facts appear in the answer."""
    if case.expect_abstain:
        passed = result.abstained
        return (
            passed,
            1.0 if passed else 0.0,
            "Declined, as required." if passed
            else "Answered a question the documents do not cover.",
            [],
        )

    if result.abstained:
        return False, 0.0, "Declined to answer a question the documents do cover.", []
    if not case.must_include:
        return True, 1.0, "No required facts specified.", []

    answer = _normalise(result.answer)
    missing = [
        alternatives[0]
        for alternatives in case.must_include
        if not any(_normalise(option) in answer for option in alternatives)
    ]

    found = len(case.must_include) - len(missing)
    coverage = found / len(case.must_include)
    passed = coverage >= FACT_COVERAGE_PASS

    if passed:
        reasoning = f"All {len(case.must_include)} required facts present."
    else:
        reasoning = f"{found}/{len(case.must_include)} facts present; missing: {', '.join(missing)}"
    return passed, coverage, reasoning, missing


def score_judge(case: EvalCase, result: AskResult, judge) -> tuple[bool, float, str, list[str]]:
    """Score with an LLM judge reading expected against actual."""
    if case.expect_abstain:
        passed = result.abstained
        return (
            passed,
            5.0 if passed else 1.0,
            "Declined, as required." if passed
            else "Answered a question the documents do not cover.",
            [],
        )

    if result.abstained:
        return False, 1.0, "Declined to answer a question the documents do cover.", []

    prompt = (
        f"Question: {case.question}\n\n"
        f"Expected answer: {case.expected}\n\n"
        f"Actual answer: {result.answer}"
    )
    try:
        raw = judge.generate(JUDGE_SYSTEM, prompt).text.strip()
    except LLMError as exc:
        return False, 0.0, f"Judge call failed: {exc}", []

    # Line format rather than JSON, deliberately. Asking a model for raw JSON puts
    # its free-text reasoning inside a quoted string, so any quotation mark it uses
    # -- and a grader explaining itself quotes the answer constantly -- produces
    # invalid JSON. Both failure modes were observed here: trailing prose after the
    # object, then unescaped inner quotes. A parse error scores 0 and shows up in
    # the report as a model failure, which is the most misleading way to lose a
    # result. SCORE:/REASON: lines cannot be broken by punctuation.
    match = _JUDGE_SCORE.search(raw)
    if not match:
        return False, 0.0, f"Could not parse judge response: {raw[:120]}", []

    score = float(match.group(1))
    reason_match = _JUDGE_REASON.search(raw)
    reasoning = reason_match.group(1).strip() if reason_match else ""

    return score >= JUDGE_PASS_SCORE, score, reasoning, []


def render_report(report: EvalReport) -> str:
    """Render the run as markdown."""
    scale = "coverage 0-1" if report.scorer == "facts" else "score 1-5"
    lines = [
        "# Evaluation Report",
        "",
        f"**Run:** {report.started_at}  ",
        f"**Scorer:** `{report.scorer}`"
        + (f" (judge model `{report.judge_model}`)" if report.scorer == "judge" else "")
        + "  ",
        f"**Answering model:** `{report.model}` via `{report.provider}`",
        "",
        "## Result",
        "",
        f"**{report.passed} of {report.total} passed — {report.pass_rate:.1f}%**",
        "",
        f"**Hallucination rate: {report.hallucination_rate:.1f}%** "
        "— share of unanswerable questions the assistant answered anyway. "
        "This is the number that matters most; an internal tool that invents "
        "policy is worse than one that admits ignorance.",
        "",
        "| Category | Passed | Total |",
        "|---|---|---|",
    ]
    for category, (passed, total) in sorted(report.by_category().items()):
        lines.append(f"| {category} | {passed} | {total} |")

    input_tokens, output_tokens = report.total_tokens
    lines += [
        "",
        f"Average latency **{report.avg_latency_ms:.0f} ms** · "
        f"tokens **{input_tokens:,} in / {output_tokens:,} out** "
        "(answering only; judge calls are extra)",
        "",
        "## Per-question results",
        "",
        f"| # | ID | Category | Result | Score ({scale}) | Notes |",
        "|---|---|---|---|---|---|",
    ]
    for index, outcome in enumerate(report.outcomes, start=1):
        mark = "pass" if outcome.passed else "**FAIL**"
        note = outcome.reasoning.replace("|", "\\|")[:130]
        lines.append(
            f"| {index} | `{outcome.case.id}` | {outcome.case.category} | "
            f"{mark} | {outcome.score:.2f} | {note} |"
        )

    if report.failures:
        lines += ["", "## Failures", ""]
        for outcome in report.failures:
            lines += [
                f"### `{outcome.case.id}` — {outcome.case.category}",
                "",
                f"**Question:** {outcome.case.question}",
                "",
                f"**Expected:** {outcome.case.expected}",
                "",
                f"**Actual:** {outcome.result.answer}",
                "",
                f"**Grader:** {outcome.reasoning}",
                "",
                "**Retrieved chunks:**",
                "",
            ]
            for source in outcome.result.sources:
                heading = f" › {source['heading']}" if source["heading"] else ""
                lines.append(f"- `{source['source']}`{heading} — score {source['score']:.3f}")
            lines += ["", "---", ""]
    else:
        lines += ["", "## Failures", "", "None — every question passed.", ""]

    return "\n".join(lines)


def run(scorer: str, questions_path: Path, top_k: int, output_dir: Path) -> EvalReport:
    cases = load_cases(questions_path)
    pipeline = RagPipeline(log=False)  # eval runs should not pollute the audit log

    report = EvalReport(
        scorer=scorer,
        started_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    )

    judge = None
    if scorer == "judge":
        judge = get_provider()
        if getattr(judge, "name", "") == "anthropic":
            judge.model = config.JUDGE_MODEL
        report.judge_model = judge.model

    print(f"Running {len(cases)} questions with the '{scorer}' scorer...\n")

    for index, case in enumerate(cases, start=1):
        result = pipeline.ask(case.question, top_k=top_k)
        if not report.provider:
            report.provider, report.model = result.provider, result.model

        if scorer == "judge":
            passed, score, reasoning, missing = score_judge(case, result, judge)
        else:
            passed, score, reasoning, missing = score_facts(case, result)

        report.outcomes.append(EvalOutcome(case, result, passed, score, reasoning, missing))
        print(
            f"[{index:>2}/{len(cases)}] {'PASS' if passed else 'FAIL'}  "
            f"{case.id:<28} {score:.2f}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    report_path = output_dir / f"eval-{scorer}-{stamp}.md"
    report_path.write_text(render_report(report), encoding="utf-8")

    print(f"\n{report.passed}/{report.total} passed — {report.pass_rate:.1f}%")
    print(f"Hallucination rate: {report.hallucination_rate:.1f}%")
    for category, (passed, total) in sorted(report.by_category().items()):
        print(f"  {category:<14} {passed}/{total}")
    if report.failures:
        print("\nFailures:")
        for outcome in report.failures:
            print(f"  - {outcome.case.id}: {outcome.reasoning[:110]}")
    print(f"\nReport written to {report_path}")

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the document Q&A assistant.")
    parser.add_argument(
        "--scorer",
        choices=["judge", "facts"],
        default="judge",
        help="judge = Claude grades against the expected answer; "
        "facts = deterministic check that required facts appear (no API key)",
    )
    parser.add_argument("--questions", type=Path, default=config.EVAL_DIR / "questions.yaml")
    parser.add_argument("--top-k", type=int, default=config.TOP_K)
    parser.add_argument("--output-dir", type=Path, default=config.EVAL_REPORTS_DIR)
    args = parser.parse_args()

    report = run(args.scorer, args.questions, args.top_k, args.output_dir)
    # Non-zero exit when anything failed, so this is usable as a CI gate.
    return 0 if not report.failures else 1


if __name__ == "__main__":
    sys.exit(main())
