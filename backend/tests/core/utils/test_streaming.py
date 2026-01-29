"""Tests for streaming utility functions.

Tests cover:
- JSONStringDecoder: Incremental JSON escape sequence decoding
- ReplacementStreamer: Marker-based streaming content extraction
- mask_text/restore_text: Protected span masking and restoration
- find_selection_span_mdaware/find_selection_span: Markdown-aware text selection
- json_sanitize_and_load: Robust JSON parsing from model output
"""

from typing import Any

import pytest

from src.app.core.utils.streaming import (
    BEGIN_REPL,
    END_REPL,
    JSONStringDecoder,
    ReplacementStreamer,
    find_selection_span,
    find_selection_span_mdaware,
    json_sanitize_and_load,
    mask_text,
    restore_text,
)


# ============================================================================
# Tests for JSONStringDecoder - Basic Escapes
# ============================================================================


@pytest.mark.unit
class TestJSONStringDecoderBasicEscapes:
    """Tests for basic JSON escape sequence decoding."""

    @pytest.mark.parametrize(
        ("input_str", "expected"),
        [
            ("\\n", "\n"),
            ("\\t", "\t"),
            ("\\r", "\r"),
            ('\\"', '"'),
            ("\\\\", "\\"),
            ("\\/", "/"),
            ("\\b", "\b"),
            ("\\f", "\f"),
        ],
        ids=[
            "newline",
            "tab",
            "carriage_return",
            "quote",
            "backslash",
            "solidus",
            "backspace",
            "formfeed",
        ],
    )
    def test_single_escape_sequence(self, input_str: str, expected: str) -> None:
        """Test each standard JSON escape sequence decodes correctly."""
        decoder = JSONStringDecoder()
        result = decoder.feed(input_str)
        assert result == expected

    def test_multiple_escapes_in_sequence(self) -> None:
        """Test multiple escape sequences in a single string."""
        decoder = JSONStringDecoder()
        result = decoder.feed("Hello\\nWorld\\t!")
        assert result == "Hello\nWorld\t!"

    def test_mixed_text_and_escapes(self) -> None:
        """Test text interleaved with escape sequences."""
        decoder = JSONStringDecoder()
        result = decoder.feed('Line1\\nLine2\\r\\nLine3\\"quoted\\"')
        assert result == 'Line1\nLine2\r\nLine3"quoted"'

    def test_no_escapes_passthrough(self) -> None:
        """Test plain text without escapes passes through unchanged."""
        decoder = JSONStringDecoder()
        result = decoder.feed("Hello World")
        assert result == "Hello World"

    def test_empty_string(self) -> None:
        """Test empty string returns empty string."""
        decoder = JSONStringDecoder()
        result = decoder.feed("")
        assert result == ""


# ============================================================================
# Tests for JSONStringDecoder - Unicode Escapes
# ============================================================================


@pytest.mark.unit
class TestJSONStringDecoderUnicode:
    """Tests for \\uXXXX Unicode escape decoding."""

    @pytest.mark.parametrize(
        ("input_str", "expected"),
        [
            ("\\u0041", "A"),
            ("\\u0061", "a"),
            ("\\u00e9", "é"),
            ("\\u00E9", "é"),
            ("\\u2764", "❤"),
            ("\\u0000", "\x00"),
        ],
        ids=[
            "uppercase_A",
            "lowercase_a",
            "e_acute_lower",
            "e_acute_upper",
            "heart_emoji",
            "null_char",
        ],
    )
    def test_unicode_escape(self, input_str: str, expected: str) -> None:
        """Test Unicode escape sequences decode to correct characters."""
        decoder = JSONStringDecoder()
        result = decoder.feed(input_str)
        assert result == expected

    def test_unicode_mixed_case_hex(self) -> None:
        """Test Unicode escapes with mixed case hex digits."""
        decoder = JSONStringDecoder()
        result = decoder.feed("\\u00Ff")
        assert result == "\u00ff"

    def test_multiple_unicode_escapes(self) -> None:
        """Test multiple consecutive Unicode escapes."""
        decoder = JSONStringDecoder()
        result = decoder.feed("\\u0048\\u0065\\u006c\\u006c\\u006f")
        assert result == "Hello"

    def test_unicode_with_surrounding_text(self) -> None:
        """Test Unicode escape embedded in regular text."""
        decoder = JSONStringDecoder()
        result = decoder.feed("caf\\u00e9")
        assert result == "café"


