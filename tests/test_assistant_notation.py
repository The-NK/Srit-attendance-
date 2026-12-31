import asyncio
import json

import pytest

from portal import ai_provider, reliability
from portal.assistant_notation import readable_formulas, scaling_term_issues


@pytest.mark.parametrize("raw, expected", [
    (r"Energy ($KE \propto v^2$) rises.", "Energy (KE ∝ v²) rises."),
    (r"Initial speed ($v_1$) and $2^2 = 4$.", "Initial speed (v₁) and 2² = 4."),
    (r"$$\sigma = \frac{F}{A}$$", "σ = F/A"),
    (r"\(T = 2\pi\sqrt{\frac{L}{g}}\)", "T = 2π√(L/g)"),
    (r"\[x = \frac{a+b}{2c}\]", "x = (a+b)/2c"),
    ("$3 \times 4$", "3 × 4"),
])
def test_delimited_latex_becomes_readable(raw, expected):
    assert readable_formulas(raw) == expected


@pytest.mark.parametrize("raw", [
    "It costs $5 and later $10.",
    "Use `$x_1` in PHP.",
    "```bash\necho $a=$b\n```",
    r"$\begin{matrix}1&2\end{matrix}$",
    "Plain text with 18 J.",
])
def test_currency_code_and_unknown_markup_are_kept(raw):
    assert readable_formulas(raw) == raw


def test_latex_questions_keep_latex():
    assert readable_formulas(r"$x^2$", "How do I write powers in LaTeX?") == r"$x^2$"


@pytest.mark.parametrize("reply, term", [
    ("KE is proportional to the **square of the velocity**. This exponential relationship matters.", "quadratic"),
    ("Wind power is proportional to the cube of wind speed. This exponential relationship matters.", "cubic"),
    ("Gravity is proportional to the inverse square of distance. This exponential dependence matters.", "power-law"),
])
def test_mislabelled_power_law_is_flagged(reply, term):
    issues = scaling_term_issues(reply)
    assert len(issues) == 1 and term in issues[0]


@pytest.mark.parametrize("reply", [
    "KE is proportional to the square of velocity. This quadratic relationship matters.",
    "Charge follows e^(-t/RC). This exponential relationship matters.",
    "Area is proportional to the square of r. This is not an exponential relationship.",
    "Area is proportional to the square of r, while decay is e^-kt. This exponential relationship matters.",
])
def test_correct_scaling_terms_pass(reply):
    assert scaling_term_issues(reply) == []


def test_answer_is_repaired_and_normalized(monkeypatch):
    calls = []
    replies = [
        r"Energy is proportional to the square of speed ($E \propto v^2$). This exponential relationship matters.",
        r"Energy is proportional to the square of speed ($E \propto v^2$). This quadratic relationship matters.",
    ]

    async def call(system, user, timeout=60):
        calls.append(json.loads(user))
        return {"reply": replies[len(calls) - 1], "citedNoticeIds": []}

    monkeypatch.setattr(ai_provider, "get_ai_provider_status", lambda: {"configured": True, "provider": "test"})
    monkeypatch.setattr(ai_provider, "_call_llm_json", call)
    monkeypatch.setattr(reliability, "backoff", lambda *a, **k: 0)
    answer = asyncio.run(ai_provider.answer_academic_question(
        message="How does energy depend on speed?", history=[], matching_notices=[]))
    assert "quadratic" in calls[1]["repairInstruction"]
    assert "(E ∝ v²)" in answer["reply"] and "exponential" not in answer["reply"]
