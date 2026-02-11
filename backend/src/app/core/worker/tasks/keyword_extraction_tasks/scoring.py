"""Keyword scoring logic and dataclasses.

This module contains all the scoring-related functions and dataclasses for calculating keyword scores based on intent,
volume, difficulty, and other factors.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import numpy as np
from arq.connections import ArqRedis
from langfuse import observe
from loguru import logger
from sqlalchemy import func, select, update
from sqlalchemy.exc import SQLAlchemyError

from src.app.core.config import settings
from src.app.core.protocols.document import HasAnalysisMetadata
from src.app.core.utils.db_optimization import optimized_transaction_pattern
from src.app.core.utils.redis_helpers import update_task_status
from src.app.models.seo import BriefKeyword, Document, Keyword


def calculate_rankability(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """Rankability =

    100 * (   w_sim   * sim_norm +   w_intent* intent_norm +   w_kd    * kd_norm +   w_gap   * gap_norm ) / (w_sim +
    w_intent + w_kd + w_gap)
    """
    if row["kd"] is None or row["kd"] == 0:
        row["kd"] = 50.0  # Default KD if missing
    if any(metric is None for metric in row.values()):
        return None
    rankability_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
        "gap": weights["gap_w"] * (row["gap"] / 100),
        "kd": weights["kd_w"] * (1 - (row["kd"] / 100)),  # Inverted KD
    }
    divider = (
        weights["intent_w"]
        + weights["similarity_w"]
        + weights["kd_w"]
        + weights["gap_w"]
    )
    if divider <= 0.01:
        return None
    rankability_score = 100 * sum(rankability_contribs.values()) / divider
    return rankability_score


def calculate_opportunity(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """Opportunity =

    100 * (   w_sv    * sv_norm +   w_sim   * sim_norm +   w_intent* intent_norm +   w_gap   * gap_norm ) / (w_sv +
    w_sim + w_intent + w_gap)
    """
    # Allow sv_norm to be None, but no other metric
    if any(value is None for key, value in row.items() if key != "sv_norm"):
        return None

    opportunity_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
        "gap": weights["gap_w"] * (row["gap"] / 100),
    }

    divider = weights["intent_w"] + weights["similarity_w"] + weights["gap_w"]

    sv_norm = row.get("sv_norm")
    if sv_norm is not None:
        opportunity_contribs["sv"] = weights["sv_w"] * sv_norm
        divider += weights["sv_w"]

    if divider <= 0.01:
        return 0.0
    opportunity_score = 100 * sum(opportunity_contribs.values()) / divider
    return opportunity_score


def calculate_strategic_fit(
    row: dict[str, Any], weights: dict[str, float]
) -> float | None:
    """StrategicFit =

    100 * (   w_sim   * sim_norm +   w_intent* intent_norm ) / (w_sim + w_intent)
    """
    if any(metric is None for metric in row.values()):
        return None
    strategic_fit_contribs: dict[str, float] = {
        "intent": weights["intent_w"] * (row["intent"] / 100),
        "similarity": weights["similarity_w"] * (row["similarity"] / 100),
    }
    divider = weights["intent_w"] + weights["similarity_w"]
    if divider <= 0.01:
        return None
    strategic_fit_score = 100 * sum(strategic_fit_contribs.values()) / divider
    return strategic_fit_score


def normalize_weights(
    weights: Sequence[float], dims: int = 5
) -> list[float]:
    # dims: intent, sv, gap, similarity, kd
    if len(weights) != dims:
        raise ValueError(f"Expected {dims} weights, got {len(weights)}")

    cleaned = [max(0.0, float(w)) for w in weights]
    s = sum(cleaned)
    if s <= 0:
        # fallback: equal weights if user sends all zeros
        return [1.0 / dims] * dims
    return [w / s for w in cleaned]


def _as_set(x: Any) -> set[str]:
    if x is None:
        return set()
    if isinstance(x, str):
        return {str(v) for v in x}
    if isinstance(x, (list, tuple, set)):
        return {str(v) for v in x if v is not None}
    return {str(x)}


def intent_match(primary_intent: str | None, keyword_intent: str | None) -> float:
    p = _as_set(primary_intent)
    k = _as_set(keyword_intent)
    return 1.0 if (p and k and (p & k)) else 0.0


def volume_norm(volume: int | None) -> float | None:
    if volume is None:
        volume = 5
    # your current /6 normalization can exceed 1 if volume is huge; clamp
    v: float = np.log10(volume + 1) / 6.0
    return max(0.0, min(1.0, v))


def difficulty_norm(kd: float | None) -> float | None:
    if kd is None:
        return 0.5
    if kd == 0:
        return 0.5
    v = 1.0 - (kd / 100.0)
    return max(0.0, min(1.0, v))


def gap_flag(competitor_usage: dict | None) -> float:
    if not competitor_usage or not isinstance(competitor_usage, dict):
        return 0.0
    comp_usage = competitor_usage.get("competitor_usage", [])
    dom_usage = competitor_usage.get("domestic_usage", 0)
    return 1.0 if (comp_usage and any(comp_usage) and dom_usage == 0) else 0.0


@dataclass(frozen=True)
class KeywordScoringRow:
    brief_keyword_id: int
    keyword_id: int
    intent: Any
    volume: int | None
    competitor_usage: dict | None
    cosine_similarity: float | None
    kd: float | None  # 0..100 expected


@dataclass(frozen=True)
class KeywordScoringResult:
    brief_keyword_id: int
    score: float
    rankability_score: float | None
    opportunity_score: float | None
    strategic_fit_score: float | None
    # optionally include feature breakdown for UI/debug:
    intent_score: float
    volume_score: float | None
    gap_score: float
    similarity_score: float
    difficulty_score: float | None


def compute_scores(
    rows: Iterable[KeywordScoringRow],
    primary_intent: str | None,
    weights_raw: Sequence[float],
) -> list[KeywordScoringResult]:
    weights = normalize_weights(weights_raw)

    weights_dict = {
        "intent_w": weights[0],
        "sv_w": weights[1],
        "gap_w": weights[2],
        "similarity_w": weights[3],
        "kd_w": weights[4],
    }

    out: list[KeywordScoringResult] = []

    for r in rows:
        i = intent_match(primary_intent, r.intent)
        sv = volume_norm(r.volume)
        g = gap_flag(r.competitor_usage)
        sim = float(r.cosine_similarity or 0.0)
        kd_norm = difficulty_norm(r.kd)

        raw_features: list[float | None] = [i, sv, g, sim, kd_norm]

        effective_features: list[float] = []
        effective_weights: list[float] = []
        for f, w in zip(raw_features, weights):
            if f is None or w == 0:
                continue
            effective_features.append(float(f))
            effective_weights.append(float(w))

        if effective_weights:
            wsum = sum(effective_weights)
            nw = [w / wsum for w in effective_weights]
            score = sum(f * w for f, w in zip(effective_features, nw))
        else:
            score = 0.0

        # keep your derived scores consistent
        rankability_score = calculate_rankability(
            {"intent": i * 100, "similarity": sim * 100, "gap": g * 100, "kd": r.kd},
            weights_dict,
        )
        opportunity_score = calculate_opportunity(
            {"intent": i * 100, "similarity": sim * 100, "sv_norm": sv, "gap": g * 100},
            weights_dict,
        )
        strategic_fit_score = calculate_strategic_fit(
            {"intent": i * 100, "similarity": sim * 100},
            weights_dict,
        )

        out.append(
            KeywordScoringResult(
                brief_keyword_id=r.brief_keyword_id,
                score=score,
                rankability_score=rankability_score,
                opportunity_score=opportunity_score,
                strategic_fit_score=strategic_fit_score,
                intent_score=i,
                volume_score=sv,
                gap_score=g,
                similarity_score=sim,
                difficulty_score=kd_norm,
            )
        )

    return out


@observe(
    name="score_keywords",
    as_type="span",
    capture_input=False,
    capture_output=False
)
async def score_keywords(
    ctx: Mapping[str, Any],
    document_id: int,
    force: bool = False,
    suggestion_count: int = 50,
) -> dict[str, Any]:
    """Score keywords based on various factors including intent, volume, and gap analysis.

    This function assigns a score to each keyword based on:
    1. Intent match with the primary keyword
    2. Search volume (from SEMrush data)
    3. Content gap (keyword is used by competitors but not in our content)
    4. Cosine similarity to the focus keyword

    Args:
        ctx: Worker context
        document_id: ID of the document
        force: If True, will recalculate scores even if they already exist

    Returns:
        dict[str, Any]: Result with status and statistics
    """
    logger.info(f"Scoring keywords for document {document_id}, force={force}")

    # Initialize Redis for task status tracking
    redis = ctx.get("redis")
    assert isinstance(redis, ArqRedis), "Redis client is not available in context"
    task_key = f"task:document_{document_id}:keyword_scoring"

    # Initialize task status
    if redis:
        await update_task_status(
            redis=redis, task_key=task_key, status="running", progress=0, task_name="keyword_scoring"
        )

    try:
        async with optimized_transaction_pattern() as session:
            # Skip if scoring already done and not forced
            if not force:
                async with session.begin():
                    stmt_sc = select(func.count(BriefKeyword.id)).where(
                        BriefKeyword.document_id == document_id, BriefKeyword.score.isnot(None)
                    )
                    result_sc = await session.execute(stmt_sc)
                    scored_count = result_sc.scalar_one()

                    if scored_count > 0:
                        msg = f"Keywords already scored for document {document_id}, skipping (use force=True to override)"
                        logger.info(msg)

                        # Update task status to completed
                        if redis:
                            await update_task_status(
                                redis=redis,
                                task_key=task_key,
                                status="completed",
                                progress=100,
                                task_name="keyword_scoring",
                                result="Keywords already scored",
                            )

                        return {"status": "skipped", "message": msg}

            # Get primary keyword intent and all keywords
            document = None
            primary_intent = None
            keywords = []

            # Step 1: Query data with a short transaction
            async with session.begin():
                # Get document
                document = await session.get(Document, document_id)
                if not document:
                    raise ValueError(f"Document {document_id} not found")

                if not isinstance(document, HasAnalysisMetadata):
                    raise ValueError(
                        f"Document {document_id} is missing analysis metadata"
                    )

                # Get primary keyword intent
                stmt_bk = select(BriefKeyword).where(
                    BriefKeyword.document_id == document_id, BriefKeyword.is_primary.is_(True)
                )
                result_bk = await session.execute(stmt_bk)
                primary_keyword = result_bk.scalar_one_or_none()

                if primary_keyword:
                    primary_intent = primary_keyword.intent
                else:
                    logger.warning(
                        f"No primary keyword found for document {document_id}"
                    )

                # Get all keywords with a join to get the text for logging
                stmt_bkt = (
                    select(BriefKeyword, Keyword.keyword_text)
                    .join(Keyword, BriefKeyword.keyword_id == Keyword.id)
                    .where(BriefKeyword.document_id == document_id)
                )

                result_bkt = await session.execute(stmt_bkt)
                keywords_with_text = result_bkt.all()

                if not keywords_with_text:
                    msg = f"No keywords found for brief {document_id}"
                    logger.error(msg)

                    if redis:
                        await update_task_status(redis=redis, task_key=task_key, status="failed", error=msg)

                    return {"status": "error", "message": msg}

                keywords = [kw for kw, _ in keywords_with_text]
                keyword_texts = {kw.keyword_id: text for kw, text in keywords_with_text}

            # Update progress to 25%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=25,
                    task_name="keyword_scoring",
                    metadata={"keyword_count": len(keywords)},
                )

            # Step 2: Process keywords outside of transaction
            weights = (
                document.analysis_metadata.get(
                    "keyword_scoring_weights", settings.KEYWORD_SCORING_WEIGHTS
                )
                if document.analysis_metadata
                else settings.KEYWORD_SCORING_WEIGHTS
            )
            # keep your existing normalization to avoid behaviour changes
            weights = [
                w / sum(weights) for w in weights
            ]  # normalize weights just in case
            logger.info(f"Using scoring weights: {weights}")

            # quick index for debug logging later
            keyword_by_id = {kw.id: kw for kw in keywords}

            rows: list[KeywordScoringRow] = []
            for kw in keywords:
                rows.append(
                    KeywordScoringRow(
                        brief_keyword_id=kw.id,
                        keyword_id=kw.keyword_id,
                        intent=kw.intent,
                        volume=getattr(kw, "volume", None),
                        competitor_usage=kw.competitor_usage,
                        cosine_similarity=kw.cosine_similarity,
                        kd=kw.kd,
                    )
                )

            # use shared pure function (this internally calls calculate_* too)
            results: list[KeywordScoringResult] = compute_scores(
                rows=rows,
                primary_intent=primary_intent,
                weights_raw=weights,  # already normalized, but re-normalization is a no-op
            )

            scored_keywords: list[
                tuple[int, float, float | None, float | None, float | None]
            ] = []
            total_keywords = len(results)
            processed = total_keywords
            updated = total_keywords
            debug_samples: list[dict[str, str]] = []

            # convert results into the exact tuple format used later for DB updates
            for res in results:
                scored_keywords.append(
                    (
                        res.brief_keyword_id,
                        res.score,
                        res.rankability_score,
                        res.opportunity_score,
                        res.strategic_fit_score,
                    )
                )

            # Collect debug samples for the first few keywords (same logging semantics)
            for res in results[:10]:
                kw = keyword_by_id[res.brief_keyword_id]
                keyword_text = keyword_texts.get(kw.keyword_id, f"ID: {kw.keyword_id}")

                debug_samples.append(
                    {
                        "keyword": keyword_text,
                        "intent_score": f"{res.intent_score} × {weights[0]} = {res.intent_score * weights[0]:.4f}",
                        "volume_score": (
                            f"{res.volume_score:.4f} × {weights[1]} = {res.volume_score * weights[1]:.4f}"
                            if res.volume_score is not None
                            else "N/A"
                        ),
                        "gap_score": f"{res.gap_score} × {weights[2]} = {res.gap_score * weights[2]:.4f}",
                        "similarity_score": (
                            f"{res.similarity_score:.4f} × {weights[3]} = {res.similarity_score * weights[3]:.4f}"
                        ),
                        "final_score": f"{res.score:.4f}",
                        "rankability_score": (
                            f"{res.rankability_score:.4f}"
                            if res.rankability_score is not None
                            else "N/A"
                        ),
                        "opportunity_score": (
                            f"{res.opportunity_score:.4f}"
                            if res.opportunity_score is not None
                            else "N/A"
                        ),
                        "strategic_fit_score": (
                            f"{res.strategic_fit_score:.4f}"
                            if res.strategic_fit_score is not None
                            else "N/A"
                        ),
                    }
                )

            # Log debug samples
            if debug_samples:
                logger.info("===== Keyword Scoring Samples =====")
                for sample in debug_samples:
                    logger.info(f"\nKeyword: {sample['keyword']}")
                    logger.info(f"  Intent: {sample['intent_score']}")
                    logger.info(f"  Volume: {sample['volume_score']}")
                    logger.info(f"  Gap: {sample['gap_score']}")
                    logger.info(f"  Similarity: {sample['similarity_score']}")
                    logger.info(f"  Final: {sample['final_score']}")

            # Update progress to 50%
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="running",
                    progress=50,
                    task_name="keyword_scoring",
                    metadata={"processed": processed, "updated": updated},
                )

            # Step 3: Update scores in database - use batch updates for efficiency
            # First, reset suggested flags for non-manual suggestions
            async with session.begin():
                stmt_up = (
                    update(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id, BriefKeyword.ai_suggested.is_(True))
                    .values(suggested=False, ai_suggested=False)
                )
                await session.execute(stmt_up)

            batch_size = 50
            for i in range(0, len(scored_keywords), batch_size):
                batch = scored_keywords[i : i + batch_size]

                async with session.begin():
                    for (
                        keyword_id,
                        score,
                        rankability_score,
                        opportunity_score,
                        strategic_fit_score,
                    ) in batch:
                        stmt_up = (
                            update(BriefKeyword)
                            .where(BriefKeyword.id == keyword_id)
                            .values(
                                score=score,
                                rankability_score=rankability_score,
                                opportunity_score=opportunity_score,
                                strategic_fit_score=strategic_fit_score,
                                updated_at=datetime.now(UTC),
                            )
                        )
                        await session.execute(stmt_up)

            # Update progress to 75%
            if redis:
                await update_task_status(
                    redis=redis, task_key=task_key, status="running", progress=75, task_name="keyword_scoring"
                )

            # Step 4: Mark top 100 keywords as suggested
            async with session.begin():
                stmt_bk = (
                    select(BriefKeyword)
                    .where(BriefKeyword.document_id == document_id)
                    .order_by(BriefKeyword.score.desc())
                    .limit(suggestion_count)
                )
                result_bk = await session.execute(stmt_bk)
                top_keywords = result_bk.scalars().all()

                top_ids = [k.id for k in top_keywords]

                # Use batch update for suggested keywords
                if top_ids:
                    stmt_up = (
                        update(BriefKeyword)
                        .where(BriefKeyword.id.in_(top_ids))
                        .values(suggested=True, ai_suggested=True, updated_at=datetime.now(UTC))
                    )
                    await session.execute(stmt_up)

            # Step 5: Update document metadata
            async with session.begin():
                document = await session.get(Document, document_id)
                if document and isinstance(document, HasAnalysisMetadata):
                    metadata = document.analysis_metadata or {}
                    metadata.update(
                        {
                            "keyword_scoring_completed_at": datetime.now(UTC).isoformat(),
                            "keyword_scoring_stats": {
                                "total_keywords": total_keywords,
                                "processed": processed,
                                "updated": updated,
                                "suggested": len(top_keywords),
                            },
                        }
                    )
                    document.analysis_metadata = metadata

            # Update task status to completed
            if redis:
                await update_task_status(
                    redis=redis,
                    task_key=task_key,
                    status="completed",
                    progress=100,
                    task_name="keyword_scoring",
                    metadata={
                        "total": total_keywords,
                        "processed": processed,
                        "updated": updated,
                        "suggested": len(top_keywords),
                    },
                )

            logger.info(
                f"✅ Successfully scored {processed} keywords for document {document_id}, updated {updated}, suggested {len(top_keywords)}"
            )

            return {
                "status": "success",
                "total_keywords": total_keywords,
                "processed": processed,
                "updated": updated,
                "suggested": len(top_keywords),
            }

    except Exception as e:
        error_msg = f"Error scoring keywords for document {document_id}: {str(e)}"
        logger.error(error_msg)

        # Update task status to failed
        if redis:
            await update_task_status(redis=redis, task_key=task_key, status="failed", error=error_msg)

        # Let ARQ handle retries for database errors using its built-in mechanism
        if isinstance(e, SQLAlchemyError) or "deadlock" in str(e).lower():
            raise

        return {"status": "error", "message": error_msg}
