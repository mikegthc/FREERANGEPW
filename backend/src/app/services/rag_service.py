import asyncio
import re
import unicodedata
from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from typing import Any, cast

import aioboto3
from jinja2 import Template
from langfuse import get_client as get_langfuse_client
from langfuse import observe
from loguru import logger
from types_aiobotocore_bedrock_agent import (
    AgentsforBedrockClient,
)
from types_aiobotocore_bedrock_agent_runtime import (
    AgentsforBedrockRuntimeClient,
)
from types_aiobotocore_bedrock_agent_runtime.type_defs import RetrieveResponseTypeDef

from src.app.core.config import settings
from src.app.core.utils.circuit_breaker import CircuitBreaker
from src.app.services.ai_service import AIService

# Constants
CIRCUIT_BREAKER_TIMEOUT = 90.0  # seconds - Bedrock can be slow
MAX_NUMBER_OF_RAG_RESULTS = 5


class KnowledgeBaseRegistry:
    """Caches name → knowledgeBaseId by querying the bedrock-agent control plane."""

    def __init__(self, session: aioboto3.Session) -> None:
        self._session = session
        self._kb_by_name: dict[str, str] = {}

    @asynccontextmanager
    async def _client(self) -> AsyncGenerator[AgentsforBedrockClient]:
        async with self._session.client("bedrock-agent") as c:
            yield c

    async def refresh(self) -> None:
        """Fetch all KBs once and build an index by name (lowercased)."""
        self._kb_by_name.clear()
        async with self._client() as client:
            paginator = client.get_paginator("list_knowledge_bases")
            # Async paginate through all KBs
            async for page in paginator.paginate(PaginationConfig={"PageSize": 50}):
                for kb in page.get("knowledgeBaseSummaries", []):
                    kb_id = kb.get("knowledgeBaseId")
                    name = (kb.get("name") or "").strip()
                    status = kb.get("status")
                    if not kb_id or not name:
                        continue
                    # Usually you'd only want ACTIVE KBs.
                    if status == "ACTIVE":
                        self._kb_by_name[name.lower()] = kb_id

    async def get_id(self, name: str) -> str | None:
        """Resolve a KB id by its name (case-insensitive).

        Refreshes if needed.
        """
        kb_id = self._kb_by_name.get(name.lower())
        if kb_id:
            return kb_id
        # Not found in cache—refresh and try again
        await self.refresh()
        return self._kb_by_name.get(name.lower())

    async def get_all_kb_names(self) -> list[str]:
        """Get a list of all knowledge base names."""
        if not self._kb_by_name:
            await self.refresh()
        return list(self._kb_by_name.keys())


