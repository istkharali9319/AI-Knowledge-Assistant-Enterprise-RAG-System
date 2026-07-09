from __future__ import annotations

from agents.state import AgentState
from core.config import get_settings
from core.llm import get_llm_client, get_model_name
from core.logging import get_logger
from rag.prompts.templates import CLASSIFY_PROMPT

logger = get_logger(__name__)
settings = get_settings()


async def classify_question(state: AgentState) -> AgentState:
    """Classify whether the question needs document retrieval."""
    client = get_llm_client()

    try:
        response = await client.chat.completions.create(
            model=get_model_name(),
            messages=[
                {
                    "role": "user",
                    "content": CLASSIFY_PROMPT.format(question=state["question"]),
                }
            ],
            temperature=0.0,
            max_tokens=20,
        )
        classification = response.choices[0].message.content.strip().upper()
        valid = {"RETRIEVAL_NEEDED", "GENERAL_CONVERSATION", "CLARIFICATION", "FOLLOW_UP"}
        question_type = classification if classification in valid else "RETRIEVAL_NEEDED"
    except Exception as exc:
        logger.warning("classify_failed", error=str(exc))
        question_type = "RETRIEVAL_NEEDED"

    logger.debug("question_classified", type=question_type, question=state["question"][:80])
    return {**state, "question_type": question_type}
