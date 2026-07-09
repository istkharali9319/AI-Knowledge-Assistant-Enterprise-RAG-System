from __future__ import annotations

import json

from agents.state import AgentState
from core.config import get_settings
from core.llm import get_llm_client, get_model_name
from core.logging import get_logger
from rag.prompts.templates import CRITIC_PROMPT

logger = get_logger(__name__)
settings = get_settings()


async def critic_node(state: AgentState) -> AgentState:
    """Evaluate the generated answer. Flag if more context is needed."""
    client = get_llm_client()
    docs = state.get("reranked_docs", [])

    if not docs:
        return {**state, "critic_result": {}, "needs_more_context": False}

    context_snippet = "\n".join(
        d.get("metadata", {}).get("text", "")[:200] for d in docs[:3]
    )

    try:
        response = await client.chat.completions.create(
            model=get_model_name(),
            messages=[
                {
                    "role": "user",
                    "content": CRITIC_PROMPT.format(
                        question=state["question"],
                        answer=state.get("answer", ""),
                        context=context_snippet,
                    ),
                }
            ],
            temperature=0.0,
            max_tokens=200,
        )
        raw = response.choices[0].message.content or "{}"
        # Extract JSON even if model wraps it in markdown fences
        import re as _re
        json_match = _re.search(r'\{[^{}]+\}', raw, _re.DOTALL)
        critic_result = json.loads(json_match.group()) if json_match else {}
    except Exception as exc:
        logger.warning("critic_failed", error=str(exc))
        critic_result = {"faithful": True, "complete": True, "hallucination": False, "needs_more_context": False}

    needs_more = (
        not critic_result.get("complete", True)
        and state.get("retrieval_attempts", 0) < 2
    )

    logger.debug("critic_result", result=critic_result, needs_more=needs_more)
    return {**state, "critic_result": critic_result, "needs_more_context": needs_more}
