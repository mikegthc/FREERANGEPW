"""Pure helper functions and constants for content optimization operations.

No framework dependencies — only standard library, thefuzz, langfuse, jinja2, and project-internal streaming utilities.
"""

import asyncio
import json
import math
import re
from collections.abc import AsyncIterator, Callable
from typing import Any

from jinja2 import Template
from langfuse import get_client as get_langfuse_client
from thefuzz import fuzz

from src.app.core.utils.streaming import (
    BEGIN_REPL,
    END_REPL,
    INLINE_DECOS,
    find_selection_span,
)
from src.app.models.enums import RewriteOperation

# ---------------------------
# Constants
# ---------------------------

MAX_CONTEXT_NEIGHBOR_CHARS = 2000
STREAM_RETRY_LIMIT = 3  # one strict retry on validation failure
MIN_KEYWORD_COVERAGE = 0.30
ACCEPT_THRESHOLD = 0.70  # only applies to non-required validators
SECTION_DIVIDER = "<!-- SECTION_DIVIDER -->"

# Block-prefix regexes
_RE_ATX = re.compile(r"^(#{1,6})[ \t]+")
_RE_BQ = re.compile(r"^>+[ \t]+")
_RE_UL = re.compile(r"^[-+*][ \t]+")
_RE_OL = re.compile(r"^[0-9]{1,9}[.)][ \t]+")
_RE_TASK = re.compile(r"^(?:[-+*]|[0-9]{1,9}[.)])[ \t]+\[(?: |x|X)\][ \t]+")
_BLOCK_PREFIXES = (_RE_TASK, _RE_ATX, _RE_BQ, _RE_UL, _RE_OL)


# ---------------------------
# Pure helpers
# ---------------------------


def trim_context(s: str, max_chars: int) -> str:
    if len(s) <= max_chars:
        return s
    half = max_chars // 2
    return s[:half] + " … " + s[-(max_chars - half - 3) :]


def take_left_context(s: str, max_chars: int) -> str:
    if len(s) <= max_chars:
        return s
    return "… " + s[-max_chars:]


def take_right_context(s: str, max_chars: int) -> str:
    if len(s) <= max_chars:
        return s
    return s[:max_chars] + " …"


def compute_target_length(
    operation: RewriteOperation, section_type: str | None, sel_len: int
) -> int | None:
    if section_type == "Heading":
        if operation == RewriteOperation.MAKE_SHORTER:
            return min(60, math.ceil(sel_len * 0.7))
        if operation == RewriteOperation.MAKE_LONGER:
            # Headings still short; cap ~80 chars
            return min(80, max(40, math.ceil(sel_len * 1.3)))
        # others: keep unconstrained
        return None

    if operation == RewriteOperation.MAKE_SHORTER:
        return max(1, math.ceil(sel_len * 0.75))
    if operation == RewriteOperation.MAKE_LONGER:
        return max(sel_len + 1, math.ceil(sel_len * 1.4))
    return None


def coverage_ratio(text: str, keywords: list[str]) -> tuple[float, list[str]]:
    """Compute case-insensitive coverage: fraction of keywords present."""
    if not keywords:
        return 1.0, []
    t = text.lower()
    missing = [k for k in keywords if k.lower() not in t]
    ratio = (len(keywords) - len(missing)) / len(keywords)
    return ratio, missing


def fuzzy_coverage_ratio(
    text: str,
    keywords: list[str],
    *,
    threshold: int = 75,
    scorer: Callable[[str, str], int] = fuzz.token_set_ratio,
) -> tuple[float, list[str]]:
    """
    Compute fuzzy coverage: fraction of keywords that appear in `text`
    with similarity >= `threshold`.

    Returns (ratio, missing_keywords).

    - `threshold` is a 0–100 similarity score from `thefuzz`.
    - `scorer` can be `fuzz.partial_ratio`, `fuzz.token_set_ratio`, etc.
    """
    if not keywords:
        return 1.0, []

    t = text.lower()
    missing: list[str] = []
    matched_count = 0

    for k in keywords:
        k_norm = k.lower()
        score = scorer(k_norm, t)
        if score >= threshold:
            matched_count += 1
        else:
            missing.append(k)

    ratio = matched_count / len(keywords)
    return ratio, missing