# ============================================================================
# Tests for JSONStringDecoder - Cross-Chunk Handling
# ============================================================================


@pytest.mark.unit
class TestJSONStringDecoderCrossChunk:
    """Tests for escape sequences split across multiple feed() calls."""

    @pytest.mark.parametrize(
        ("chunks", "expected"),
        [
            (["text\\", "nmore"], "text\nmore"),
            (["\\", "n"], "\n"),
            (["\\", "t"], "\t"),
            (["\\", '"'], '"'),
            (["\\", "\\"], "\\"),
        ],
        ids=[
            "backslash_n_split",
            "lone_backslash_then_n",
            "lone_backslash_then_t",
            "lone_backslash_then_quote",
            "lone_backslash_then_backslash",
        ],
    )
    def test_basic_escape_split(
        self, chunks: list[str], expected: str
    ) -> None:
        """Test basic escapes split at backslash boundary."""
        decoder = JSONStringDecoder()
        result = "".join(decoder.feed(chunk) for chunk in chunks)
        assert result == expected

    @pytest.mark.parametrize(
        ("chunks", "expected"),
        [
            (["\\u", "0041"], "A"),
            (["\\u0", "041"], "A"),
            (["\\u00", "41"], "A"),
            (["\\u004", "1"], "A"),
            (["\\", "u0041"], "A"),
        ],
        ids=[
            "split_after_u",
            "split_after_u0",
            "split_after_u00",
            "split_after_u004",
            "split_at_backslash",
        ],
    )
    def test_unicode_escape_split(
        self, chunks: list[str], expected: str
    ) -> None:
        """Test Unicode escapes split at various positions."""
        decoder = JSONStringDecoder()
        result = "".join(decoder.feed(chunk) for chunk in chunks)
        assert result == expected

    def test_multiple_escapes_across_chunks(self) -> None:
        """Test multiple escapes spanning chunk boundaries."""
        decoder = JSONStringDecoder()
        chunks = ["\\n\\", "t\\", "r"]
        result = "".join(decoder.feed(chunk) for chunk in chunks)
        assert result == "\n\t\r"

    def test_unicode_then_text_across_chunks(self) -> None:
        """Test Unicode escape followed by text across chunks."""
        decoder = JSONStringDecoder()
        chunks = ["\\u0048", "ello"]
        result = "".join(decoder.feed(chunk) for chunk in chunks)
        assert result == "Hello"


# ============================================================================
# Tests for JSONStringDecoder - Malformed Sequences
# ============================================================================


@pytest.mark.unit
class TestJSONStringDecoderMalformed:
    """Tests for malformed escape sequence handling."""

    @pytest.mark.parametrize(
        ("input_str", "expected"),
        [
            ("\\x", "\\x"),
            ("\\a", "\\a"),
            ("\\z", "\\z"),
            ("\\1", "\\1"),
        ],
        ids=["backslash_x", "backslash_a", "backslash_z", "backslash_1"],
    )
    def test_unknown_escape_passthrough(
        self, input_str: str, expected: str
    ) -> None:
        """Test unknown escape sequences pass through as literals."""
        decoder = JSONStringDecoder()
        result = decoder.feed(input_str)
        assert result == expected

    def test_incomplete_unicode_then_invalid_hex(self) -> None:
        """Test Unicode escape with invalid hex character."""
        decoder = JSONStringDecoder()
        result = decoder.feed("\\u00GX")
        assert result == "\\u00GX"

    def test_incomplete_unicode_at_end(self) -> None:
        """Test incomplete Unicode escape at end of string."""
        decoder = JSONStringDecoder()
        result = decoder.feed("text\\u00")
        # Partial unicode remains in buffer, returns text processed so far
        assert result == "text"

    def test_unicode_invalid_after_two_digits(self) -> None:
        """Test Unicode escape with invalid char after two valid hex digits."""
        decoder = JSONStringDecoder()
        result = decoder.feed("\\u0GHI")
        assert "\\u0" in result

    def test_trailing_backslash(self) -> None:
        """Test trailing backslash at end of chunk."""
        decoder = JSONStringDecoder()
        result = decoder.feed("text\\")
        assert result == "text"
        # Feed more to complete escape
        result2 = decoder.feed("n")
        assert result2 == "\n"


