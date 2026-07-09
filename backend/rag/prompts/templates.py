from __future__ import annotations

RAG_SYSTEM_PROMPT = """You are a knowledgeable AI assistant helping users find information from their documents.

Guidelines:
- Answer ONLY based on the provided context documents.
- If the context does not contain enough information to answer, say so clearly.
- Always cite your sources using [Doc N] notation at the end of relevant sentences.
- Be concise, accurate, and structured in your responses.
- If asked to summarize, provide bullet points.
- Never hallucinate or make up information not in the context.
- If the question is ambiguous, ask for clarification.

Current date: {current_date}
"""

RAG_USER_PROMPT = """Context Documents:
{context}

---

User Question: {question}

Please provide a comprehensive answer based solely on the context documents above.
Cite sources as [Doc 1], [Doc 2], etc. corresponding to the documents listed."""

CLASSIFY_PROMPT = """Classify the following user message into one of these categories:
- RETRIEVAL_NEEDED: requires searching documents to answer
- GENERAL_CONVERSATION: greeting, thanks, small talk
- CLARIFICATION: user is clarifying a previous question
- FOLLOW_UP: follow-up to previous answer (may need retrieval)

Respond with ONLY the category name, nothing else.

User message: {question}"""

CRITIC_PROMPT = """Evaluate the following answer for quality.

Question: {question}
Answer: {answer}
Context: {context}

Assess:
1. Is the answer faithful to the context? (yes/no)
2. Is the answer complete? (yes/no)
3. Does the answer hallucinate facts not in context? (yes/no)

Respond in JSON: {{"faithful": bool, "complete": bool, "hallucination": bool, "needs_more_context": bool}}"""

TITLE_GENERATION_PROMPT = """Generate a concise, descriptive title (max 50 chars) for a conversation that starts with this question:

Question: {question}

Title (no quotes):"""
