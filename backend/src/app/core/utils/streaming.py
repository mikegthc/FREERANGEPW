import json
import re
from typing import Any

MASK_PATTERNS = {
    # order matters: earlier masks run first
    "URL": re.compile(r"(https?://[^\s)>\]]+)", re.IGNORECASE),
    "VERSION": re.compile(r"\bv?\d+(?:\.\d+){1,3}\b"),
    "CITATION": re.compile(r"\[\d+(?:,\s*\d+)*\]"),  # [1], [1, 2]
    "CODE_FENCE": re.compile(r"```[\s\S]*?```", re.MULTILINE),
    "INLINE_CODE": re.compile(r"`[^`]+`"),
}


BEGIN_REPL = "<<BEGIN_REPLACEMENT>>"
END_REPL = "<<END_REPLACEMENT>>"

class JSONStringDecoder:
    """Incrementally decodes JSON string escape sequences (\\n, \\t, \\\", \\\\, \\uXXXX).

    Feed raw JSON string bytes (without surrounding quotes) and get decoded text.
    """

    def __init__(self) -> None:
        self._escape = False
        self._u_pending = 0
        self._u_buf: list[str] = []

    def feed(self, s: str) -> str:
        out = []
        i = 0
        while i < len(s):
            ch = s[i]

            # Pending \uXXXX sequence
            if self._u_pending > 0:
                if ch and ch.lower() in "0123456789abcdef":
                    self._u_buf.append(ch)
                    self._u_pending -= 1
                    if self._u_pending == 0:
                        try:
                            codepoint = int("".join(self._u_buf), 16)
                            out.append(chr(codepoint))
                        except Exception:
                            # Fallback: emit raw literal if malformed
                            out.append("\\u" + "".join(self._u_buf))
                        self._u_buf.clear()
                else:
                    # Malformed; flush buffer as literals
                    out.append("\\u" + "".join(self._u_buf))
                    self._u_buf.clear()
                    self._u_pending = 0
                    # Reprocess current char normally
                    continue
                i += 1
                continue

            if self._escape:
                self._escape = False
                if ch == '"':
                    out.append('"')
                elif ch == "\\":
                    out.append("\\")
                elif ch == "/":
                    out.append("/")
                elif ch == "b":
                    out.append("\b")
                elif ch == "f":
                    out.append("\f")
                elif ch == "n":
                    out.append("\n")
                elif ch == "r":
                    out.append("\r")
                elif ch == "t":
                    out.append("\t")
                elif ch == "u":
                    self._u_pending = 4
                    self._u_buf = []
                else:
                    # Unknown escape, pass through literally
                    out.append("\\" + ch)
                i += 1
                continue

            if ch == "\\":
                self._escape = True
            else:
                out.append(ch)
            i += 1

            # Note: surrounding quotes are not included in the input; we don't handle them here.

        return "".join(out)