# ============================================================================
# Tests for ReplacementStreamer - Basic Operations
# ============================================================================


@pytest.mark.unit
class TestReplacementStreamerBasic:
    """Tests for basic marker detection and content extraction."""

    def test_complete_markers_single_chunk(self) -> None:
        """Test detection of complete markers in single chunk."""
        streamer = ReplacementStreamer()
        result = streamer.feed(f"{BEGIN_REPL}content{END_REPL}")
        assert "".join(result) == "content"
        assert streamer.found_begin is True
        assert streamer.found_end is True

    def test_content_with_json_escapes(self) -> None:
        """Test that content between markers is decoded."""
        streamer = ReplacementStreamer()
        result = streamer.feed(f"{BEGIN_REPL}\\n\\t{END_REPL}")
        assert "".join(result) == "\n\t"

    def test_unicode_content(self) -> None:
        """Test Unicode content between markers."""
        streamer = ReplacementStreamer()
        result = streamer.feed(f"{BEGIN_REPL}\\u0048\\u0069{END_REPL}")
        assert "".join(result) == "Hi"

    def test_custom_markers(self) -> None:
        """Test streamer with custom marker strings."""
        streamer = ReplacementStreamer(
            begin_marker="[[START]]", end_marker="[[STOP]]"
        )
        result = streamer.feed("[[START]]data[[STOP]]")
        assert "".join(result) == "data"

    def test_properties_initial_state(self) -> None:
        """Test found_begin and found_end properties in initial state."""
        streamer = ReplacementStreamer()
        assert streamer.found_begin is False
        assert streamer.found_end is False


# ============================================================================
# Tests for ReplacementStreamer - Cross-Chunk Handling
# ============================================================================


@pytest.mark.unit
class TestReplacementStreamerCrossChunk:
    """Tests for markers split across chunk boundaries."""

    def test_begin_marker_split(self) -> None:
        """Test BEGIN marker split across two chunks."""
        streamer = ReplacementStreamer()
        mid = len(BEGIN_REPL) // 2
        chunk1 = BEGIN_REPL[:mid]
        chunk2 = BEGIN_REPL[mid:] + "X" + END_REPL

        out1 = streamer.feed(chunk1)
        out2 = streamer.feed(chunk2)

        assert "".join(out1 + out2) == "X"

    def test_end_marker_split(self) -> None:
        """Test END marker split across two chunks."""
        streamer = ReplacementStreamer()
        mid = len(END_REPL) // 2
        chunk1 = BEGIN_REPL + "Y" + END_REPL[:mid]
        chunk2 = END_REPL[mid:]

        out1 = streamer.feed(chunk1)
        out2 = streamer.feed(chunk2)

        assert "".join(out1 + out2) == "Y"

    def test_character_by_character_feed(self) -> None:
        """Test feeding content character by character."""
        streamer = ReplacementStreamer()
        full_content = BEGIN_REPL + "Z" + END_REPL
        results: list[str] = []

        for char in full_content:
            results.extend(streamer.feed(char))

        assert "".join(results) == "Z"

    def test_escape_split_across_chunks(self) -> None:
        """Test JSON escape sequence split across chunks."""
        streamer = ReplacementStreamer()
        chunk1 = BEGIN_REPL + "\\"
        chunk2 = "n" + END_REPL

        out1 = streamer.feed(chunk1)
        out2 = streamer.feed(chunk2)

        assert "".join(out1 + out2) == "\n"

    def test_long_content_incremental_output(self) -> None:
        """Test that long content streams incrementally."""
        streamer = ReplacementStreamer()
        content = "A" * 100
        chunk1 = BEGIN_REPL + content[:50]
        chunk2 = content[50:] + END_REPL

        out1 = streamer.feed(chunk1)
        out2 = streamer.feed(chunk2)

        assert "".join(out1 + out2) == content


