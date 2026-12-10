"""Turn a degradation report into a short explanation for a human.

If Anthropic credentials are available, Claude reads the report and writes
a plain-English diagnosis with a likely cause and a suggested next step.
Without credentials (or if the call fails) a rule-based summary is used,
so the agent always works offline.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict

from .analysis import Report

log = logging.getLogger(__name__)
MODEL = "claude-opus-5-5"

_SYSTEM = (
    "You are a web performance and UX analyst. You receive a JSON report comparing a "
    "website's latest popup scan with its baseline. In at most 4 sentences, say what "
    "changed, the most likely cause, and one concrete next step. Be specific and plain."
)


def rule_based_summary(url: str, report: Report) -> str:
    if not report.degraded:
        return f"No popup degradation detected on {url}."
    parts = [f.message for f in report.findings]
    worst = "critical" if any(f.severity == "critical" for f in report.findings) else "warning"
    return f"[{worst}] {url}: " + " ".join(parts)


def _has_credentials() -> bool:
    return any(os.environ.get(k) for k in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"))


def explain(url: str, report: Report, use_llm: bool | None = None) -> str:
    if use_llm is None:
        use_llm = _has_credentials()
    if not report.degraded or not use_llm:
        return rule_based_summary(url, report)
    try:
        import anthropic

        client = anthropic.Anthropic()
        payload = json.dumps({"url": url, **asdict(report)}, default=str)
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=1024,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=_SYSTEM,
            messages=[{"role": "user", "content": payload}],
        )
        if response.stop_reason == "refusal":
            return rule_based_summary(url, report)
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        return text or rule_based_summary(url, report)
    except Exception as exc:  # network, auth or API error: fall back, never crash the agent
        log.warning("LLM explanation failed, using rule-based summary: %s", exc)
        return rule_based_summary(url, report)
