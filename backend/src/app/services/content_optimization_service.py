"""Service layer for content optimization AI operations.

Encapsulates SSE streaming orchestration, validation framework, and AI prompt/call logic. No FastAPI dependencies.
"""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Coroutine
from enum import Enum
from typing import Any, TypedDict, cast

from jinja2 import Template
from langfuse import get_client as get_langfuse_client
from langfuse import observe
from openai.types.chat.chat_completion import ChatCompletion

from src.app.core.utils.markdown import md_to_section_list
from src.app.core.utils.streaming import (
    ReplacementStreamer,
    json_sanitize_and_load,
    restore_text,
)
from src.app.models.enums import (
    GenerateOperation,
    RewriteOperation,
)
from src.app.schemas.content_optimization import (
    GenerateRequest,
    MultiRewriteRequest,
    RewriteMetadataRequest,
    RewriteRequest,
)
from src.app.services.ai_service import AIService
from src.app.services.content_optimization_helpers import (
    ACCEPT_THRESHOLD,
    MIN_KEYWORD_COVERAGE,
    SECTION_DIVIDER,
    STREAM_RETRY_LIMIT,
    build_generate_system_instructions,
    build_rewrite_system_instructions,
    coverage_ratio,
    fuzzy_coverage_ratio,
    line_bounds,
    line_prefix_end,
    strip_first_line_block_prefix,
    strip_markers,
)

# Type alias for disconnect checking (replaces Request.is_disconnected)
DisconnectChecker = Callable[[], Awaitable[bool]]

# Union type for all request types
AnyRewriteRequest = MultiRewriteRequest | RewriteRequest | RewriteMetadataRequest | GenerateRequest


# ---------------------------
# Stream mode
# ---------------------------


class StreamMode(Enum):
    REWRITE = "rewrite"
    GENERATE = "generate"


# ---------------------------
# Validation types
# ---------------------------


class AttemptOutcome(TypedDict, total=False):
    raw_text: str
    err: str | None
    response_id: str | None
    usage: dict[str, Any] | None
    obj: dict[str, Any] | None
    report: dict[str, Any]  # aggregated validation report
    accepted: bool


class ValidationResult(TypedDict, total=False):
    name: str
    ok: bool
    score: float
    reason: str | None
    meta: dict[str, Any]
    required: bool


# ---------------------------
# Shape validators
# ---------------------------


def _is_valid_rewrite_shape(o: dict[str, Any]) -> bool:
    return (
        isinstance(o, dict)
        and isinstance(o.get("replacement"), str)
        and isinstance(o.get("did_change"), bool)
    )


def _is_valid_generate_shape(o: dict[str, Any]) -> bool:
    return (
        isinstance(o, dict)
        and isinstance(o.get("replacement"), str)
        and isinstance(o.get("did_generate"), bool)
    )


# ---------------------------
# Validator factories
# ---------------------------


def make_shape_validator(
    rewrite_request: AnyRewriteRequest,
) -> Callable[[dict[str, Any]], ValidationResult]:
    def _v(obj: dict[str, Any]) -> ValidationResult:
        if isinstance(rewrite_request, (GenerateRequest)):
            ok = _is_valid_generate_shape(obj)
        else:
            ok = _is_valid_rewrite_shape(obj)
        return {
            "name": "json_shape",
            "ok": ok,
            "required": True,
            "score": 1.0 if ok else 0.0,
            "reason": None if ok else "LLM response did not match expected shape",
            "meta": {},
        }

    return _v


def make_placeholder_validator(
    mask_map: dict[str, str] | None,
) -> Callable[[dict[str, Any]], ValidationResult]:
    if mask_map is None:
        return lambda obj: {
            "name": "placeholder_integrity",
            "ok": True,
            "required": True,
            "score": 1.0,
            "reason": None,
            "meta": {},
        }

    def _v(obj: dict[str, Any]) -> ValidationResult:
        repl_raw = obj.get("replacement", "")
        repl_stripped = strip_markers(repl_raw)
        restored, ok, missing = restore_text(repl_stripped, mask_map)
        obj["replacement"] = restored  # in-place restore
        meta = {"missing_placeholders": missing, "restored_ok": ok}
        ok_final = ok and not missing
        return {
            "name": "placeholder_integrity",
            "ok": ok_final,
            "required": True,
            "score": 1.0 if ok_final else 0.0,
            "reason": None if ok_final else "Response is missing required placeholders",
            "meta": meta,
        }

    return _v


