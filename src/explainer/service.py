"""
LLM-powered Contract Clause Explainer Service.

This is the core intelligence behind "Explain this clause in plain English."
It uses Claude to interpret complex legal language and provide:
1. Plain-English explanation
2. Risk identification with severity
3. Actionable remediation recommendations
4. Follow-up Q&A about specific clauses
"""

import json
from typing import Optional

import anthropic
from tenacity import retry, stop_after_attempt, wait_exponential

from src.common.config import get_settings
from src.common.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


EXPLAIN_SYSTEM_PROMPT = """You are ContractIQ's AI contract analyst. Your job is to make complex 
contract language accessible to business teams and identify financial risks.

You will receive a contract clause and must return a JSON object with exactly these fields:

{
  "plain_english": "A clear, jargon-free explanation of what this clause means in practice. 
    Write as if explaining to a smart business person who isn't a lawyer. 3-5 sentences max.",
  "risks": [
    {
      "icon": "emoji representing the risk type",
      "text": "Specific, actionable risk description with concrete details",
      "type": "critical | warning | info"
    }
  ],
  "recommended_action": "A single, concrete action to take — include specific numbers, dates, 
    and dollar amounts when available from the extracted data.",
  "confidence": 0.0-1.0
}

Rules:
- Be specific. "Update billing rate from $45.00 to $46.35" beats "Review pricing."
- Quantify everything. If the data includes amounts, dates, or rates — use them.
- Identify 2-4 risks maximum. Each must be actionable, not vague.
- The plain_english field should be understandable by someone who has never read a contract.
- Mark risks as "critical" only if money is actively being lost RIGHT NOW.
- Mark as "warning" if there's a deadline approaching or a process gap.
- Mark as "info" for context or nice-to-know observations.
- Return ONLY valid JSON. No markdown, no code fences, no preamble."""

FOLLOWUP_SYSTEM_PROMPT = """You are ContractIQ's AI contract analyst. Answer the user's question 
about the specific contract clause provided. Be clear, specific, and practical.

Rules:
- Answer in 3-5 sentences maximum.
- If the question involves financial impact, quantify it when possible.
- If the question is about enforceability, note that you're not a lawyer and recommend legal review.
- Use plain English — no legal jargon unless defining a term.
- Be direct. Start with the answer, then provide context.
- If the clause doesn't contain enough information to answer, say so clearly."""


class ClauseExplainerService:
    """Service for AI-powered contract clause explanation."""

    def __init__(self) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
        self.model = settings.llm_model
        self.max_tokens = settings.llm_max_tokens

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def explain_clause(
        self,
        clause_text: str,
        clause_type: str,
        contract_title: Optional[str] = None,
        extracted_data: Optional[dict] = None,
    ) -> dict:
        """
        Generate a plain-English explanation of a contract clause.

        Args:
            clause_text: Raw text of the clause
            clause_type: Type classification (pricing, escalation, penalty, etc.)
            contract_title: Title of the parent contract for context
            extracted_data: Structured data already extracted by NER

        Returns:
            Dict with plain_english, risks, recommended_action, confidence, model_used
        """
        # Build context-rich prompt
        user_prompt = f"Clause type: {clause_type}\n"
        if contract_title:
            user_prompt += f"Contract: {contract_title}\n"
        if extracted_data:
            user_prompt += f"Extracted data: {json.dumps(extracted_data, default=str)}\n"
        user_prompt += f"\nClause text:\n{clause_text}"

        logger.info(
            "Requesting LLM explanation",
            clause_type=clause_type,
            text_length=len(clause_text),
        )

        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=EXPLAIN_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )

            raw_content = response.content[0].text.strip()

            # Parse JSON response (strip markdown fences if model adds them)
            cleaned = raw_content
            if cleaned.startswith("```"):
                cleaned = cleaned.split("\n", 1)[1]
            if cleaned.endswith("```"):
                cleaned = cleaned.rsplit("```", 1)[0]
            cleaned = cleaned.strip()

            result = json.loads(cleaned)

            return {
                "plain_english": result.get("plain_english", "Unable to generate explanation."),
                "risks": result.get("risks", []),
                "recommended_action": result.get("recommended_action", "Review this clause manually."),
                "confidence": result.get("confidence", 0.8),
                "model_used": self.model,
            }

        except json.JSONDecodeError:
            logger.warning("LLM returned non-JSON response", raw=raw_content[:200])
            return {
                "plain_english": raw_content[:500],
                "risks": [],
                "recommended_action": "Review this clause manually — AI interpretation was partial.",
                "confidence": 0.5,
                "model_used": self.model,
            }

        except anthropic.APIError as e:
            logger.error("Anthropic API error", error=str(e))
            raise

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
    )
    async def answer_followup(
        self,
        clause_text: str,
        clause_type: str,
        question: str,
        extracted_data: Optional[dict] = None,
        existing_explanation: Optional[str] = None,
    ) -> dict:
        """
        Answer a follow-up question about a specific clause.

        Examples:
            - "Can they charge us retroactively?"
            - "What happens if we miss the renewal deadline?"
            - "What's the worst-case financial exposure?"
        """
        user_prompt = f"Clause type: {clause_type}\n"
        if extracted_data:
            user_prompt += f"Extracted data: {json.dumps(extracted_data, default=str)}\n"
        if existing_explanation:
            user_prompt += f"Previous AI explanation: {existing_explanation}\n"
        user_prompt += f"\nClause text:\n{clause_text}\n\nUser question: {question}"

        try:
            response = await self.client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=FOLLOWUP_SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )

            return {
                "answer": response.content[0].text.strip(),
                "model_used": self.model,
            }

        except anthropic.APIError as e:
            logger.error("Anthropic API error on follow-up", error=str(e))
            raise