class RAGService:
    """Thin wrapper around aioboto3 for the app's RAG needs."""

    _session: aioboto3.Session

    def __init__(self, worker_ctx: Mapping[str, Any] | None = None) -> None:

        # aioboto3 Session lets multiple clients share a TCP pool
        self._session = aioboto3.Session(
            aws_access_key_id=settings.BEDROCK_ACCESS_KEY_ID,
            aws_secret_access_key=settings.BEDROCK_SECRET_ACCESS_KEY,
            region_name=settings.BEDROCK_REGION,
        )

        # Pre‑build options used for every client
        self._client_opts: dict = {
            "service_name": "bedrock-agent-runtime",
        }
        self._kb_registry = KnowledgeBaseRegistry(self._session)
        self._langfuse_client = get_langfuse_client()

        # Initialize circuit breaker for Bedrock RAG API protection
        self.circuit_breaker = cast(
            CircuitBreaker,
            (
                worker_ctx.get("bedrock_rag_circuit")
                if worker_ctx and "bedrock_rag_circuit" in worker_ctx
                else CircuitBreaker(
                    "bedrock-rag", failure_threshold=3, recovery_timeout=120, timeout=CIRCUIT_BREAKER_TIMEOUT
                )
            ),
        )
        logger.info(f"Initialized RAGService with circuit breaker: {self.circuit_breaker.name}")

    # ----------------------------------------------------------------------- #
    # Internal helper: yields an open Bedrock client and closes it afterwards #
    # ----------------------------------------------------------------------- #
    @asynccontextmanager
    async def _client(self) -> AsyncGenerator[AgentsforBedrockRuntimeClient]:
        async with self._session.client(**self._client_opts) as rag_client:
            yield rag_client

    async def resolve_kb_id(self, kb_name: str) -> str | None:
        """Resolve KB id from a human-readable name like 'KRANKEN/private_krankenversicherung'."""
        return await self._kb_registry.get_id(kb_name)

    async def resolve_kb_to_use(
        self, query: str, openai_service: AIService
    ) -> str | None:
        """Given a query, decide which knowledge base to use (by name)."""
        kb_names = await self._kb_registry.get_all_kb_names()
        if not kb_names:
            return None

        lf_prompt = self._langfuse_client.get_prompt("rag/resolve_knowledge_base")
        prompt = (
            Template(lf_prompt.get_langchain_prompt())
            .render(kb_names=", ".join(kb_names), query=query)
            .strip()
        )

        response = await openai_service.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
        )
        chosen_kb_name = response.choices[0].message.content
        if chosen_kb_name in kb_names:
            logger.info(f"Resolved Knowledge base name '{chosen_kb_name}' for query '{query[:20]}...'")
            return chosen_kb_name
        return None

    async def rewrite_query_for_rag(
        self, query: str, openai_service: AIService
    ) -> list[str]:
        """Rewrite the user query to be more suitable for RAG retrieval."""
        lf_prompt = self._langfuse_client.get_prompt("rag/rewrite_queries")
        prompt = Template(lf_prompt.get_langchain_prompt()).render(query=query).strip()
        response = await openai_service.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
        )
        rewritten_queries = (
            response.choices[0].message.content.splitlines()
            if response.choices[0].message.content
            else []
        )
        rewritten_queries = [q.strip() for q in rewritten_queries if q.strip()]
        for q in rewritten_queries:
            logger.info(f"Rewritten RAG query as: {q}")
        return rewritten_queries

    # ------------------------------------------------------------------ #
    # Public helpers.                                                    #
    # ------------------------------------------------------------------ #
    async def _execute_retrieve(
        self, kb_id: str, query_text: str, k: int
    ) -> RetrieveResponseTypeDef:
        """Execute the Bedrock retrieve call.

        This method is separated to allow circuit breaker wrapping.
        """
        async with self._client() as rag_client:
            return await rag_client.retrieve(
                knowledgeBaseId=kb_id,
                retrievalConfiguration={
                    "vectorSearchConfiguration": {"numberOfResults": int(k)}
                },
                retrievalQuery={"text": query_text or ""},
            )

    @observe(name="retrieve_from_rag", as_type="retriever")
    async def retrieve_rag(
        self, query_text: str, kb: str, k: int = 5
    ) -> list[dict[str, str | float | None]]:
        # If `kb` looks like a short alphanumeric id, use directly; otherwise treat as name
        kb_id = kb
        if len(kb) != 10:  # your IDs look 10 chars in your sample, adjust if needed
            kb_id = await self.resolve_kb_id(kb) or ""

        if not kb_id:
            raise ValueError(f"Knowledge base not found: {kb!r}")
        try:
            # Execute with circuit breaker protection
            resp = await self.circuit_breaker.execute(
                self._execute_retrieve, kb_id, query_text, k
            )
            results = []
            for r in resp.get("retrievalResults", []):
                score = r.get("score")
                text = (r.get("content") or {}).get("text", "") or ""
                results.append({"score": score, "text": text.strip()})
            return results
        except Exception as e:
            error_str = str(e).lower()
            if "circuit" in error_str and "open" in error_str:
                logger.warning(f"Bedrock RAG circuit breaker open: {str(e)}")
            else:
                logger.error(f"Bedrock retrieve error: {e}")
            return []

    @observe(name="retrieve_all_from_rag", as_type="retriever")
    async def retrieve(
        self, query_text: str, ai_service: AIService
    ) -> list[dict[str, str | float | None]]:
        kb_name = await self.resolve_kb_to_use(query_text, ai_service)
        if not kb_name:
            raise ValueError("No suitable knowledge base found for the query")

        rewritten_queries = await self.rewrite_query_for_rag(query_text, ai_service)
        results: list[dict[str, str | float | None]] = []

        # Kick off all tasks concurrently
        tasks = [
            asyncio.create_task(self.retrieve_rag(rq, kb=kb_name, k=5))
            for rq in rewritten_queries
        ]

        # Wait for all to finish (won’t raise on first error)
        results_nested = await asyncio.gather(*tasks, return_exceptions=True)

        # Flatten + skip failures (your retrieve_rag already catches most errors and returns [])
        for idx, item in enumerate(results_nested):
            if isinstance(item, BaseException):
                logger.exception(
                    f"RAG subquery failed: {rewritten_queries[idx]!r}", exc_info=item
                )
                continue
            results.extend(item)

        results = dedupe_results_by_text(results)
        results.sort(key=lambda r: (r.get("score") or 0), reverse=True)
        return results[:MAX_NUMBER_OF_RAG_RESULTS]


def _normalize_text(s: str) -> str:
    # normalize accents, collapse whitespace, trim
    s = unicodedata.normalize("NFKC", s or "")
    s = s.strip().lower()
    s = re.sub(r"\s+", " ", s)
    return s


def dedupe_results_by_text(results: list[dict]) -> list[dict]:
    """Keep one item per unique normalized text; prefer the highest score."""
    best_by_text: dict[str, dict] = {}
    for r in results:
        key = _normalize_text(r.get("text", ""))
        if not key:
            continue
        cur_best = best_by_text.get(key)
        if cur_best is None or (r.get("score") or 0) > (cur_best.get("score") or 0):
            best_by_text[key] = r
    return list(best_by_text.values())