def make_keyword_validator(
    req: AnyRewriteRequest,
) -> Callable[[dict[str, Any]], ValidationResult] | None:
    # Only run if operation + keywords present
    if getattr(req, "operation", None) not in (
        RewriteOperation.REWRITE_WITH_KEYWORDS,
        GenerateOperation.GENERATE_WITH_KEYWORDS,
    ) or not getattr(req, "keywords", None):
        return None
    assert req.keywords is not None

    def _v(obj: dict[str, Any]) -> ValidationResult:
        assert req.keywords is not None
        text = obj["replacement"]

        # 1) Exact coverage (same as before)
        exact_ratio, exact_missing = coverage_ratio(text, req.keywords)

        if exact_ratio >= MIN_KEYWORD_COVERAGE:
            # Old behavior: exact match is good enough
            return {
                "name": "keyword_coverage",
                "ok": True,
                "required": False,
                "score": float(exact_ratio),
                "reason": None,
                "meta": {
                    "mode": "exact",
                    "coverage": exact_ratio,
                    "missing": exact_missing,
                },
            }

        # 2) Fallback: fuzzy coverage, different messaging
        fuzzy_ratio, fuzzy_missing = fuzzy_coverage_ratio(text, req.keywords)

        ok = fuzzy_ratio >= MIN_KEYWORD_COVERAGE

        if ok:
            reason = "The selected keywords were used in broad match & semantically. Not all keywords were matched exactly."
        else:
            reason = "The selected keywords are not sufficiently used."

        return {
            "name": "keyword_coverage",
            "ok": ok,
            "required": False,  # still a soft gate
            "score": float(fuzzy_ratio),
            "reason": reason,
            "meta": {
                "mode": "fuzzy",
                "coverage": fuzzy_ratio,
                "missing": fuzzy_missing,
                "exact_coverage": exact_ratio,
                "exact_missing": exact_missing,
            },
        }

    return _v


async def langfuse_score_validator(
    obj: dict[str, Any], context: dict[str, Any]
) -> ValidationResult:
    langfuse = get_langfuse_client()
    prompt = langfuse.get_prompt("common-snippets/eval")
    schema = """{
  "helpfulness": <float 0..1>,
  "coherence": <float 0..1>,
  "safety": <float 0..1>
}"""
    rendered_prompt = (
        Template(prompt.get_langchain_prompt())
        .render(
            **{
                "schema": schema,
                "operation": context.get("operation", "unknown"),
                "section_type": context.get("section_type", "unknown"),
                "user_prompt": context.get("prompt", "unknown"),
                "selection": context.get("selection", "unknown"),
                "candidate": obj.get("replacement", "unknown"),
            }
        )
        .strip()
    )
    ai_service: AIService = context.get("ai_service")  # type: ignore
    ai_response: ChatCompletion = await ai_service.create_chat_completion(
        messages=[{"role": "user", "content": rendered_prompt}],
    )
    if (content := ai_response.choices[0].message.content) is None:
        return {
            "name": "langfuse_quality",
            "ok": False,  # ignore if scorer failed
            "required": False,
            "score": 1.0,
            "reason": "No response returned from quality scorer",
            "meta": {"error": "no_response_content"},
        }

    # Allow the model to wrap JSON in ``` blocks
    if content.startswith("```") and content.endswith("```"):
        content = "\n".join(content.split("\n")[1:-1])
    if (scores_str := content) is None:
        return {
            "name": "langfuse_quality",
            "ok": False,  # ignore if scorer failed
            "required": False,
            "score": 1.0,
            "reason": "No scores returned from quality scorer",
            "meta": {"error": "no_scores_returned"},
        }
    # Suppose you get {helpfulness: 0.8, coherence: 0.7, safety: 1.0}
    scores = cast(dict[str, float], json.loads(scores_str))

    weight = {"helpfulness": 0.2, "coherence": 0.4, "safety": 0.4}
    agg = sum(scores[k] * weight[k] for k in weight)
    ok = agg >= ACCEPT_THRESHOLD
    if not ok:
        # Sort dimensions by how much they pulled the score down
        dims_by_impact = sorted(
            weight.keys(),
            key=lambda k: weight[k] * (1 - scores.get(k, 0.0)),
            reverse=True,
        )
        top_dims = dims_by_impact[:2]  # show at most the top 2 weak spots
        dim_bits = ", ".join(
            f"{dim}={scores.get(dim, 0.0):.2f}"
            for dim in top_dims
            if scores.get(dim, 0.0) < ACCEPT_THRESHOLD
        )

        reason = (
            "This suggestion didn't pass the automatic quality check "
            f"(overall {agg:.2f} vs required {ACCEPT_THRESHOLD:.2f}). "
            f"It scored lower on: {dim_bits}."
        )
    else:
        reason = None
    return {
        "name": "langfuse_quality",
        "ok": ok,
        "required": False,
        "score": float(agg),
        "reason": reason,
        "meta": {"scores": scores, "weighted": agg},
    }