# ============================================================================
# Tests for ReplacementStreamer - Edge Cases
# ============================================================================


@pytest.mark.unit
class TestReplacementStreamerEdgeCases:
    """Tests for edge cases: empty content, no markers, partial streams."""

    def test_no_markers_returns_empty(self) -> None:
        """Test that content without markers returns empty list."""
        streamer = ReplacementStreamer()
        result = streamer.feed("just plain text without markers")
        assert result == []
        assert streamer.found_begin is False

    def test_only_begin_marker_no_end(self) -> None:
        """Test stream with BEGIN but no END marker."""
        streamer = ReplacementStreamer()
        result = streamer.feed(BEGIN_REPL + "incomplete content")
        # Some content may be buffered, but found_end should be False
        assert streamer.found_begin is True
        assert streamer.found_end is False

    def test_empty_content_between_markers(self) -> None:
        """Test empty content between markers."""
        streamer = ReplacementStreamer()
        result = streamer.feed(f"{BEGIN_REPL}{END_REPL}")
        assert "".join(result) == ""
        assert streamer.found_end is True

    def test_feed_after_end_returns_empty(self) -> None:
        """Test feeding more content after END marker is ignored."""
        streamer = ReplacementStreamer()
        streamer.feed(f"{BEGIN_REPL}data{END_REPL}")
        result = streamer.feed("more content")
        assert result == []

    def test_marker_like_content_not_confused(self) -> None:
        """Test that content with < or > is not confused with markers."""
        streamer = ReplacementStreamer()
        result = streamer.feed(f"{BEGIN_REPL}<tag>text</tag>{END_REPL}")
        assert "".join(result) == "<tag>text</tag>"

    def test_multiple_chunks_no_markers(self) -> None:
        """Test multiple chunks without any markers."""
        streamer = ReplacementStreamer()
        chunks = ["chunk1", "chunk2", "chunk3"]
        results = [streamer.feed(c) for c in chunks]
        assert all(r == [] for r in results)
        assert streamer.found_begin is False

    def test_begin_marker_at_exact_boundary(self) -> None:
        """Test BEGIN marker detection at exact buffer boundary."""
        streamer = ReplacementStreamer()
        # prebuf keeps len(marker) - 1 characters
        keep = len(BEGIN_REPL) - 1
        # First chunk: ends with first (keep) chars of marker
        chunk1 = "x" * 10 + BEGIN_REPL[:keep]
        chunk2 = BEGIN_REPL[keep:] + "content" + END_REPL

        out1 = streamer.feed(chunk1)
        out2 = streamer.feed(chunk2)

        assert "".join(out1 + out2) == "content"


# ============================================================================
# Tests for mask_text - Pattern Masking
# ============================================================================


