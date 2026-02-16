import html
import re
import unicodedata
from collections.abc import Sequence
from typing import TypedDict

from mistletoe import Document


# ============================================================================
# Public API
# ============================================================================
def normalise_markdown(md: str) -> str:
    """Run all normalisation passes on *md*."""
    # ---------------------------------------------------------------- I/O
    md = html.unescape(md)
    md = unicodedata.normalize("NFC", md)

    # ---------------------------------------------------------------- Whitespace
    md = _trim_trailing_whitespace(md)
    md = _collapse_multiple_blank_lines(md)

    # ---------------------------------------------------------------- Tables
    md = _bridge_table_sections(md)
    md = _remove_internal_blank_lines(md)  # inside tables
    md = _insert_missing_separators(md)
    md = _clean_table_syntax(md)

    # ---------------------------------------------------------------- Content blocks
    md = _fix_headings(md)
    md = _normalise_bullets(md)

    return md


# ============================================================================
# 1. Basic whitespace passes
# ============================================================================
def _trim_trailing_whitespace(text: str) -> str:
    return re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)


def _collapse_multiple_blank_lines(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text)


# ============================================================================
# 2. Table helpers (your originals, unchanged)
# ============================================================================
def _bridge_table_sections(md: str) -> str:
    """Detects *short* blocks of text sitting between two table rows and converts them into a single table row.

    Includes a safeguard (MAX_BRIDGE_LINES): if the text block is too long, we assume it is NOT part of the table and
    treat it as a distinct section.
    """
    lines = md.splitlines()
    out = []
    pending_buffer: list[str] = []
    last_table_cols = 0

    # How many lines of text are allowed between table rows before we decide
    # it's actually a new section, not a broken table part?
    MAX_BRIDGE_LINES = 10

    for line in lines:
        stripped = line.strip()

        # --- 1. Is this a table row? ---
        if stripped.startswith("|"):
            current_cols = max(1, line.count("|") - 1)

            # We hit a table row. Do we have pending text?
            if pending_buffer:
                # We only bridge if we are 'connected' to a previous table
                # AND the buffer didn't overflow our safety limit.
                if last_table_cols > 0:
                    content_parts = [x.strip() for x in pending_buffer if x.strip()]

                    if content_parts:
                        # Join into one cell
                        cell_content = "<br>".join(content_parts)
                        empty_cells = " |" * (last_table_cols - 1)
                        bridge_row = f"| {cell_content} |{empty_cells}"
                        out.append(bridge_row)
                    # (If buffer was only empty lines, we essentially swallow them here)
                else:
                    # Logic for when we aren't tracking a table or safety limit was hit previously
                    out.extend(pending_buffer)

                pending_buffer = []

            out.append(line)
            last_table_cols = current_cols

        # --- 2. Not a table row ---
        else:
            pending_buffer.append(line)

            # --- THE FIX: Circuit Breaker ---
            # If we accumulate too much text, assume the previous table is finished.
            if len(pending_buffer) > MAX_BRIDGE_LINES:
                out.extend(pending_buffer)
                pending_buffer = []
                last_table_cols = 0  # Stop trying to bridge to the next table

    # Flush remaining buffer at EOF
    if pending_buffer:
        out.extend(pending_buffer)

    return "\n".join(out)


def _clean_table_syntax(md: str) -> str:
    """
    1. Collapses multiple <br> tags (with optional whitespace) into one.
    2. Converts markdown headers (### Text) inside tables to Bold (**Text**),
       as headers are not strictly allowed inside table cells.
    """
    lines = md.splitlines()
    out = []

    # Regex to find multiple <br> separated by whitespace
    # Matches: <br>  <br> <br>  ->  <br>
    _MULTI_BR_RE = re.compile(r"(?:\s*<br>\s*){2,}", re.IGNORECASE)

    # Regex to find Headers (### Text) inside a line.
    # We look for 1-6 hashes, a space, and then capture text until
    # we hit a pipe |, a <br>, or the end of the line.
    # _HEADER_RE = re.compile(r"#{1,6}\s+([^|<]+)")

    for line in lines:
        # Only apply these fixes if we are inside a table row
        if line.strip().startswith("|"):

            # 1. Collapse multiple breaks
            line = _MULTI_BR_RE.sub("<br>", line)

            # 2. Convert Headers to Bold
            # Note: Standard Markdown headers require a space after #.
            # URLs like .../#anchor won't be affected.
            # line = _HEADER_RE.sub(r"**\1**", line)

        out.append(line)

    return "\n".join(out)