def build_rewrite_system_instructions(
    has_keywords: bool, use_markers: bool = True
) -> str:
    """When has_keywords is False, do NOT include keywords_used in the required JSON schema."""
    # JSON schema line
    if use_markers:
        schema = f'{{"replacement": "{BEGIN_REPL}...{END_REPL}", "did_change": bool, "did_not_change_reason": str'
    else:
        schema = '{"replacement": str, "did_change": bool'
    if has_keywords:
        schema += ', "keywords_used": [str]'
    schema += "}"

    prompt = get_langfuse_client().get_prompt("rewrite/system")
    system_prompt = (
        Template(prompt.get_langchain_prompt())
        .render(keywords=has_keywords, json_schema=schema)
        .strip()
    )
    return system_prompt


def build_generate_system_instructions(
    has_keywords: bool, use_markers: bool = True
) -> str:
    """When has_keywords is False, do NOT include keywords_used in the required JSON schema."""
    # JSON schema line
    if use_markers:
        schema = f'{{"replacement": "{BEGIN_REPL}...{END_REPL}", "did_generate": bool'
    else:
        schema = '{"replacement": str, "did_generate": bool'
    if has_keywords:
        schema += ', "keywords_used": [str]'
    schema += "}"

    prompt = get_langfuse_client().get_prompt("generate/system")
    system_prompt = (
        Template(prompt.get_langchain_prompt())
        .render(keywords=has_keywords, json_schema=schema)
        .strip()
    )
    return system_prompt


# ---------------------------
# SSE utility streams
# ---------------------------


def make_not_found_stream(meta: dict[str, Any]) -> AsyncIterator[bytes]:
    async def _gen() -> AsyncIterator[bytes]:
        yield b"event: stream_open\ndata: {}\n\n"
        yield f"event: no_op\ndata: {json.dumps(meta)}\n\n".encode()
        yield b"event: stream_done\ndata: {}\n\n"
        await asyncio.sleep(0.05)

    return _gen()


# ---------------------------
# Prompt rendering
# ---------------------------


def render_prompt(prompt_name: str, ctx: dict[str, Any]) -> str:
    langfuse = get_langfuse_client()
    prompt = langfuse.get_prompt(prompt_name)
    return Template(prompt.get_langchain_prompt()).render(**ctx).strip()


def strip_markers(s: str) -> str:
    return s.replace(BEGIN_REPL, "").replace(END_REPL, "")


# ---------------------------
# Line / block-prefix helpers
# ---------------------------


def line_bounds(s: str, idx: int) -> tuple[int, int]:
    """Return (line_start_idx, line_end_idx) around idx (end exclusive)."""
    ls = s.rfind("\n", 0, idx) + 1
    le = s.find("\n", idx)
    if le == -1:
        le = len(s)
    return ls, le


def line_prefix_end(line_text: str) -> int:
    """Return index where content starts (after any block prefix)."""
    for rx in _BLOCK_PREFIXES:
        m = rx.match(line_text)
        if m:
            return m.end()
    return 0


def strip_first_line_block_prefix(text: str) -> str:
    """If the FIRST line of text starts with a block prefix, remove it."""
    first_line_end = text.find("\n")
    if first_line_end == -1:
        first_line_end = len(text)
    first = text[:first_line_end]
    rest = text[first_line_end:]
    for rx in _BLOCK_PREFIXES:
        m = rx.match(first)
        if m:
            first = first[m.end() :]
            return first + rest
    return text


# ---------------------------
# Selection preparation
# ---------------------------


def prepare_rewrite_selection(
    selection: str,
    current_section: str,
    operation: RewriteOperation,
    selection_start: int | None = None,
    selection_end: int | None = None,
) -> tuple[str, int | None, int | None]:
    # Trim inline decorators from selection for robust matching,
    # but remember what user included to re-expand later.
    start_decorator = None
    end_decorator = None
    for dec in INLINE_DECOS:
        if selection.startswith(dec):
            start_decorator = dec
            selection = selection[len(dec) :]
            break
    for dec in INLINE_DECOS:
        if selection.endswith(dec):
            end_decorator = dec
            selection = selection[: -len(dec)]
            break

    span = find_selection_span(
        current_section=current_section,
        selection=selection,
        selection_start=selection_start,
        selection_end=selection_end,
    )
    if span is None:
        return selection, None, None
    sel_start, sel_end = span

    # Re-expand if the original source has symmetric decorators adjacent
    if start_decorator:
        if current_section[:sel_start].endswith(start_decorator):
            sel_start -= len(start_decorator)
            selection = start_decorator + selection
    if end_decorator:
        if current_section[sel_end:].startswith(end_decorator):
            sel_end += len(end_decorator)
            selection = selection + end_decorator

    return selection, sel_start, sel_end