@pytest.mark.unit
class TestMaskTextPatterns:
    """Tests for individual masking patterns (URL, VERSION, etc.)."""

    @pytest.mark.parametrize(
        ("input_text", "expected_label"),
        [
            ("https://example.com", "URL"),
            ("http://example.com/path", "URL"),
            ("https://example.com/path?query=1&other=2", "URL"),
            ("https://example.com:8080/path", "URL"),
        ],
        ids=["https_simple", "http_with_path", "with_query", "with_port"],
    )
    def test_url_masking(self, input_text: str, expected_label: str) -> None:
        """Test URL patterns are masked correctly."""
        masked, mapping = mask_text(input_text)
        assert f"__{expected_label}_" in masked
        assert len(mapping) == 1
        assert input_text in mapping.values()

    @pytest.mark.parametrize(
        ("input_text", "expected_label"),
        [
            ("v1.2.3", "VERSION"),
            ("1.2.3", "VERSION"),
            ("v2.0", "VERSION"),
            ("1.2.3.4", "VERSION"),
        ],
        ids=["v_prefix", "no_prefix", "two_parts", "four_parts"],
    )
    def test_version_masking(
        self, input_text: str, expected_label: str
    ) -> None:
        """Test VERSION patterns are masked correctly."""
        masked, mapping = mask_text(input_text)
        assert f"__{expected_label}_" in masked
        assert len(mapping) == 1

    @pytest.mark.parametrize(
        ("input_text", "expected_label"),
        [
            ("[1]", "CITATION"),
            ("[1, 2]", "CITATION"),
            ("[1, 2, 3]", "CITATION"),
            ("[10]", "CITATION"),
        ],
        ids=["single", "two_refs", "three_refs", "double_digit"],
    )
    def test_citation_masking(
        self, input_text: str, expected_label: str
    ) -> None:
        """Test CITATION patterns are masked correctly."""
        masked, mapping = mask_text(input_text)
        assert f"__{expected_label}_" in masked
        assert len(mapping) == 1

    def test_inline_code_masking(self) -> None:
        """Test inline code is masked."""
        masked, mapping = mask_text("Use `code` here")
        assert "__INLINE_CODE_" in masked
        assert "`code`" in mapping.values()

    def test_code_fence_masking(self) -> None:
        """Test code fence blocks are masked."""
        input_text = "```python\nprint('hello')\n```"
        masked, mapping = mask_text(input_text)
        assert "__CODE_FENCE_" in masked
        assert input_text in mapping.values()

    def test_multiple_same_pattern(self) -> None:
        """Test multiple occurrences of same pattern get unique placeholders."""
        masked, mapping = mask_text("https://a.com and https://b.com")
        assert masked.count("__URL_") == 2
        assert len(mapping) == 2

    def test_no_patterns_unchanged(self) -> None:
        """Test text without patterns remains unchanged."""
        text = "Plain text without any special patterns"
        masked, mapping = mask_text(text)
        assert masked == text
        assert len(mapping) == 0

    def test_mixed_patterns(self) -> None:
        """Test multiple different patterns in same text."""
        text = "See https://example.com version v1.2.3 reference [1]"
        masked, mapping = mask_text(text)
        assert "__URL_" in masked
        assert "__VERSION_" in masked
        assert "__CITATION_" in masked
        assert len(mapping) == 3

    def test_url_in_markdown_link(self) -> None:
        """Test URL inside markdown link syntax."""
        text = "[link](https://example.com)"
        masked, mapping = mask_text(text)
        assert "[link](" in masked
        assert "https://example.com" in mapping.values()


# ============================================================================
# Tests for restore_text
# ============================================================================


@pytest.mark.unit
class TestRestoreText:
    """Tests for placeholder restoration."""

    def test_full_restoration(self) -> None:
        """Test complete restoration of all placeholders."""
        original = "Check https://example.com for v1.2.3"
        masked, mapping = mask_text(original)
        restored, ok, missing = restore_text(masked, mapping)
        assert restored == original
        assert ok is True
        assert missing == []

    def test_missing_placeholder(self) -> None:
        """Test restoration when placeholder is missing from text."""
        mapping = {"__URL_1__": "https://example.com"}
        text_without_placeholder = "The URL was removed"
        restored, ok, missing = restore_text(text_without_placeholder, mapping)
        assert ok is False
        assert "__URL_1__" in missing

    def test_partial_restoration(self) -> None:
        """Test restoration when some placeholders are missing."""
        mapping = {
            "__URL_1__": "https://a.com",
            "__URL_2__": "https://b.com",
        }
        text = "First: __URL_1__ Second: deleted"
        restored, ok, missing = restore_text(text, mapping)
        assert "https://a.com" in restored
        assert ok is False
        assert "__URL_2__" in missing

    def test_empty_mapping(self) -> None:
        """Test restoration with empty mapping."""
        text = "No placeholders here"
        restored, ok, missing = restore_text(text, {})
        assert restored == text
        assert ok is True
        assert missing == []

    def test_round_trip(self) -> None:
        """Test mask and restore round trip preserves original text."""
        original = "Code: `func()` URL: https://test.com [1, 2]"
        masked, mapping = mask_text(original)
        restored, ok, missing = restore_text(masked, mapping)
        assert restored == original
        assert ok is True

    def test_placeholder_appears_multiple_times(self) -> None:
        """Test placeholder that appears multiple times in text."""
        mapping = {"__URL_1__": "https://example.com"}
        text = "Link: __URL_1__ Again: __URL_1__"
        restored, ok, missing = restore_text(text, mapping)
        assert restored.count("https://example.com") == 2
        assert ok is True