class ReplacementStreamer:
    """Finds BEGIN_REPL/END_REPL markers in the streaming JSON output and incrementally decodes only the substring
    between them using JSONStringDecoder."""

    def __init__(self, begin_marker: str = BEGIN_REPL, end_marker: str = END_REPL):
        self.begin = begin_marker
        self.end = end_marker
        self._prebuf = ""  # for detecting begin across chunk boundaries
        self._after_begin_buf = ""  # buffer after begin, before potential end
        self._found_begin = False
        self._found_end = False
        self._decoder = JSONStringDecoder()

    @property
    def found_begin(self) -> bool:
        return self._found_begin

    @property
    def found_end(self) -> bool:
        return self._found_end

    def feed(self, chunk: str) -> list[str]:
        """Feed a raw JSON text chunk (part of the streamed model output).

        Returns a list of decoded substrings to emit as replacement deltas.
        """
        out: list[str] = []
        if self._found_end:
            return out

        if not self._found_begin:
            data = self._prebuf + chunk
            idx = data.find(self.begin)
            if idx == -1:
                # Keep overlap tail for next chunk to catch split markers
                keep = len(self.begin) - 1
                self._prebuf = data[-keep:] if len(data) > keep else data
                return out
            # Found begin
            self._found_begin = True
            self._prebuf = ""
            # Buffer after begin marker (may also contain the end marker)
            self._after_begin_buf = data[idx + len(self.begin) :]

        else:
            # Already began; just append more payload
            self._after_begin_buf += chunk

        # Process payload after begin; stream everything up to (but not including) END marker.
        while True:
            if self._found_end:
                break
            idx_end = self._after_begin_buf.find(self.end)
            if idx_end == -1:
                # Stream everything except a small tail to safely detect END across boundaries
                tail_keep = len(self.end) - 1
                safe_len = max(0, len(self._after_begin_buf) - tail_keep)
                if safe_len > 0:
                    to_decode = self._after_begin_buf[:safe_len]
                    decoded = self._decoder.feed(to_decode)
                    if decoded:
                        out.append(decoded)
                    self._after_begin_buf = self._after_begin_buf[safe_len:]
                break
            else:
                # We have the end marker within buffer
                to_decode = self._after_begin_buf[:idx_end]
                decoded = self._decoder.feed(to_decode)
                if decoded:
                    out.append(decoded)
                # Consume end marker and mark done
                self._after_begin_buf = self._after_begin_buf[idx_end + len(self.end) :]
                self._found_end = True
                break

        return out


def mask_text(text: str) -> tuple[str, dict[str, str]]:
    """Replace protected spans with unique placeholders.

    Returns masked_text and dict placeholder->original.
    """
    mapping: dict[str, str] = {}
    counter = 1
    working = text

    for label, pattern in MASK_PATTERNS.items():

        def repl(m: re.Match) -> str:
            nonlocal counter
            placeholder = f"__{label}_{counter}__"
            mapping[placeholder] = m.group(0)
            counter += 1
            return placeholder

        working = pattern.sub(repl, working)

    return working, mapping


def restore_text(masked: str, mapping: dict[str, str]) -> tuple[str, bool, list[str]]:
    """Restore placeholders.

    Returns (restored_text, ok, missing_placeholders).
    """
    missing: list[str] = []
    restored = masked
    for ph, original in mapping.items():
        if ph not in restored:
            missing.append(ph)
        else:
            restored = restored.replace(ph, original)
    ok = len(missing) == 0
    return restored, ok, missing

_WS = {"\u00a0"}  # NBSP


def _is_space(ch: str) -> bool:
    return ch.isspace() or ch in _WS


def _expand_if_edge_is_space(s: str, start: int, end: int) -> tuple[int, int]:
    # expand left if first char of the slice is space
    if start < len(s) and start > 0 and _is_space(s[start]):
        start -= 1
    # expand right if last char of the slice is space
    if end > 0 and end < len(s) and _is_space(s[end - 1]):
        end += 1
    return start, end


NBSP = "\u00a0"

# ---------- Block prefix patterns (line-leading) ----------
RE_ATX = re.compile(r"^(#{1,6})[ \t]*")  # ###, ##, #
RE_BQ = re.compile(r"^[ \t]*(?:>+[ \t]*)+")  # >, >>, > >
RE_UL = re.compile(r"^[ \t]*([-+*])[ \t]+")  # -, +, *
RE_OL = re.compile(r"^[ \t]*([0-9]{1,9}[.)])[ \t]+")  # 1. 2) etc.
RE_TASK = re.compile(
    r"^[ \t]*([-+*]|[0-9]{1,9}[.)])[ \t]+\[( |x|X)\][ \t]+"
)  # - [x] foo

# Inline emphasis markers we’re willing to ignore for matching
INLINE_EMPH = {"*", "_"}
INLINE_STRONG = {"**", "__"}
INLINE_DECOS = sorted(list(INLINE_STRONG | INLINE_EMPH), key=len, reverse=True)

WS_RE = re.compile(r"(?:\s|\u00A0)+", flags=re.DOTALL)


