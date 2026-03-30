from temporalio import activity

import json
import re
from difflib import SequenceMatcher

import httpx

from activities.contracts import GradeResult


def _normalize(text: str) -> str:
    return " ".join(text.lower().strip().split())


def _semantic_similarity(a: str, b: str) -> float:
    # Fast lexical-semantic proxy for PoC: sequence match + token overlap.
    a_norm = _normalize(a)
    b_norm = _normalize(b)
    if not a_norm or not b_norm:
        return 0.0
    seq_score = SequenceMatcher(None, a_norm, b_norm).ratio()
    a_tokens = set(a_norm.split())
    b_tokens = set(b_norm.split())
    jaccard = len(a_tokens & b_tokens) / max(1, len(a_tokens | b_tokens))
    return (seq_score * 0.7) + (jaccard * 0.3)


def _extract_json_object(text: str) -> dict:
    text = text.strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        pass
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if not match:
        return {}
    try:
        parsed = json.loads(match.group(0))
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


@activity.defn
def grade_result(
    eval_type: str,
    model_output: str,
    expected_output: str | None,
    input_text: str = "",
    config: dict | None = None,
) -> GradeResult:
    config = config or {}
    if eval_type == "exact_match" and expected_output is not None:
        passed = model_output.strip().lower() == expected_output.strip().lower()
        return GradeResult(score=1.0 if passed else 0.0, passed=passed)

    if eval_type == "semantic_match" and expected_output is not None:
        threshold = float(config.get("semantic_threshold", 0.82))
        score = _semantic_similarity(model_output, expected_output)
        return GradeResult(
            score=score,
            passed=score >= threshold,
            metadata={"threshold": threshold},
        )

    if eval_type == "llm_judge":
        judge_model = str(config.get("judge_model", "")).strip()
        judge_prompt = str(config.get("judge_prompt", "")).strip()
        if not judge_model or not judge_prompt:
            return GradeResult(
                score=0.0,
                passed=False,
                metadata={"error": "judge_model and judge_prompt are required for llm_judge"},
            )
        rendered_prompt = (
            judge_prompt.replace("{{input}}", input_text or "")
            .replace("{{expected_output}}", expected_output or "")
            .replace("{{model_output}}", model_output or "")
        )
        instruction = (
            f"{rendered_prompt}\n\n"
            "Return ONLY a JSON object with keys: score (0.0-1.0), passed (boolean), reason (string)."
        )
        try:
            response = httpx.post(
                "http://localhost:11434/api/chat",
                json={
                    "model": judge_model,
                    "messages": [{"role": "user", "content": instruction}],
                    "stream": False,
                },
                timeout=90.0,
            )
            response.raise_for_status()
            content = str((response.json().get("message") or {}).get("content", "")).strip()
            parsed = _extract_json_object(content)
            score = float(parsed.get("score", 0.0))
            passed = bool(parsed.get("passed", score >= float(config.get("judge_pass_threshold", 0.5))))
            reason = str(parsed.get("reason", ""))
            return GradeResult(score=max(0.0, min(1.0, score)), passed=passed, metadata={"reason": reason})
        except Exception as err:
            return GradeResult(score=0.0, passed=False, metadata={"error": f"llm_judge_failed: {err}"})

    return GradeResult(
        score=0.0,
        passed=False,
        metadata={"error": f"Unsupported or unimplemented eval_type: {eval_type}"}
    )