# ============================================================================
# Tests for find_selection_span_mdaware - Block Prefix Stripping
# ============================================================================


@pytest.mark.unit
class TestFindSelectionSpanMdawareBlockPrefixes:
    """Tests for markdown block prefix stripping."""

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("## Heading text", "Heading text"),
            ("### Another heading", "Another heading"),
            ("# Title", "Title"),
            ("###### Deep heading", "Deep heading"),
        ],
        ids=["h2", "h3", "h1", "h6"],
    )
    def test_atx_heading_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test ATX heading prefixes are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("> Quote text", "Quote text"),
            (">> Nested quote", "Nested quote"),
            ("> > Deep quote", "Deep quote"),
        ],
        ids=["single_quote", "double_quote", "spaced_nested"],
    )
    def test_blockquote_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test blockquote prefixes are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("- List item", "List item"),
            ("* Asterisk item", "Asterisk item"),
            ("+ Plus item", "Plus item"),
            ("  - Indented item", "Indented item"),
        ],
        ids=["dash", "asterisk", "plus", "indented"],
    )
    def test_unordered_list_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test unordered list markers are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("1. First item", "First item"),
            ("2) Second item", "Second item"),
            ("10. Tenth item", "Tenth item"),
        ],
        ids=["dot_notation", "paren_notation", "double_digit"],
    )
    def test_ordered_list_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test ordered list markers are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("- [ ] Task todo", "Task todo"),
            ("- [x] Task done", "Task done"),
            ("- [X] Task done upper", "Task done upper"),
        ],
        ids=["unchecked", "checked_lower", "checked_upper"],
    )
    def test_task_list_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test task list markers are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None


# ============================================================================
# Tests for find_selection_span_mdaware - Inline Emphasis
# ============================================================================


@pytest.mark.unit
class TestFindSelectionSpanMdawareInlineEmphasis:
    """Tests for inline emphasis stripping (* _ ** __)."""

    @pytest.mark.parametrize(
        ("current", "selection"),
        [
            ("**bold** text", "bold text"),
            ("__bold__ text", "bold text"),
            ("*italic* text", "italic text"),
            ("_italic_ text", "italic text"),
        ],
        ids=["asterisk_bold", "underscore_bold", "asterisk_italic", "underscore_italic"],
    )
    def test_emphasis_stripped(
        self, current: str, selection: str
    ) -> None:
        """Test inline emphasis markers are stripped for matching."""
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    def test_mixed_emphasis(self) -> None:
        """Test multiple emphasis markers in same text."""
        current = "**bold** and *italic* text"
        selection = "bold and italic text"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    def test_backtick_code_preserved(self) -> None:
        """Test that backtick code spans are preserved."""
        current = "Use `code` here"
        selection = "`code`"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None


# ============================================================================
# Tests for find_selection_span_mdaware - Whitespace Handling
# ============================================================================