def _line_prefix_span(line: str) -> tuple[int, int]:
    """Return the slice [0:idx) that corresponds to a line-leading block prefix."""
    # Task must be checked before UL/OL since it includes the bullet
    m = RE_TASK.match(line)
    if m:
        return (0, m.end())
    for rx in (RE_ATX, RE_BQ, RE_UL, RE_OL):
        m = rx.match(line)
        if m:
            return (0, m.end())
    return (0, 0)


def _strip_inline_emphasis(text: str, keep_code: bool = True) -> str:
    """Remove bare * _ ** __ that are not inside backticks."""
    out = []
    i = 0
    in_code = False
    while i < len(text):
        ch = text[i]
        if ch == "`":
            # toggle code span (no nesting complexity here—good enough for selections)
            in_code = not in_code
            out.append(ch)
            i += 1
            continue
        if not in_code:
            # Try ** / __ first
            if text.startswith("**", i) or text.startswith("__", i):
                i += 2
                continue
            if ch in ("*", "_"):
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def _normalize_with_map(md: str, strip_inline: bool = True) -> tuple[str, list[int]]:
    """Produce a normalized view of `md` and a mapping from normalized idx -> original idx.

    Normalization:
      - collapse all whitespace (incl NBSP) runs to a single space
      - drop line-leading block prefixes (ATX, list markers, blockquotes, task markers)
      - optionally drop inline emphasis markers (*, _, **, __) but leave backtick code intact
    Returns: (norm_text, norm_to_orig_idx)
    """
    norm_chars = []
    norm_to_orig = []

    i_orig = 0
    # First: split by lines so we can drop block prefixes on each line;
    # we must still build a full-file mapping, so track absolute offsets.
    lines = md.splitlines(keepends=True)
    abs_pos = 0
    for line in lines:
        # Identify newline chars (we keep them as is before whitespace collapse stage)
        content = line
        # Drop block prefix
        start, end = _line_prefix_span(content)
        kept = content[end:]  # without the block prefix
        # Optionally strip inline emphasis
        kept_processed = _strip_inline_emphasis(kept) if strip_inline else kept

        # Now append chars of kept_processed with mapping back to original indices.
        # We need to walk the original 'kept' and the processed 'kept_processed' in sync.
        # Easiest: create a per-char mapping by scanning and skipping inline markers.
        j_orig = 0
        j_proc = 0
        while j_orig < len(kept):
            if strip_inline and kept.startswith("**", j_orig):
                j_orig += 2
                continue
            if strip_inline and kept.startswith("__", j_orig):
                j_orig += 2
                continue
            if strip_inline and kept[j_orig] in ("*", "_"):
                j_orig += 1
                continue
            # regular char
            c = kept[j_orig]
            norm_chars.append(c)
            norm_to_orig.append(abs_pos + end + j_orig)  # map to original index
            j_orig += 1
            j_proc += 1

        # Keep original line ending, but normalize it later as whitespace
        if line.endswith(("\n", "\r")):
            nl_len = len(line) - len(line.rstrip("\r\n"))
            # Insert the exact newline chars into norm view so mapping stays simple
            for k in range(nl_len):
                norm_chars.append(line[-nl_len + k])
                norm_to_orig.append(abs_pos + len(line) - nl_len + k)

        abs_pos += len(line)

    # Collapse whitespace runs *in the normalized view*, but we need a *new* mapping.
    collapsed = []
    collapsed_map = []
    it = 0
    while it < len(norm_chars):
        # gather ws run
        if norm_chars[it].isspace() or norm_chars[it] == NBSP:
            # start of ws run
            j = it
            while j < len(norm_chars) and (
                norm_chars[j].isspace() or norm_chars[j] == NBSP
            ):
                j += 1
            # collapse to single space
            collapsed.append(" ")
            # map the collapsed space to the first original index of the run
            collapsed_map.append(norm_to_orig[it])
            it = j
        else:
            collapsed.append(norm_chars[it])
            collapsed_map.append(norm_to_orig[it])
            it += 1

    norm_text = "".join(collapsed)
    return norm_text, collapsed_map


def _ws_tolerant_regex(s: str) -> re.Pattern:
    parts = re.split(r"\s+", s.strip())
    ws = r"(?:\s|\u00A0)+"
    pattern = re.compile(ws.join(re.escape(p) for p in parts), flags=re.DOTALL)
    return pattern