def _remove_internal_blank_lines(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    for i, line in enumerate(lines):
        if not line.strip():  # blank candidate
            if (
                0 < i < len(lines) - 1
                and lines[i - 1].lstrip().startswith("|")
                and lines[i + 1].lstrip().startswith("|")
            ):
                continue  # skip – it’s inside a table
        out.append(line)
    return "\n".join(out)


_TABLE_BLOCK = re.compile(r"((?:^[ \t]*\|[^\n]*\n?)+)", re.MULTILINE)
_SEP_RE = re.compile(r"^\s*\|(?:\s*:?-+:?\s*\|)+\s*$")


def _insert_missing_separators(md: str) -> str:
    def patch(block: str) -> str:
        rows = [r for r in block.rstrip("\n").split("\n") if r.strip()]
        if len(rows) < 2 or _SEP_RE.fullmatch(rows[1]):
            return block  # already valid
        cols = rows[0].count("|") - 1  # outer pipes excluded
        sep = "|" + "|".join([" --- "] * cols) + "|"
        return "\n".join([rows[0], sep, *rows[1:]]) + "\n"

    return _TABLE_BLOCK.sub(lambda m: patch(m.group(0)), md)


# ============================================================================
# 3. Headings
# ============================================================================
_SETEXT_TOP_RE = re.compile(r"^\s*(?:={3,}|-{3,})\s*$")  # ≥3 chars
_DUP_ATX_PREFIX_RE = re.compile(
    r"^(\s*)(#{1,6})(?:\s+\2)+\s*(.*)$"
)  #  ^indent hashes, one-or-more repeats of the same hashes  ## ## text, ### ### text


def _fix_headings(md: str) -> str:
    lines, fixed, i = md.splitlines(), [], 0
    while i < len(lines):
        line = lines[i]

        # ATX: add missing space after hash-run (but leave '## ' alone)
        if line.lstrip().startswith("#"):
            # 0) Collapse "## ## Heading" -> "## Heading" (also works for "## ## ## Heading")
            line = _DUP_ATX_PREFIX_RE.sub(r"\1\2 \3", line)

            # 1) Ensure a space after the hash-run
            line = re.sub(r"^(#+)([^\s#])", r"\1 \2", line)
            fixed.append(line)
            i += 1
            continue

        # Setext → ATX  (only if underline has ≥3 chars now)
        if i > 0 and _SETEXT_TOP_RE.fullmatch(line) and not lines[i - 1].lstrip().startswith("#"):
            level = 1 if line.strip()[0] == "=" else 2
            fixed[-1] = f"{'#' * level} {lines[i - 1].strip()}"
            i += 2
            continue

        fixed.append(line)
        i += 1
    return "\n".join(fixed)


# ============================================================================
# 4. Lists
# ============================================================================
_HR_RE = re.compile(r"^\s*(?:[*-_]\s*){3,}$")  # real <hr>, ≥3 chars
_BULLET_RE = re.compile(r"^([ \t]*)([*+-])\s+(.*)")
_BULLET_MARKER_ONLY_RE = re.compile(r"^([ \t]*)([*+-])\s*$")


def _normalise_bullets(md: str) -> str:
    """• Unify bullet marker to ‘-’ • Merge “marker on own line + text on next line” into one • Skip blanks
    *inside* a list • Leave horizontal rules (*** --- ___) untouched • **Ensure one blank line after the list
    ends**"""
    out: list[str] = []
    lines = md.splitlines()
    i, in_list = 0, False

    while i < len(lines):
        line = lines[i]

        # 1) Horizontal rule – keep verbatim, break list if any
        if _HR_RE.fullmatch(line):
            if in_list and out and out[-1].strip():
                out.append("")  # blank line after list
            in_list = False
            out.append(line)
            i += 1
            continue

        # 2) Bullet with inline text   “- text …”
        m = _BULLET_RE.match(line)
        if m:
            out.append(f"{m.group(1)}- {m.group(3)}")  # standardise to '-'
            in_list = True
            i += 1
            continue

        # 3) Bullet marker *alone* on a line
        m = _BULLET_MARKER_ONLY_RE.match(line)
        if m:
            indent = m.group(1)
            # grab next non-blank line as the bullet content
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                out.append(f"{indent}- {lines[j].strip()}")
                in_list = True
                i = j + 1
                # swallow following blank lines inside the list group
                while i < len(lines) and not lines[i].strip():
                    i += 1
                continue

        # 4) Any other line
        if in_list:
            # end of list – ensure exactly one blank line before non-list block
            if out and out[-1].strip():
                out.append("")
            in_list = False
        out.append(line)
        i += 1

    # final file: if still “inside” list, make sure it ends with a newline
    if in_list and out and out[-1].strip():
        out.append("")

    return "\n".join(out)


def _grab_source_chunk(
    lines: Sequence[str], start_idx: int | None, next_start_idx: int | None
) -> str:
    end_idx = (next_start_idx or len(lines)) - 1
    return "\n".join(lines[start_idx : end_idx + 1]).rstrip()


class SectionData(TypedDict):
    type: str
    level: int | None
    content: str


def md_to_section_list(md_text: str) -> list[SectionData]:
    # --------------------- render markdown → token list -------------------
    doc = Document(md_text)
    lines = md_text.splitlines()

    flat: list[SectionData] = []
    # --- FAQ detection disabled ---
    # faq_q_first = faqs[0]["question"].strip()
    # faq_a_last = faqs[-1]["answer"].strip()
    # is_faq_section = False
    if doc.children is None:
        return flat
    for i, tok in enumerate(doc.children):
        start = tok.line_number - 1
        next_start = (
            doc.children[i + 1].line_number - 1 if i + 1 < len(doc.children) else None
        )
        content = _grab_source_chunk(lines, start, next_start)

        flat.append(
            {
                "type": tok.__class__.__name__,
                "level": getattr(tok, "level", None),
                "content": content,
            }
        )

        # --- FAQ end toggle disabled ---
        # if is_faq_section and fuzz.token_sort_ratio(faq_a_last, content) > 70:
        #     is_faq_section = False
    return flat