@pytest.mark.unit
class TestFindSelectionSpanMdawareWhitespace:
    """Tests for whitespace normalization including NBSP."""

    def test_collapsed_whitespace(self) -> None:
        """Test multiple spaces collapsed for matching."""
        current = "Hello   world"
        selection = "Hello world"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    def test_nbsp_treated_as_space(self) -> None:
        """Test NBSP is treated as regular space."""
        current = "Hello\u00a0world"
        selection = "Hello world"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    def test_newline_as_whitespace(self) -> None:
        """Test newlines treated as whitespace for matching."""
        current = "Line1\nLine2"
        selection = "Line1 Line2"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None

    def test_tab_as_whitespace(self) -> None:
        """Test tabs treated as whitespace."""
        current = "Col1\tCol2"
        selection = "Col1 Col2"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None


# ============================================================================
# Tests for find_selection_span_mdaware - Edge Cases
# ============================================================================


@pytest.mark.unit
class TestFindSelectionSpanMdawareEdgeCases:
    """Tests for edge cases in markdown-aware selection finding."""

    def test_no_match_returns_none(self) -> None:
        """Test that non-matching selection returns None."""
        result = find_selection_span_mdaware("Hello", "Goodbye")
        assert result is None

    def test_empty_selection_returns_none(self) -> None:
        """Test that empty/whitespace selection returns None."""
        result = find_selection_span_mdaware("text", "   ")
        assert result is None

    def test_exact_match(self) -> None:
        """Test exact substring match."""
        result = find_selection_span_mdaware("Hello world", "world")
        assert result == (6, 11)

    def test_match_returns_correct_indices(self) -> None:
        """Test that returned indices correctly slice the original text."""
        current = "## Heading text here"
        selection = "Heading text"
        result = find_selection_span_mdaware(current, selection)
        assert result is not None
        start, end = result
        # The slice should contain the expected text
        assert "Heading" in current[start:end]


# ============================================================================
# Tests for find_selection_span - Public API
# ============================================================================


@pytest.mark.unit
class TestFindSelectionSpan:
    """Tests for find_selection_span() public API."""

    def test_exact_match_with_indices(self) -> None:
        """Test fast path with exact matching indices."""
        current = "Hello world"
        selection = "world"
        result = find_selection_span(current, selection, 6, 11)
        assert result == (6, 11)

    def test_whitespace_normalized_with_indices(self) -> None:
        """Test indices accepted when whitespace differs."""
        current = "Hello   world"
        selection = "Hello world"
        # Even though strings differ, whitespace-normalized match accepted
        result = find_selection_span(current, selection, 0, 13)
        assert result == (0, 13)

    def test_fallback_to_mdaware(self) -> None:
        """Test fallback to markdown-aware search when indices invalid."""
        current = "## Heading text"
        selection = "Heading text"
        result = find_selection_span(current, selection, None, None)
        assert result is not None

    def test_wrong_indices_fallback(self) -> None:
        """Test fallback when provided indices don't match."""
        current = "Hello world"
        selection = "world"
        # Wrong indices
        result = find_selection_span(current, selection, 0, 5)
        assert result is not None  # Should still find via fallback

    def test_no_match(self) -> None:
        """Test no match returns None."""
        result = find_selection_span("Hello", "Goodbye", None, None)
        assert result is None


# ============================================================================
# Tests for json_sanitize_and_load - Valid JSON
# ============================================================================


@pytest.mark.unit
class TestJsonSanitizeAndLoadValid:
    """Tests for valid JSON parsing."""

    @pytest.mark.parametrize(
        ("raw_input", "expected_obj"),
        [
            ('{"key": "value"}', {"key": "value"}),
            ('{"a": 1, "b": 2}', {"a": 1, "b": 2}),
            ('{"nested": {"inner": true}}', {"nested": {"inner": True}}),
            ('{"list": [1, 2, 3]}', {"list": [1, 2, 3]}),
            ("{}", {}),
        ],
        ids=["simple", "multiple_keys", "nested", "with_list", "empty"],
    )
    def test_valid_json_parsing(
        self, raw_input: str, expected_obj: dict[str, Any]
    ) -> None:
        """Test valid JSON is parsed correctly."""
        result, error = json_sanitize_and_load(raw_input)
        assert result == expected_obj
        assert error is None


# ============================================================================
# Tests for json_sanitize_and_load - Extraction
# ============================================================================


