import json

import httpx
import gepa.optimize_anything as oa
from gepa.optimize_anything import optimize_anything, GEPAConfig, EngineConfig, ReflectionConfig
from temporalio import activity
from sqlalchemy import select

import asyncio
from db.models import EvalResult, PromptVersion
from db.session import SessionLocal

import os
os.environ["OLLAMA_API_BASE"] = "http://localhost:11434"


@activity.defn
def gather_failures(run_id: str, limit: int = 15) -> list[dict]:
    db = SessionLocal()
    try:
        rows = (
            db.execute(
                select(EvalResult)
                .where(EvalResult.run_id == run_id, EvalResult.passed.is_(False))
                .order_by(EvalResult.item_index.asc())
                .limit(limit)
            )
            .scalars()
            .all()
        )
        return [
            {
                "input": row.input_text,
                "expected_output": row.expected_output,
                "model_output": row.model_output,
                "score": row.score,
            }
            for row in rows
        ]
    finally:
        db.close()


@activity.defn
async def call_optimizer_llm(
    original_prompt: str,
    failures: list[dict],
    task_model: str,         # e.g. "llama3" — runs/scores each candidate prompt
    reflection_model: str,   # e.g. "mistral" or a larger model — drives GEPA's reflection loop
) -> str:
    """
    Uses GEPA to evolve `original_prompt` against the provided failure examples.
    Both models are local Ollama models — GEPA routes them via litellm's ollama/ prefix.
    
    Tip: use a smaller/faster model for task_model (it runs once per candidate per example)
    and your beefiest local model for reflection_model (it runs once per iteration).
    """
    print(f"Number of failures considered: {len(failures)}")
    def evaluator(candidate_prompt: str, example: dict) -> float:
        input_text = example["input"]
        expected = example["expected_output"]

        with httpx.Client(timeout=120.0) as client:
            resp = client.post("http://localhost:11434/api/chat", json={
                "model": task_model,
                "messages": [
                    {"role": "system", "content": candidate_prompt},
                    {"role": "user",   "content": input_text},
                ],
                "stream": False,
            })
            resp.raise_for_status()
            actual = resp.json().get("message", {}).get("content", "").strip()

        # These oa.log lines feed directly into GEPA's reflection LLM as ASI.
        # The more informative they are, the better the evolved prompt will be.
        oa.log(f"Input: {input_text}")
        oa.log(f"Expected: {expected}")
        oa.log(f"Got: {actual}")

        return 1.0 if actual.strip() == expected.strip() else 0.0

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(
        None,
        lambda: optimize_anything(
            seed_candidate=original_prompt,
            evaluator=evaluator,
            dataset=failures,
            objective=(
                "Improve the system prompt so the model output exactly matches "
                "the expected output for each example, fixing both formatting and reasoning gaps."
            ),
            background=(
                "This is a task-specific system prompt. "
                "Preserve all template variables (e.g. {input}, {{text}}) verbatim. "
                "Do not add markdown fences or preamble to the output prompt."
            ),
            config=GEPAConfig(
                engine=EngineConfig(max_candidate_proposals=4),
                reflection=ReflectionConfig(
                    reflection_lm=f"ollama/{reflection_model}",
                ),
            ),
        ),
    )

    return result.best_candidate


@activity.defn
def store_optimized_prompt(run_id: str, original: str, optimized: str, source_model: str) -> str:
    db = SessionLocal()
    try:
        prompt_version = PromptVersion(
            run_id=run_id,
            original_prompt=original,
            optimized_prompt=optimized,
            source_model=source_model,
        )
        db.add(prompt_version)
        db.commit()
        return prompt_version.id
    finally:
        db.close()
