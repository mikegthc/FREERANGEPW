import json
import re

from typing import Any

MASK_PATTERNS = {
    # order matters: earlier masks run first
    "URL": re.compile(r"(https?://[^\s)>\]]+)", re.IGNORECASE),
    "VERSION": re.compile(r"\bv?\d+(?:\.\d+){1,3}\b"),
    "CITATION": re.compile(r"\[\d+(?:,\s*\d+)*\]"),  # [1], [1, 2]
    "INLINE_CODE": re.compile(r"`[^`]+`"),
    "CODE_FENCE": re.compile(r"```[\s\S]*?```", re.MULTILINE),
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


def find_selection_span(
    current_section: str,
    selection: str,
    selection_start: int | None,
    selection_end: int | None,
) -> tuple[int, int] | None:
    """Return (start, end) of the selection inside current_section, or None if not found.

    Prefers explicit offsets; falls back to first exact match.
    """
    if selection_start is not None and selection_end is not None:
        piece = current_section[selection_start:selection_end]
        if piece == selection:
            return (selection_start, selection_end)
        # tolerate minor whitespace mismatch (normalize spaces)
        if " ".join(piece.split()) == " ".join(selection.split()):
            return (selection_start, selection_end)

    # Fallback: whitespace-tolerant exact match
    # Replace any whitespace runs in `selection` with a pattern that matches
    # any run of whitespace *including* non-breaking spaces.
    parts = re.split(r"\s+", selection.strip())
    if not parts:  # selection is all whitespace
        return None

    ws = r"(?:\s|\u00A0)+"
    pattern = re.compile(ws.join(re.escape(p) for p in parts), flags=re.DOTALL)

    m = pattern.search(current_section)
    if m:
        start, end = m.span()
        return _expand_if_edge_is_space(current_section, start, end)

    return None


def json_sanitize_and_load(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Try to parse JSON from model output robustly.

    Returns (obj, error_message).
    """
    s = raw.strip()
    # Common case: the model returns extra text. Try to extract the first {...} block.
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = s[start : end + 1]
    else:
        candidate = s

    try:
        return json.loads(candidate), None
    except Exception as e:
        return None, f"invalid_json: {e}"
