import html
import re
import unicodedata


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
    md = _remove_internal_blank_lines(md)  # inside tables
    md = _insert_missing_separators(md)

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
_SETEXT_TOP_RE = re.compile(r"^\s*(=+|-+)\s*$", re.MULTILINE)


def _fix_headings(md: str) -> str:
    lines, fixed, i = md.splitlines(), [], 0

    while i < len(lines):
        line = lines[i]

        # ATX: ensure single space *only when missing*
        if line.lstrip().startswith("#"):
            line = re.sub(r"^(#+)([^\s#])", r"\1 \2", line)
            fixed.append(line)
            i += 1
            continue

        # Setext → ATX (unchanged logic)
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
_HR_RE = re.compile(r"^\s*(?:[*-_]\s*){3,}$")


def _normalise_bullets(md: str) -> str:
    """Standardise bullet marker to '-' and drop blank lines *inside* list, but leave horizontal rules (*** ---
    ___) untouched."""
    out, lines, in_list = [], md.splitlines(), False

    for idx, line in enumerate(lines):
        # ---------- 1) TRUE HORIZONTAL RULE?  ------------------------------
        if _HR_RE.fullmatch(line):
            in_list = False  # break any running list
            out.append(line)  # keep it verbatim
            continue

        # ---------- 2) BULLET ITEM?  ---------------------------------------
        m = re.match(r"^([ \t]*)([*+-])\s+(.*)", line)
        if m:
            indent, content = m.group(1), m.group(3)
            out.append(f"{indent}- {content}")  # unify bullet to '-'
            in_list = True
            continue

        # ---------- 3) BLANK INSIDE LIST?  ---------------------------------
        if in_list and not line.strip():
            nxt = lines[idx + 1] if idx + 1 < len(lines) else ""
            if re.match(r"^[ \t]*([*+-]|\d+\.)\s+", nxt):
                continue  # skip blank within list item group

        in_list = False
        out.append(line)

    return "\n".join(out)