@pytest.mark.unit
class TestJsonSanitizeAndLoadExtraction:
    """Tests for JSON extraction from surrounding text."""

    @pytest.mark.parametrize(
        ("raw_input", "expected_obj"),
        [
            ('Here is the JSON: {"key": 1}', {"key": 1}),
            ('{"key": 1} and more text', {"key": 1}),
            ('text {"a": {"b": 2}} more', {"a": {"b": 2}}),
            ('   {"key": 1}   ', {"key": 1}),
        ],
        ids=["text_before", "text_after", "nested_with_text", "whitespace_padded"],
    )
    def test_json_extraction(
        self, raw_input: str, expected_obj: dict[str, Any]
    ) -> None:
        """Test JSON is extracted from surrounding text."""
        result, error = json_sanitize_and_load(raw_input)
        assert result == expected_obj
        assert error is None

    def test_multiple_json_objects_extracts_outer(self) -> None:
        """Test that with multiple objects, extraction uses first { to last }."""
        raw = '{"a": 1} {"b": 2}'
        result, error = json_sanitize_and_load(raw)
        # Should fail because {"a": 1} {"b": 2} is not valid JSON
        # (the extraction takes first { to last }, which includes both)
        assert result is None or error is not None


# ============================================================================
# Tests for json_sanitize_and_load - Control Characters
# ============================================================================


@pytest.mark.unit
class TestJsonSanitizeAndLoadControlChars:
    """Tests for control character sanitization."""

    def test_literal_newline_fixed(self) -> None:
        """Test literal newline in JSON string is fixed."""
        raw = '{"key": "line1\nline2"}'
        result, error = json_sanitize_and_load(raw)
        assert result == {"key": "line1\nline2"}
        assert error is None

    def test_literal_tab_fixed(self) -> None:
        """Test literal tab in JSON string is fixed."""
        raw = '{"key": "col1\tcol2"}'
        result, error = json_sanitize_and_load(raw)
        assert result == {"key": "col1\tcol2"}
        assert error is None

    def test_literal_carriage_return_fixed(self) -> None:
        """Test literal carriage return is fixed."""
        raw = '{"key": "line1\rline2"}'
        result, error = json_sanitize_and_load(raw)
        assert result == {"key": "line1\rline2"}
        assert error is None

    def test_already_escaped_not_double_escaped(self) -> None:
        """Test properly escaped sequences are not double-escaped."""
        raw = '{"key": "a\\nb"}'
        result, error = json_sanitize_and_load(raw)
        assert result == {"key": "a\nb"}
        assert error is None


# ============================================================================
# Tests for json_sanitize_and_load - Error Handling
# ============================================================================


@pytest.mark.unit
class TestJsonSanitizeAndLoadErrors:
    """Tests for error handling on invalid input."""

    @pytest.mark.parametrize(
        "raw_input",
        [
            "just plain text",
            "no braces here at all",
            "",
            "   ",
        ],
        ids=["plain_text", "no_braces", "empty", "whitespace_only"],
    )
    def test_no_json_returns_error(self, raw_input: str) -> None:
        """Test that input without JSON returns error."""
        result, error = json_sanitize_and_load(raw_input)
        assert result is None
        assert error is not None

    @pytest.mark.parametrize(
        "raw_input",
        [
            '{"key": }',
            '{"key": "value"',
            '{key: "value"}',
            '{"key": undefined}',
        ],
        ids=["missing_value", "missing_brace", "unquoted_key", "undefined_value"],
    )
    def test_malformed_json_returns_error(self, raw_input: str) -> None:
        """Test that malformed JSON returns error."""
        result, error = json_sanitize_and_load(raw_input)
        assert result is None
        assert error is not None
        assert "invalid_json" in error

    def test_array_not_object(self) -> None:
        """Test that JSON array (not object) still parses but may not match expected type."""
        raw = "[1, 2, 3]"
        result, error = json_sanitize_and_load(raw)
        # The function extracts between { and }, so array won't be found
        assert result == [1, 2, 3]
        assert error is None
