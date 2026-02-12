"""Keyword placement analyzer.

This module contains the KeywordPlacementAnalyzer class for AI-based keyword placement analysis and suggestions.
"""

import re
from collections.abc import Mapping
from typing import Any

import numpy as np
import numpy.typing as npt
from langfuse import observe
from loguru import logger
from pydantic import BaseModel, Field

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.core.worker.constants import HTTP_TIMEOUT
from src.app.services.ai_service import AIService


class KeywordPlacementAnalyzer:
    """Analyzes and suggests keyword placements for headings in a page.

    Uses OpenAI's AI capabilities with proper circuit breaker and timeout handling.
    """

    def __init__(self, worker_ctx: Mapping[str, Any] | None = None) -> None:
        """Initialize the analyzer with OpenAI service and circuit breakers.

        Args:
            worker_ctx: Optional worker context for resource sharing
        """
        # Use AIService from context if available
        if worker_ctx and "ai_service" in worker_ctx:
            self.ai_service = worker_ctx["ai_service"]
        else:
            self.ai_service = AIService()

        # Database circuit breaker for database operations
        self.db_circuit = CircuitBreaker(
            name="db-keyword-placement", failure_threshold=5, recovery_timeout=30, timeout=30
        )

    @staticmethod
    def _clean_heading_text(raw: str) -> str:
        """Strip heading level prefix and soft-hyphen characters for embedding."""
        text = re.sub(r"^h[1-6]:", "", raw).strip()
        text = text.replace("\xad", "")
        return text

    @staticmethod
    def _extract_heading_level(raw: str) -> str:
        """Return heading level like 'H1', 'H2', ...; defaults to 'H2' if not found."""
        m = re.match(r"^(h[1-6]):", raw.lower())
        return m.group(1).upper() if m else "H2"

    @staticmethod
    def _cosine_sim_matrix(
        a: npt.NDArray[np.floating[Any]], b: npt.NDArray[np.floating[Any]]
    ) -> npt.NDArray[np.floating[Any]]:
        """Compute cosine similarity matrix between two 2-D embedding arrays.

        Args:
            a: shape (num_a, dim)
            b: shape (num_b, dim)

        Returns:
            Matrix of shape (num_a, num_b)
        """
        a_norms = np.linalg.norm(a, axis=1, keepdims=True)
        b_norms = np.linalg.norm(b, axis=1, keepdims=True)
        a_norms = np.where(a_norms == 0, 1, a_norms)
        b_norms = np.where(b_norms == 0, 1, b_norms)
        return (a / a_norms) @ (b / b_norms).T

    async def _get_embeddings(self, texts: list[str]) -> npt.NDArray[np.floating[Any]]:
        """Get embeddings for a list of texts via AIService.

        Args:
            texts: Texts to embed (newlines are replaced with spaces).

        Returns:
            numpy array of shape (len(texts), embedding_dim)
        """
        inputs = [t.replace("\n", " ") for t in texts]
        response = await self.ai_service.create_embedding(inputs)
        return np.array([item.embedding for item in response.data])

    @observe(name="analyze_keyword_placements", as_type="generation")
    async def analyze_keyword_placements(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
        only_missing: bool = False,
        tracked_page_url: str | None = None,
        language: str | None = None,
        focus_keyword: str | None = None,
        focus_keyword_intents: str | None = None,  # 0-3
        timeout: float = HTTP_TIMEOUT,
    ) -> list[dict[str, Any]]:
        """Analyze keyword placements in headlines.

        Tries embedding-based cosine similarity first (faster, cheaper).
        Falls back to LLM-based analysis on failure.

        Args:
            keywords: list of tuples (keyword_text, keyword_id)
            headings: list of tuples (heading_text, heading_id)
            only_missing: whether to include only missing keywords
            tracked_page_url: optional page URL for context
            language: language code (e.g. "de")
            focus_keyword: optional primary keyword for the page
            focus_keyword_intents: optional intent code for the focus keyword
            timeout: API call timeout in seconds (defaults to HTTP_TIMEOUT)

        Returns:
            list of keyword placement suggestions
        """
        # Validate inputs
        if not keywords:
            logger.warning("No keywords provided for placement analysis")
            return []

        if not headings:
            logger.warning("No headings provided for placement analysis")
            return []

        logger.debug(f"Analyzing {len(keywords)} keywords for {len(headings)} headings")

        # Try embedding-based approach first
        try:
            logger.info("Using embedding-based keyword placement")
            return await self.analyze_keyword_placements_embedding(keywords, headings)
        except Exception as e:
            logger.warning(
                f"Embedding-based placement failed: {e}. Falling back to LLM-based analysis."
            )

        # Fallback: LLM-based analysis
        return await self._analyze_with_llm(
            keywords=keywords,
            headings=headings,
            only_missing=only_missing,
            tracked_page_url=tracked_page_url,
            language=language,
            focus_keyword=focus_keyword,
            focus_keyword_intents=focus_keyword_intents,
            timeout=timeout,
        )

    async def _analyze_with_llm(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
        only_missing: bool = False,
        tracked_page_url: str | None = None,
        language: str | None = None,
        focus_keyword: str | None = None,
        focus_keyword_intents: str | None = None,
        timeout: float = HTTP_TIMEOUT,
    ) -> list[dict[str, Any]]:
        """Analyze keyword placements using LLM calls (backup method).

        Args:
            keywords: list of tuples (keyword_text, keyword_id)
            headings: list of tuples (heading_text, heading_id)
            only_missing: whether to include only missing keywords
            tracked_page_url: optional page URL for context
            language: language code
            focus_keyword: optional primary keyword
            focus_keyword_intents: optional intent code
            timeout: API call timeout in seconds

        Returns:
            list of keyword placement suggestions
        """
        prompt = self._build_analysis_prompt(
            keywords,
            headings,
            only_missing,
            tracked_page_url=tracked_page_url,
            language=language,
            focus_keyword=focus_keyword,
            focus_keyword_intents=focus_keyword_intents,
        )
        try:
            if self.ai_service.client is None:
                raise ValueError("OpenAI client is not initialized. Check if OPENAI_API_KEY is set.")

            logger.info(f"Making OpenAI API call for keyword placement analysis with timeout of {timeout}s")

            try:
                logger.info("Using OpenAI API with 10k token limit")
                response = await self.ai_service.create_response(
                    system_prompt=prompt,
                    model=settings.OPENAI_MODEL_FOR_PLACEMENT,
                    temperature=0.1,
                    max_output_tokens=10000,
                    use_extraction_circuit=True,
                )
                content = response.choices[0].message.content
                logger.info("OpenAI API call with high token limit completed successfully")
            except Exception as e:
                logger.warning(f"Extended token API failed: {str(e)}. Falling back to standard chat completion.")
                response = await self.ai_service.create_chat_completion(
                    messages=[{"role": "user", "content": prompt}],
                    model=settings.OPENAI_MODEL,
                    temperature=0.1,
                    use_extraction_circuit=True,
                    max_tokens=4096,
                )
                content = response.choices[0].message.content
                logger.info("OpenAI API call completed successfully using fallback method")

            content = self._clean_response_content(content)
            return self._parse_ai_response(content)

        except TimeoutError:
            logger.error(f"OpenAI API call timed out after {timeout}s")
            raise TimeoutError(f"OpenAI API timeout after {timeout} seconds")
        except Exception as e:
            error_type = type(e).__name__
            logger.error(f"Error in keyword placement analysis: {error_type}: {str(e)}")

            if "Circuit" in error_type or "Circuit" in str(e):
                raise RuntimeError(f"OpenAI service unavailable: {str(e)}")

            if "Rate" in error_type or "rate limit" in str(e).lower():
                logger.warning("Rate limit exceeded for OpenAI API")
                raise RuntimeError("OpenAI rate limit exceeded. Please try again in a few minutes.")

            raise RuntimeError(f"Failed to analyze keyword placements: {str(e)}")

    @observe(name="analyze_keyword_placements_embedding", as_type="generation")
    async def analyze_keyword_placements_embedding(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
    ) -> list[dict[str, Any]]:
        """Analyze keyword placements using embedding cosine similarity.

        Uses OpenAI embeddings to compute semantic similarity between headings
        and keywords, then greedily assigns keywords to the best-matching
        heading while respecting a per-heading capacity cap.

        Args:
            keywords: list of tuples (keyword_text, keyword_id)
            headings: list of tuples (heading_text, heading_id)

        Returns:
            list of keyword placement suggestions (same format as LLM method)
        """
        heading_texts = [self._clean_heading_text(h[0]) for h in headings]
        heading_ids = [int(h[1]) for h in headings]

        keyword_texts = [k[0] for k in keywords]
        keyword_ids = [int(k[1]) for k in keywords]

        logger.info(
            f"Computing embeddings for {len(heading_texts)} headings and {len(keyword_texts)} keywords"
        )

        # Get embeddings via AIService (uses circuit breaker, retries, mock support)
        heading_embeddings = await self._get_embeddings(heading_texts)
        keyword_embeddings = await self._get_embeddings(keyword_texts)

        # Cosine similarity: shape (num_headings, num_keywords)
        sim_matrix = self._cosine_sim_matrix(heading_embeddings, keyword_embeddings)

        num_keywords = len(keyword_ids)
        max_per_heading = max(1, int(0.1 * num_keywords))
        logger.debug(f"Max keywords per heading: {max_per_heading}")

        # Greedy assignment: process keywords ordered by their best similarity (desc)
        best_sim_per_keyword = sim_matrix.max(axis=0)
        keyword_order = np.argsort(-best_sim_per_keyword)

        assignments: dict[int, list[int]] = {hid: [] for hid in heading_ids}

        for k_idx in keyword_order:
            kw_id = keyword_ids[k_idx]
            sims_to_headings = sim_matrix[:, k_idx]
            heading_order = np.argsort(-sims_to_headings)

            for h_idx in heading_order:
                hid = heading_ids[h_idx]
                if len(assignments[hid]) < max_per_heading:
                    assignments[hid].append(kw_id)
                    break
            else:
                logger.warning(
                    f"Could not assign keyword {kw_id} ('{keyword_texts[k_idx]}') "
                    "within capacity constraints"
                )

        # Build result in the same format as the LLM method
        results: list[dict[str, Any]] = []
        for _raw_heading, headline_id in headings:
            headline_id = int(headline_id)
            results.append(
                {
                    "headline_id": headline_id,
                    "suggestions": assignments.get(headline_id, []),
                }
            )

        assigned_count = sum(len(v) for v in assignments.values())
        logger.info(
            f"Embedding placement assigned {assigned_count}/{num_keywords} keywords "
            f"across {len(heading_ids)} headings"
        )
        return results

    def _build_analysis_prompt(
        self,
        keywords: list[tuple[str, int]],
        headings: list[tuple[str, int]],
        only_missing: bool,
        tracked_page_url: str | None = None,
        language: str | None = "de",
        focus_keyword: str | None = None,
        focus_keyword_intents: str | None = None,  # 0-3
    ) -> str:
        """Build the prompt for OpenAI API based on keywords and headings.

        Args:
            keywords: list of tuples (keyword_text, keyword_id), sorted by SEO value (highest first)
            headings: list of tuples (heading_text, heading_id), sorted by page order; heading_text includes level (H1-H6)
            only_missing: whether to include only missing keywords (downstream logic decides what is "missing")
            page_url: optional page URL (helps infer page intent / context)
            focus_keyword: optional primary keyword for the page
            focus_keyword_intent: optional intent code for the focus keyword (0-3)

        Returns:
            Prompt string for OpenAI API
        """

        # Optional context block (only included if provided)
        context_lines = []
        if tracked_page_url:
            context_lines.append(f"- Page URL: {tracked_page_url}")
        if focus_keyword:
            context_lines.append(f"- Focus Keyword: {focus_keyword}")
        if focus_keyword_intents is not None:
            context_lines.append(
                f"- Focus Keyword Intent (0-3): {", ".join(focus_keyword_intents)}"
            )

        context_block = ""
        if context_lines:
            context_block = "PAGE CONTEXT:\n" + "\n".join(context_lines) + "\n\n"

        # Preserve your existing behavior for only_missing
        optional_block = (
            "- Re-using the same keywords for different headlines is allowed ONLY if it is logically justified "
            "by distinct subtopics and you keep repetition low. Prefer ONE primary placement per keyword.\n"
            "- Make sure every headline has at least 1 suggestion.\n"
            if not only_missing
            else ""
        )

        return f"""You are an expert Senior SEO Manager optimizing for {language}-language search.
You are mapping researched SEO keywords to webpage headlines for Allianz brand and products.

You are given:
- HEADLINES as tuples (headline_text, headline_id), sorted by occurrence on the page. Headline text is labeled with its level (H1-H6).
- KEYWORDS as tuples (keyword_text, keyword_id), sorted by SEO value (highest priority first).

{context_block}WORKFLOW (do this internally, but do NOT output intermediate steps):
1) Infer keyword intent code(s) for each keyword (use only for decision-making; do not output it):
   0 = Navigational (brand, company pages)
   1 = Informational (how-to, definitions, research)
   2 = Commercial (comparisons, reviews, evaluation)
   3 = Transactional (buy, signup, apply, request quote)

2) Distribute keywords to headlines (final output is only the mapping lines):
   - Match keyword meaning and intent to the most semantically relevant headline and the likely page intent.
   - Cluster closely related keywords under the same headline when they represent the same subtopic.
   - Secondary-intent keywords are acceptable if they expand topical coverage without changing the subtopic.
   - Do NOT rewrite, paraphrase, or "improve" any headline text (headlines are fixed).
   - Prefer assigning each keyword to ONE primary headline. Re-use a keyword only when it serves clearly distinct subtopics
     or is necessary to provide coverage across the page (keep repetition minimal).
   - Balance distribution: avoid concentrating too many keywords in a single headline (aim that no headline exceeds ~15–20%
     of total provided keywords, unless the page has very few headlines and this is impossible).
   - Respect hierarchy:
     * Prioritize higher-value keywords for higher-level headlines (H1/H2).
     * Assign informational keywords to question-based headlines when relevant.
     * Match coverage/benefit keywords to benefit-focused headlines.
   - For any headline level lower than H2 (H3, H4, H5, H6), output MAX 3 keyword suggestions.
   - Reject keywords fundamentally misaligned with the page purpose by not assigning them anywhere.

OUTPUT FORMAT (strict):
headline_id; keyword_id1, keyword_id2, keyword_id3, ...

IMPORTANT OUTPUT RULES:
- Output ONLY the mapping lines in the specified format. No section headers. No explanations. No commentary.
- Output keyword IDs ONLY (never keyword text).
- Do not apply markdown or HTML. No code fences. No code tags, e.g.```, or ```python or ```json tags. Just plain text.
- Do not leave out any given headlines. Output MUST have exactly the same number of lines as HEADLINES.
{optional_block}---------------------
HEADLINES: {headings}
KEYWORDS: {keywords}
"""

    def _clean_response_content(self, content: str) -> str:
        """Clean up the response content by removing markdown code blocks.

        Args:
            content: Raw response content

        Returns:
            Cleaned content
        """
        # Remove markdown code block indicators
        lines = content.split("\n")
        cleaned_lines = []
        skip_current_line = False

        for line in lines:
            # Skip if this line contains only the code block marker
            if line.strip() == "```":
                skip_current_line = True
                continue

            # Skip if this line starts a language-specific block
            if line.strip().startswith("```") and len(line.strip()) > 3:
                skip_current_line = True
                continue

            if not skip_current_line:
                cleaned_lines.append(line)
            else:
                skip_current_line = False

        return "\n".join(cleaned_lines)

    def _parse_ai_response(self, content: str) -> list[dict[str, Any]]:
        """Parse the AI response into structured keyword placement suggestions.

        Args:
            content: Raw AI response text

        Returns:
            list of structured suggestions with headline_id and suggestions list
        """
        if not content or not content.strip():
            logger.warning("Empty content received from AI response")
            return []

        recommendations = content.split("\n")
        result = []

        # Track statistics for logging
        total_lines = len(recommendations)
        processed_lines = 0
        skipped_lines = 0

        for rec in recommendations:
            processed_lines += 1

            # Skip empty lines and markdown code block markers
            if not rec.strip() or rec.strip() == "```":
                skipped_lines += 1
                continue

            if ";" in rec:
                parts = rec.split(";")
                headline_id_str = parts[0].strip()

                # Convert headline_id to integer
                try:
                    headline_id = int(headline_id_str)
                except ValueError:
                    logger.warning(f"Invalid headline ID: {headline_id_str}, skipping")
                    skipped_lines += 1
                    continue

                # Process suggestions
                suggestions = []
                if len(parts) > 1 and parts[1].strip():
                    for kw_id_str in parts[1].split(","):
                        kw_id_str = kw_id_str.strip()
                        if kw_id_str:
                            try:
                                kw_id = int(kw_id_str)
                                suggestions.append(kw_id)
                            except ValueError:
                                logger.warning(f"Invalid keyword ID: {kw_id_str}, skipping")

                # Add the parsed suggestion
                result.append({"headline_id": headline_id, "suggestions": suggestions})
            else:
                # Line doesn't match expected format
                skipped_lines += 1
                logger.warning(f"Unexpected format in line #{processed_lines}: {rec}")

        # Log summary of parsing results
        valid_lines = processed_lines - skipped_lines
        logger.info(f"Parsed {valid_lines} valid suggestions from {total_lines} lines, skipped {skipped_lines} lines")

        return result


# Define our own KeywordPlacementRequest class since it's not in the AI service
class KeywordPlacementRequest(BaseModel):
    """Request model for keyword placement suggestions."""

    keywords: list[dict[str, Any]] = Field(..., description="List of keywords with id, text, and score")
    headings: list[dict[str, Any]] = Field(..., description="List of headings with id, level, text, and position")
    focus_keyword: str = Field(..., description="The focus keyword for the page")
    content: str = Field(..., description="The page content")
    language: str = Field(..., description="The language code")