def find_selection_span_mdaware(
    current_section: str, selection: str
) -> tuple[int, int] | None:
    """
    Markdown-aware selection finder:
    - normalize both sides (drop leading line prefixes, ignore inline emphasis, collapse ws)
    - find first match in normalized space
    - map back to original indices
    """
    norm_cur, cur_map = _normalize_with_map(current_section, strip_inline=True)
    norm_sel, _ = _normalize_with_map(selection, strip_inline=True)

    if not norm_sel.strip():
        return None

    # Find by simple substring first
    idx = norm_cur.find(norm_sel)
    if idx == -1:
        # Try whitespace-tolerant regex in normalized space (rare)
        rx = _ws_tolerant_regex(norm_sel)
        m = rx.search(norm_cur)
        if not m:
            return None
        n_start, n_end = m.span()
    else:
        n_start, n_end = idx, idx + len(norm_sel)

    # Map back to original indices using the collapsed mapping
    # Guard rails: indices can land on spaces that came from multiple originals—OK to choose the mapped idx.
    sel_start = cur_map[n_start]
    # For end, map to last char of selection; +(-1) because end is exclusive; then +1 to exclusive in original
    sel_end_incl_norm = n_end - 1
    sel_end = cur_map[sel_end_incl_norm] + 1
    return (sel_start, sel_end)


# ------------- Your adapter with decorator re-expansion ----------------


def _expand_edges_for_decorators(
    selection: str, current_section: str, sel_start: int, sel_end: int
) -> tuple[int, int, str]:
    """Re-apply symmetric inline decorators (** __ * _) at edges if they are present in the source immediately
    adjacent to the located span and were originally included by the user."""
    # detect whether selection string begins/ends with decorators
    start_deco = None
    end_deco = None
    for dec in INLINE_DECOS:
        if selection.startswith(dec):
            start_deco = dec
        if selection.endswith(dec):
            end_deco = dec

    if start_deco:
        # If source immediately before sel_start ends with the same decorator, include it
        left = current_section[:sel_start]
        if left.endswith(start_deco):
            sel_start -= len(start_deco)
    if end_deco:
        right = current_section[sel_end:]
        if right.startswith(end_deco):
            sel_end += len(end_deco)

    return sel_start, sel_end, selection


# ---------- Public function: drop-in replacement for your finder ----------


def find_selection_span(
    current_section: str,
    selection: str,
    selection_start: int | None,
    selection_end: int | None,
) -> tuple[int, int] | None:
    """Keep your existing fast paths, but fall back to markdown-aware search."""
    if selection_start is not None and selection_end is not None:
        piece = current_section[selection_start:selection_end]
        if piece == selection:
            return (selection_start, selection_end)
        if " ".join(piece.split()) == " ".join(selection.split()):
            return (selection_start, selection_end)

    # New: markdown-aware matching
    return find_selection_span_mdaware(current_section, selection)


def json_sanitize_and_load(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Try to parse JSON from model output robustly.

    Returns (obj, error_message).
    """
    s = raw.strip()

    # Common case: the model returns extra text. Try to extract the first {...} block.
    start = s.find("{")
    end = s.rfind("}")
    # TODO: if start and end are -1, try [...] block?
    if start != -1 and end != -1 and end > start:
        candidate = s[start : end + 1]
    else:
        candidate = s

    # 1) First, try as-is
    try:
        return json.loads(candidate), None
    except json.JSONDecodeError as e:
        # 2) If we hit invalid control characters, try to escape them
        if "Invalid control character" in str(e):
            # Replace *actual* control chars with JSON escapes.
            # This does NOT touch already-correct '\\n' sequences from the LLM.
            fixed = (
                candidate.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
            )
            try:
                return json.loads(fixed), None
            except Exception as e2:
                return None, f"invalid_json_after_control_char_fix: {e2}; original: {e}"

        # Other JSON errors: just bubble up
        return None, f"invalid_json: {e}"
    except Exception as e:
        return None, f"invalid_json: {e}"