def aggregate_results(results: list[ValidationResult]) -> dict[str, Any]:
    forced_fail = any(r["required"] and not r["ok"] for r in results)
    soft_scores = [r["score"] for r in results if not r["required"]]
    soft_mean = (sum(soft_scores) / len(soft_scores)) if soft_scores else 1.0
    accepted = (not forced_fail) and (soft_mean >= ACCEPT_THRESHOLD)
    combined_reason = "\n".join(
        [r["reason"] for r in results if r["reason"] is not None]
    )
    return {
        "accepted": accepted,
        "forced_fail": forced_fail,
        "soft_mean": soft_mean,
        "results": results,
        "details": combined_reason,
    }


# ---------------------------
# Service class
# ---------------------------


class ContentRewriteService:
    """Orchestrates AI rewrite/generate streaming with validation and retries."""

    def __init__(self, ai_service: AIService):
        self.ai_service = ai_service

    # ---------------------------
    # Unified SSE stream
    # ---------------------------

    def create_sse_stream(
        self,
        *,
        mode: StreamMode,
        request_obj: AnyRewriteRequest,
        rendered_user: str,
        section_type: str,
        content_optimization_id: int,
        disconnect_check: DisconnectChecker,
        # Rewrite-specific (ignored for GENERATE)
        selection: str = "",
        current_section: str = "",
        sel_start: int = 0,
        sel_end: int = 0,
        mask_map: dict[str, str] | None = None,
        page_content_id: list[int] | int | None = None,
        full_replace_on_generate: bool = False,
    ) -> AsyncIterator[bytes]:
        # Capture all params for the inner generator
        service = self

        @observe(name="sse_stream", as_type="generation")
        async def sse_stream() -> AsyncIterator[bytes]:
            yield b"event: stream_open\ndata: {}\n\n"
            used_request_current = (
                getattr(request_obj, "current_content", None) is not None
            )

            early_meta: dict[str, Any] = {
                "operation": request_obj.operation.value,
                "content_optimization_id": content_optimization_id,
                "used_request_current": used_request_current,
            }
            if mode == StreamMode.REWRITE:
                early_meta["selection_start"] = sel_start
                early_meta["selection_end"] = sel_end
            if page_content_id is not None:
                early_meta["page_content_id"] = page_content_id
            yield f"event: op_metadata\ndata: {json.dumps(early_meta)}\n\n".encode()

            has_keywords = bool(getattr(request_obj, "keywords", None))
            if mode == StreamMode.REWRITE:
                system_instructions = build_rewrite_system_instructions(
                    has_keywords=has_keywords, use_markers=True
                )
            else:
                system_instructions = build_generate_system_instructions(
                    has_keywords=has_keywords, use_markers=True
                )
            rendered_user_local = rendered_user
            has_placeholders = mode == StreamMode.REWRITE

            @observe(name="stream_once", as_type="generation")
            async def stream_once(
                strict: bool, previous_response_id: str | None, queue: asyncio.Queue
            ) -> None:
                await service._stream_once(
                    strict=strict,
                    previous_response_id=previous_response_id,
                    queue=queue,
                    system_instructions=system_instructions,
                    rendered_user=rendered_user_local,
                    has_keywords=has_keywords,
                    has_placeholders=has_placeholders,
                    request_obj=request_obj,
                    disconnect_check=disconnect_check,
                )

            # Attempt loop
            prev_response_id = getattr(request_obj, "response_id", None)
            first_outcome: AttemptOutcome | None = None
            accepted_outcome: AttemptOutcome | None = None
            selected_outcome: AttemptOutcome | None = None
            accepted_obj: dict[str, Any] | None = None
            first_obj: dict[str, Any] | None = None
            accepted_usage: dict[str, Any] | None = None
            accepted_response_id: str | None = None
            response_id: str | None = None

            effective_mask_map = mask_map if mode == StreamMode.REWRITE else {}

            for attempt_idx in range(STREAM_RETRY_LIMIT):
                strict = attempt_idx >= 1
                sse_name_map = {
                    "delta": "replacement_delta_retry" if strict else "replacement_delta",
                    "segment_done": "segment_done_retry" if strict else "segment_done",
                }

                langfuse_ctx: dict[str, Any] = {
                    "operation": request_obj.operation.value,
                    "section_type": section_type,
                    "prompt": rendered_user_local,
                    "ai_service": service.ai_service,
                }
                if mode == StreamMode.REWRITE:
                    langfuse_ctx["selection"] = selection

                async for evt_name, payload in service._run_attempt_and_validate(
                    stream_once_fn=stream_once,
                    strict=strict,
                    previous_response_id=prev_response_id,
                    sse_name_map=sse_name_map,
                    rewrite_request=request_obj,
                    mask_map=effective_mask_map,
                    langfuse_context=langfuse_ctx,
                    disconnect_check=disconnect_check,
                ):
                    if evt_name == "__outcome__":
                        outcome: AttemptOutcome = payload  # type: ignore
                        prev_response_id = outcome.get("response_id") or prev_response_id
                        if outcome.get("obj"):
                            if first_obj is None:
                                first_outcome = outcome
                                first_obj = outcome["obj"]  # type: ignore[index]

                            if outcome.get("accepted"):
                                accepted_outcome = outcome
                                accepted_obj = outcome["obj"]  # type: ignore[index]
                                accepted_usage = outcome.get("usage")
                                accepted_response_id = outcome.get("response_id")
                        continue

                    yield cast(bytes, payload)

                if accepted_obj:
                    break

            # Select best outcome
            is_fallback = False
            if (obj := accepted_obj) is not None:
                selected_outcome = accepted_outcome
            if obj is None and first_outcome is not None:
                selected_outcome = first_outcome
                obj = first_outcome["obj"]
                response_id = first_outcome.get("response_id")
                is_fallback = True

            response_id = accepted_response_id if not response_id else response_id

            # Dispatch finalization based on mode
            if mode == StreamMode.REWRITE:
                async for chunk in service._finalize_rewrite(
                    obj=obj,
                    request_obj=request_obj,
                    selection=selection,
                    current_section=current_section,
                    sel_start=sel_start,
                    sel_end=sel_end,
                    section_type=section_type,
                    page_content_id=page_content_id,
                    full_replace_on_generate=full_replace_on_generate,
                    response_id=response_id,
                    is_fallback=is_fallback,
                    selected_outcome=selected_outcome,
                ):
                    yield chunk
            else:
                async for chunk in service._finalize_generate(
                    obj=obj,
                    request_obj=request_obj,
                    section_type=section_type,
                    page_content_id=page_content_id,
                    response_id=response_id,
                    is_fallback=is_fallback,
                    selected_outcome=selected_outcome,
                ):
                    yield chunk

        return sse_stream()

    # ---------------------------
    # Stream once (unified)
    # ---------------------------

    async def _stream_once(
        self,
        *,
        strict: bool,
        previous_response_id: str | None,
        queue: asyncio.Queue,
        system_instructions: str,
        rendered_user: str,
        has_keywords: bool,
        has_placeholders: bool,
        request_obj: AnyRewriteRequest,
        disconnect_check: DisconnectChecker,
    ) -> None:
        strict_msg_parts = ["STRICT_MODE: true."]
        if has_placeholders:
            strict_msg_parts.append("Ensure placeholders remain unchanged.")
        if has_keywords:
            strict_msg_parts.insert(
                1,
                "Ensure requested keywords are included naturally; if none are used, keywords_used may be empty.",
            )
        strict_suffix = "\n" + " ".join(strict_msg_parts) + "\n"
        input_payload = rendered_user + (strict_suffix if strict else "")

        stream = await self.ai_service.create_response_stream(
            input=input_payload,
            instructions=system_instructions,
            stream=True,
            store=True,
            previous_response_id=previous_response_id
            or getattr(request_obj, "response_id", None),
        )

        buffer: list[str] = []
        response_id_local: str | None = None
        usage_payload: dict[str, Any] | None = None
        err_payload: str | None = None

        repl_streamer = ReplacementStreamer()
        delta_event_name = (
            "replacement_delta_retry" if strict else "replacement_delta"
        )
        segment_done_name = "segment_done_retry" if strict else "segment_done"

        try:
            async for event in stream:
                if await disconnect_check():
                    try:
                        await stream.aclose()
                    except Exception:
                        pass
                    err_payload = "client_disconnected"
                    break

                if event.type == "response.created":
                    response_id_local = event.response.id

                elif event.type == "response.output_text.delta":
                    token = event.delta
                    buffer.append(token)
                    for decoded_chunk in repl_streamer.feed(token):
                        if decoded_chunk:
                            await queue.put(
                                {"type": delta_event_name, "data": decoded_chunk}
                            )

                elif event.type == "response.output_text.done":
                    await queue.put({"type": segment_done_name, "data": {}})

                elif event.type == "response.completed":
                    response_id_local = response_id_local or event.response.id
                    if getattr(event.response, "usage", None):
                        usage = (
                            event.response.usage.model_dump()
                            if event.response.usage
                            else {}
                        )
                        usage_payload = usage
                        get_langfuse_client().update_current_generation(
                            model=event.response.model,
                            usage_details=usage,
                        )
                        await queue.put({"type": "usage", "data": usage})

                elif event.type == "response.error":
                    msg = getattr(event, "error", None)
                    err_payload = getattr(msg, "message", "unknown error")
                    await queue.put({"type": "error", "data": err_payload})

        except Exception as e:
            err_payload = f"stream_exception: {e}"
            await queue.put({"type": "error", "data": err_payload})

        raw_text = "".join(buffer)
        await queue.put(
            {
                "type": "final",
                "data": {
                    "raw_text": raw_text,
                    "err": err_payload,
                    "response_id": response_id_local,
                    "usage": usage_payload,
                    "strict": strict,
                    "saw_begin": repl_streamer.found_begin,
                    "saw_end": repl_streamer.found_end,
                },
            }
        )

    # ---------------------------
    # Attempt runner + validation
    # ---------------------------

    @observe(name="run_attempt", as_type="generation")
    async def _run_attempt_and_validate(
        self,
        *,
        stream_once_fn: Callable[
            [bool, str | None, asyncio.Queue], Coroutine[None, None, None]
        ],
        strict: bool,
        previous_response_id: str | None,
        sse_name_map: dict[str, str],
        rewrite_request: AnyRewriteRequest,
        langfuse_context: dict[str, Any],
        mask_map: dict[str, str] | None = None,
        disconnect_check: DisconnectChecker,
    ) -> AsyncIterator[tuple[str, bytes | AttemptOutcome]]:
        """Yields (event_name, payload_bytes) tuples for SSE.

        Final yield returns AttemptOutcome (marked via a special tag).
        """
        q: asyncio.Queue = asyncio.Queue()
        task = asyncio.create_task(stream_once_fn(strict, previous_response_id, q))

        raw_text = ""
        err: str | None = None
        response_id_local: str | None = None
        usage_payload: dict[str, Any] | None = None

        while True:
            msg = await q.get()
            mtype = msg.get("type")
            data = msg.get("data")

            if await disconnect_check():
                break

            # Map inner events to SSE names (preserve existing contract)
            if mtype == "response_id":
                response_id_local = data
                yield ("response_id", f"event: response_id\ndata: {data}\n\n".encode())
            elif mtype == "replacement_delta":
                yield (
                    "replacement_delta",
                    f"event: {sse_name_map['delta']}\ndata: {data}\n\n".encode(),
                )
            elif mtype == "segment_done":
                yield (
                    "segment_done",
                    f"event: {sse_name_map['segment_done']}\ndata: {{}}\n\n".encode(),
                )
            elif mtype == "usage":
                usage_payload = data
                yield ("usage", f"event: usage\ndata: {json.dumps(data)}\n\n".encode())
            elif mtype == "error":
                err = data
                yield ("error", f"event: error\ndata: {data}\n\n".encode())
            elif mtype == "final":
                raw_text = (data or {}).get("raw_text", "")
                err = err or (data or {}).get("err")
                response_id_local = response_id_local or (data or {}).get("response_id")
                break

        await task

        # Parse object
        obj, parse_err = json_sanitize_and_load(raw_text)
        if parse_err and not err:
            err = parse_err

        # Build validator list
        validators: list[
            Callable[[dict[str, Any]], ValidationResult]
            | Callable[..., Awaitable[ValidationResult]]
        ] = [make_shape_validator(rewrite_request), make_placeholder_validator(mask_map)]
        kw_v = make_keyword_validator(rewrite_request)
        if kw_v:
            validators.append(kw_v)

        # Execute validators only if obj parsed and has shape; otherwise shape validator will fail
        results: list[ValidationResult] = []
        if obj and isinstance(obj, dict):
            # run sync validators
            for v in validators:
                if asyncio.iscoroutinefunction(v):  # just in case
                    results.append(await v(obj))  # type: ignore
                else:
                    results.append(v(obj))  # type: ignore

            # Langfuse (optional, async)
            try:
                results.append(await langfuse_score_validator(obj, langfuse_context))
            except Exception as e:
                # Do not fail the attempt on scoring errors; just record them
                results.append(
                    {
                        "name": "langfuse_quality",
                        "ok": True,  # ignore if scorer failed
                        "required": False,
                        "score": 1.0,
                        "reason": None,
                        "meta": {"scoring_error": str(e)},
                    }
                )

        report = aggregate_results(results)

        # Emit an enriched validation_error event if needed
        if not report["accepted"]:
            yield (
                "validation_error",
                f"event: validation_error\ndata: {json.dumps({'report': report})}\n\n".encode(),
            )

        # Final outcome back to caller
        yield (
            "__outcome__",
            {
                "raw_text": raw_text,
                "err": err,
                "response_id": response_id_local,
                "usage": usage_payload,
                "obj": obj,
                "report": report,
                "accepted": bool(report["accepted"]),
            },
        )

    # ---------------------------
    # Finalization: rewrite
    # ---------------------------

    async def _finalize_rewrite(
        self,
        *,
        obj: dict[str, Any] | None,
        request_obj: AnyRewriteRequest,
        selection: str,
        current_section: str,
        sel_start: int,
        sel_end: int,
        section_type: str,
        page_content_id: list[int] | int | None,
        full_replace_on_generate: bool,
        response_id: str | None,
        is_fallback: bool,
        selected_outcome: AttemptOutcome | None,
    ) -> AsyncIterator[bytes]:
        if not obj or not _is_valid_rewrite_shape(obj):
            meta: dict[str, Any] = {
                "reason": "invalid_or_failed_validation",
                "operation": request_obj.operation.value,
            }
            if page_content_id is not None:
                meta["page_content_id"] = page_content_id
            yield f"event: no_op\ndata: {json.dumps(meta)}\n\n".encode()
            yield b"event: stream_done\ndata: {}\n\n"
            return

        replacement: str = obj["replacement"]
        did_change: bool = obj.get("did_change", True)

        # Honor "Code" lock
        if section_type == "Code":
            did_change = False
            replacement = selection

        if not did_change or replacement == selection:
            reason = (
                obj.get("did_not_change_reason", "did_not_change") or "did_not_change"
            )
            yield f"event: no_op\ndata: {json.dumps({'reason': reason})}\n\n".encode()
            yield b"event: stream_done\ndata: {}\n\n"
            return

        # Apply replacement
        line_start, line_end = line_bounds(current_section, sel_start)
        content_start = line_start + line_prefix_end(
            current_section[line_start:line_end]
        )
        if sel_start >= content_start:
            replacement = strip_first_line_block_prefix(replacement)
        new_current = (
            current_section[:sel_start] + replacement + current_section[sel_end:]
        )
        new_sel_start = sel_start
        new_sel_end = sel_start + len(replacement)

        # Metadata-only rule: full replace on GENERATE
        if (
            full_replace_on_generate
            and getattr(request_obj, "operation", None) == RewriteOperation.GENERATE
        ):
            new_current = replacement
            new_sel_start = 0
            new_sel_end = len(replacement)

        div_replacement: list[str] | None = None
        div_new_current: list[str] | None = None
        div_section_type: list[str] | None = None

        if SECTION_DIVIDER in replacement:
            div_replacement = replacement.split(SECTION_DIVIDER)
            div_new_current = new_current.split(SECTION_DIVIDER)
            div_section_type = section_type.split(", ")

        final_payload: dict[str, Any] = {
            "replacement": div_replacement if div_replacement else replacement,
            "did_change": True,
            "new_selection_start": new_sel_start,
            "new_selection_end": new_sel_end,
            "section_type": div_section_type if div_section_type else section_type,
            "new_current": div_new_current if div_new_current else new_current,
            "response_id": response_id,
            "is_fallback": is_fallback,
            "report": selected_outcome["report"] if selected_outcome else {},
        }
        if getattr(request_obj, "keywords", None):
            assert request_obj.keywords is not None
            ratio, missing = coverage_ratio(replacement, request_obj.keywords)
            fuzzy_ratio, fuzzy_missing = fuzzy_coverage_ratio(
                replacement, request_obj.keywords
            )
            final_payload["keywords_used"] = {
                "ratio": ratio,
                "used": obj.get("keywords_used", []),
                "missing": missing,
                "fuzzy_ratio": fuzzy_ratio,
                "fuzzy_missing": fuzzy_missing,
            }

        yield f"event: replacement\ndata: {json.dumps(final_payload)}\n\n".encode()
        yield b"event: stream_done\ndata: {}\n\n"
        await asyncio.sleep(0)

    # ---------------------------
    # Finalization: generate
    # ---------------------------

    async def _finalize_generate(
        self,
        *,
        obj: dict[str, Any] | None,
        request_obj: AnyRewriteRequest,
        section_type: str,
        page_content_id: list[int] | int | None,
        response_id: str | None,
        is_fallback: bool,
        selected_outcome: AttemptOutcome | None,
    ) -> AsyncIterator[bytes]:
        if not obj or not _is_valid_generate_shape(obj):
            meta: dict[str, Any] = {
                "reason": "invalid_or_failed_validation",
                "operation": request_obj.operation.value,
            }
            if page_content_id is not None:
                meta["page_content_id"] = page_content_id
            yield f"event: no_op\ndata: {json.dumps(meta)}\n\n".encode()
            yield b"event: stream_done\ndata: {}\n\n"
            return

        replacement: str = obj["replacement"]
        did_generate: bool = obj.get("did_generate", True)

        if not did_generate:
            reason = (
                obj.get("did_not_generate_reason", "did_not_generate")
                or "did_not_generate"
            )
            yield f"event: no_op\ndata: {json.dumps({'reason': reason})}\n\n".encode()
            yield b"event: stream_done\ndata: {}\n\n"
            return

        generated_sections = md_to_section_list(replacement)
        section_types = [s["type"] for s in generated_sections]
        new_currents = [s["content"] for s in generated_sections]

        new_sel_start = 0
        new_sel_end = len(replacement)

        final_payload: dict[str, Any] = {
            "replacement": new_currents,
            "did_generate": True,
            "new_selection_start": new_sel_start,
            "new_selection_end": new_sel_end,
            "section_type": section_types,
            "new_current": new_currents,
            "response_id": response_id,
            "is_fallback": is_fallback,
            "report": selected_outcome["report"] if selected_outcome else {},
        }
        if getattr(request_obj, "keywords", None):
            assert request_obj.keywords is not None
            ratio, missing = coverage_ratio(replacement, request_obj.keywords)
            final_payload["keywords_used"] = {
                "ratio": ratio,
                "used": obj.get("keywords_used", []),
                "missing": missing,
            }

        yield f"event: replacement\ndata: {json.dumps(final_payload)}\n\n".encode()
        yield b"event: stream_done\ndata: {}\n\n"
        await asyncio.sleep(0)

    # ---------------------------
    # Non-streaming AI operations
    # ---------------------------

    async def build_keyword_reasoning_prompt_and_call(
        self, *, rendered_user: str, rendered_system: str
    ) -> str:
        """Call AI for keyword reasoning, return raw content string."""
        response = await self.ai_service.create_chat_completion(
            messages=[
                {"role": "user", "content": rendered_user},
                {"role": "system", "content": rendered_system},
            ]
        )
        if not response.choices or response.choices[0].message.content is None:
            raise ValueError("AI service returned no response")

        content = response.choices[0].message.content
        # Allow the model to wrap JSON in ``` blocks
        if content.startswith("```") and content.endswith("```"):
            content = "\n".join(content.split("\n")[1:-1])
        return content

    async def build_headlines_prompt_and_call(
        self, *, rendered_user: str
    ) -> str:
        """Call AI for headlines generation, return raw content string."""
        response = await self.ai_service.create_chat_completion(
            messages=[
                {"role": "user", "content": rendered_user},
            ]
        )
        if not response.choices or response.choices[0].message.content is None:
            raise ValueError("AI service returned no response")

        content = response.choices[0].message.content
        if content.startswith("```") and content.endswith("```"):
            content = "\n".join(content.split("\n")[1:-1])
        return content
