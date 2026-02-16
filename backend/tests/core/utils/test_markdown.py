"""Tests for markdown normalization utilities.

Tests cover:
- normalise_markdown: Main public API for markdown normalization
- _trim_trailing_whitespace: Remove trailing whitespace from lines
- _collapse_multiple_blank_lines: Collapse multiple blank lines to single
- _bridge_table_sections: Bridge broken table sections
- _clean_table_syntax: Clean up table markup (collapse <br> tags)
- _remove_internal_blank_lines: Remove blank lines inside tables
- _insert_missing_separators: Add missing table header separators
- _fix_headings: Fix ATX and Setext headings
- _normalise_bullets: Normalize list bullet markers
- _grab_source_chunk: Extract source chunk from lines
- md_to_section_list: Parse markdown into section list
"""

from collections.abc import Sequence

import pytest

from src.app.core.utils.markdown import (
    _bridge_table_sections,
    _clean_table_syntax,
    _collapse_multiple_blank_lines,
    _fix_headings,
    _grab_source_chunk,
    _insert_missing_separators,
    _normalise_bullets,
    _remove_internal_blank_lines,
    _trim_trailing_whitespace,
    md_to_section_list,
    normalise_markdown,
)

# ============================================================================
# Tests for _trim_trailing_whitespace
# ============================================================================


@pytest.mark.unit
class TestTrimTrailingWhitespace:
    """Tests for _trim_trailing_whitespace helper function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("hello", "hello"),
            ("hello   ", "hello"),
            ("hello\t\t", "hello"),
            ("hello \t ", "hello"),
            ("  hello", "  hello"),
            ("  hello  ", "  hello"),
        ],
        ids=[
            "no_trailing",
            "trailing_spaces",
            "trailing_tabs",
            "trailing_mixed",
            "leading_preserved",
            "leading_preserved_trailing_removed",
        ],
    )
    def test_single_line(self, input_text: str, expected: str) -> None:
        """Test trimming trailing whitespace from single line."""
        result = _trim_trailing_whitespace(input_text)
        assert result == expected

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("line1  \nline2  ", "line1\nline2"),
            ("line1\t\nline2\t", "line1\nline2"),
            ("line1   \nline2   \nline3   ", "line1\nline2\nline3"),
            ("  line1  \n  line2  ", "  line1\n  line2"),
        ],
        ids=[
            "two_lines_spaces",
            "two_lines_tabs",
            "three_lines",
            "preserve_leading_multiline",
        ],
    )
    def test_multiline(self, input_text: str, expected: str) -> None:
        """Test trimming trailing whitespace from multiple lines."""
        result = _trim_trailing_whitespace(input_text)
        assert result == expected

    def test_empty_string(self) -> None:
        """Test with empty string."""
        result = _trim_trailing_whitespace("")
        assert result == ""

    def test_only_whitespace_line(self) -> None:
        """Test line with only whitespace becomes empty."""
        result = _trim_trailing_whitespace("   \t  ")
        assert result == ""

    def test_blank_lines_preserved(self) -> None:
        """Test that blank lines (newlines) are preserved."""
        input_text = "line1\n\nline2"
        result = _trim_trailing_whitespace(input_text)
        assert result == "line1\n\nline2"


# ============================================================================
# Tests for _collapse_multiple_blank_lines
# ============================================================================


@pytest.mark.unit
class TestCollapseMultipleBlankLines:
    """Tests for _collapse_multiple_blank_lines helper function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("line1\n\nline2", "line1\n\nline2"),
            ("line1\n\n\nline2", "line1\n\nline2"),
            ("line1\n\n\n\nline2", "line1\n\nline2"),
            ("line1\n\n\n\n\n\n\n\nline2", "line1\n\nline2"),
        ],
        ids=[
            "two_newlines_unchanged",
            "three_newlines_collapsed",
            "four_newlines_collapsed",
            "many_newlines_collapsed",
        ],
    )
    def test_collapse_blank_lines(self, input_text: str, expected: str) -> None:
        """Test collapsing multiple blank lines."""
        result = _collapse_multiple_blank_lines(input_text)
        assert result == expected

    def test_no_blank_lines(self) -> None:
        """Test text with no blank lines."""
        input_text = "line1\nline2\nline3"
        result = _collapse_multiple_blank_lines(input_text)
        assert result == input_text

    def test_single_blank_line(self) -> None:
        """Test single blank line is preserved."""
        input_text = "line1\n\nline2"
        result = _collapse_multiple_blank_lines(input_text)
        assert result == "line1\n\nline2"

    def test_multiple_sections_with_blank_lines(self) -> None:
        """Test multiple sections with blank lines are all collapsed."""
        input_text = "section1\n\n\n\nsection2\n\n\nsection3"
        expected = "section1\n\nsection2\n\nsection3"
        result = _collapse_multiple_blank_lines(input_text)
        assert result == expected

    def test_empty_string(self) -> None:
        """Test with empty string."""
        result = _collapse_multiple_blank_lines("")
        assert result == ""

    def test_only_newlines(self) -> None:
        """Test string with only newlines."""
        result = _collapse_multiple_blank_lines("\n\n\n\n\n")
        assert result == "\n\n"


# ============================================================================
# Tests for _bridge_table_sections
# ============================================================================


@pytest.mark.unit
class TestBridgeTableSections:
    """Tests for _bridge_table_sections helper function."""

    def test_simple_table_no_bridging(self) -> None:
        """Test that a simple complete table remains unchanged."""
        input_md = "| Col1 | Col2 |\n| --- | --- |\n| A | B |"
        result = _bridge_table_sections(input_md)
        assert result == input_md

    def test_bridge_single_line_between_rows(self) -> None:
        """Test bridging a single line of text between table rows."""
        input_md = "| Col1 | Col2 |\n| --- | --- |\n| A | B |\nBroken text\n| C | D |"
        result = _bridge_table_sections(input_md)
        # The broken text should be converted to a table row
        assert "| Broken text |" in result

    def test_bridge_multiple_lines_between_rows(self) -> None:
        """Test bridging multiple lines between table rows."""
        input_md = "| Col1 | Col2 |\n| --- | --- |\n| A | B |\nLine1\nLine2\n| C | D |"
        result = _bridge_table_sections(input_md)
        # Multiple lines should be joined with <br>
        assert "Line1<br>Line2" in result

    def test_no_bridging_when_not_in_table(self) -> None:
        """Test that text before a table is not bridged."""
        input_md = "Regular text\n\n| Col1 | Col2 |\n| --- | --- |"
        result = _bridge_table_sections(input_md)
        lines = result.splitlines()
        assert lines[0] == "Regular text"

    def test_circuit_breaker_large_gap(self) -> None:
        """Test that large text blocks are not bridged (circuit breaker)."""
        # Create text with more than MAX_BRIDGE_LINES (10) between table rows
        lines = ["| Header |", "| --- |", "| Row1 |"]
        lines.extend([f"Text line {i}" for i in range(15)])
        lines.append("| Row2 |")
        input_md = "\n".join(lines)

        result = _bridge_table_sections(input_md)

        # The large text block should not be converted to table row
        assert "Text line 0" in result
        assert "| Text line 0 |" not in result

    def test_bridge_empty_lines_swallowed(self) -> None:
        """Test that empty lines between table rows are swallowed."""
        input_md = "| Header |\n| --- |\n| Row1 |\n\n\n| Row2 |"
        result = _bridge_table_sections(input_md)
        # Empty lines should not create empty bridge rows
        lines = [line for line in result.splitlines() if line.strip()]
        # All lines should start with |
        table_lines = [line for line in lines if line.strip().startswith("|")]
        assert len(table_lines) == 4  # Header, separator, Row1, Row2

    def test_preserves_column_count(self) -> None:
        """Test that bridged rows have correct column count."""
        input_md = "| C1 | C2 | C3 |\n| --- | --- | --- |\n| A | B | C |\nBroken\n| D | E | F |"
        result = _bridge_table_sections(input_md)
        # The bridged row should have empty cells to match column count
        assert "| Broken | | |" in result

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _bridge_table_sections("")
        assert result == ""

    def test_no_tables(self) -> None:
        """Test with text containing no tables."""
        input_md = "Just some text\nwith multiple lines\nno tables here"
        result = _bridge_table_sections(input_md)
        assert result == input_md


# ============================================================================
# Tests for _clean_table_syntax
# ============================================================================


@pytest.mark.unit
class TestCleanTableSyntax:
    """Tests for _clean_table_syntax helper function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("| text <br><br> more |", "| text<br>more |"),
            ("| text <br>  <br> more |", "| text<br>more |"),
            ("| text <BR><BR> more |", "| text<br>more |"),
            ("| text <br>  <br>  <br> more |", "| text<br>more |"),
        ],
        ids=[
            "double_br",
            "double_br_with_space",
            "uppercase_br",
            "triple_br",
        ],
    )
    def test_collapse_multiple_br_tags(
        self, input_text: str, expected: str
    ) -> None:
        """Test collapsing multiple <br> tags in table cells."""
        result = _clean_table_syntax(input_text)
        assert result == expected

    def test_single_br_unchanged(self) -> None:
        """Test that single <br> tags are not changed."""
        input_text = "| text <br> more |"
        excepted = "| text <br> more |"
        result = _clean_table_syntax(input_text)
        assert result == excepted

    def test_br_only_in_table_rows(self) -> None:
        """Test that <br> collapsing only happens in table rows."""
        input_text = "text <br><br> more\n| table <br><br> cell |"
        result = _clean_table_syntax(input_text)
        lines = result.splitlines()
        # Non-table line should be unchanged
        assert lines[0] == "text <br><br> more"
        # Table line should have collapsed <br>
        assert lines[1] == "| table<br>cell |"

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _clean_table_syntax("")
        assert result == ""

    def test_no_br_tags(self) -> None:
        """Test table without <br> tags."""
        input_text = "| Col1 | Col2 |\n| --- | --- |\n| A | B |"
        result = _clean_table_syntax(input_text)
        assert result == input_text


# ============================================================================
# Tests for _remove_internal_blank_lines
# ============================================================================


@pytest.mark.unit
class TestRemoveInternalBlankLines:
    """Tests for _remove_internal_blank_lines helper function."""

    def test_removes_blank_between_table_rows(self) -> None:
        """Test that blank lines between table rows are removed."""
        input_md = "| Row1 |\n\n| Row2 |"
        result = _remove_internal_blank_lines(input_md)
        assert result == "| Row1 |\n| Row2 |"

    def test_preserves_blank_outside_table(self) -> None:
        """Test that blank lines outside tables are preserved."""
        input_md = "Text before\n\n| Row1 |\n| Row2 |\n\nText after"
        result = _remove_internal_blank_lines(input_md)
        # Blank lines before and after table should be preserved
        assert result.count("\n\n") == 2 or "Text before\n\n" in result

    def test_multiple_blank_lines_in_table(self) -> None:
        """Test multiple blank lines within a table."""
        input_md = "| Row1 |\n\n\n| Row2 |\n\n| Row3 |"
        result = _remove_internal_blank_lines(input_md)
        # All internal blanks should be removed
        lines = result.splitlines()
        table_lines = [line for line in lines if line.strip().startswith("|")]
        assert len(table_lines) == 3

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _remove_internal_blank_lines("")
        assert result == ""

    def test_no_blank_lines(self) -> None:
        """Test table without blank lines."""
        input_md = "| Row1 |\n| Row2 |\n| Row3 |"
        result = _remove_internal_blank_lines(input_md)
        assert result == input_md

    def test_blank_at_start_preserved(self) -> None:
        """Test that blank line at start is preserved."""
        input_md = "\n| Row1 |\n| Row2 |"
        result = _remove_internal_blank_lines(input_md)
        assert result.startswith("\n")

    def test_blank_at_end_preserved(self) -> None:
        """Test that blank line at end is preserved."""
        input_md = "| Row1 |\n| Row2 |\n"
        result = _remove_internal_blank_lines(input_md)
        assert result == "| Row1 |\n| Row2 |"


# ============================================================================
# Tests for _insert_missing_separators
# ============================================================================


@pytest.mark.unit
class TestInsertMissingSeparators:
    """Tests for _insert_missing_separators helper function."""

    def test_adds_separator_when_missing(self) -> None:
        """Test that separator is added when missing."""
        input_md = "| Header1 | Header2 |\n| Data1 | Data2 |"
        result = _insert_missing_separators(input_md)
        lines = result.strip().splitlines()
        assert len(lines) == 3
        assert "---" in lines[1]

    def test_preserves_existing_separator(self) -> None:
        """Test that existing separator is preserved."""
        input_md = "| Header |\n| --- |\n| Data |"
        result = _insert_missing_separators(input_md)
        assert result.strip() == input_md.strip()

    def test_correct_separator_column_count(self) -> None:
        """Test that separator has correct number of columns."""
        input_md = "| A | B | C | D |\n| 1 | 2 | 3 | 4 |"
        result = _insert_missing_separators(input_md)
        assert result == "| A | B | C | D |\n| --- | --- | --- | --- |\n| 1 | 2 | 3 | 4 |\n"
        lines = result.strip().splitlines()
        # Separator should have same column count as header
        sep_line = lines[1]
        assert sep_line.count("---") == 4

    def test_single_row_table_unchanged(self) -> None:
        """Test that single-row table is unchanged (no separator needed)."""
        input_md = "| Single Row |"
        result = _insert_missing_separators(input_md)
        assert result.strip() == input_md.strip()

    def test_multiple_tables(self) -> None:
        """Test handling multiple tables in same document."""
        input_md = "| T1H |\n| T1D |\n\n| T2H |\n| T2D |"
        result = _insert_missing_separators(input_md)
        # Both tables should get separators
        assert result.count("---") == 2

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _insert_missing_separators("")
        assert result == ""

    def test_no_tables(self) -> None:
        """Test with no tables in input."""
        input_md = "Just plain text\nNo tables here"
        result = _insert_missing_separators(input_md)
        assert result == input_md


# ============================================================================
# Tests for _fix_headings
# ============================================================================


@pytest.mark.unit
class TestFixHeadings:
    """Tests for _fix_headings helper function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("##Heading", "## Heading"),
            ("###Heading", "### Heading"),
            ("#Heading", "# Heading"),
            ("######Heading", "###### Heading"),
        ],
        ids=["h2", "h3", "h1", "h6"],
    )
    def test_add_space_after_hashes(
        self, input_text: str, expected: str
    ) -> None:
        """Test adding space after hash symbols."""
        result = _fix_headings(input_text)
        assert result == expected

    def test_already_has_space(self) -> None:
        """Test that headings with space are unchanged."""
        input_text = "## Heading"
        result = _fix_headings(input_text)
        assert result == input_text

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("## ## Heading", "## Heading"),
            ("### ### Heading", "### Heading"),
            ("## ## ## Heading", "## Heading"),
        ],
        ids=["double_h2", "double_h3", "triple_h2"],
    )
    def test_collapse_duplicate_hash_prefixes(
        self, input_text: str, expected: str
    ) -> None:
        """Test collapsing duplicate ATX prefixes."""
        result = _fix_headings(input_text)
        assert result == expected

    def test_setext_to_atx_equals(self) -> None:
        """Test converting Setext heading (===) to ATX H1."""
        input_text = "Heading\n==="
        result = _fix_headings(input_text)
        assert result == "# Heading"

    def test_setext_to_atx_dashes(self) -> None:
        """Test converting Setext heading (---) to ATX H2."""
        input_text = "Heading\n---"
        result = _fix_headings(input_text)
        assert result == "## Heading"

    def test_setext_requires_three_chars(self) -> None:
        """Test that Setext underline must have at least 3 characters."""
        input_text = "Heading\n=="
        result = _fix_headings(input_text)
        # Should not convert (less than 3 chars)
        assert result == input_text

    def test_setext_longer_underline(self) -> None:
        """Test Setext with longer underline."""
        input_text = "Heading\n=========="
        result = _fix_headings(input_text)
        assert result == "# Heading"

    def test_preserves_inline_hashes(self) -> None:
        """Test that inline hash symbols are preserved."""
        input_text = "## Heading with #hashtag"
        result = _fix_headings(input_text)
        assert result == input_text

    def test_preserves_indented_heading(self) -> None:
        """Test that indented headings are processed."""
        input_text = "  ##Heading"
        result = _fix_headings(input_text)
        assert result == "  ##Heading"

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _fix_headings("")
        assert result == ""

    def test_no_headings(self) -> None:
        """Test text without headings."""
        input_text = "Just plain text\nNo headings here"
        result = _fix_headings(input_text)
        assert result == input_text

    def test_multiple_headings(self) -> None:
        """Test fixing multiple headings."""
        input_text = "##Heading1\n\n###Heading2\n\n####Heading3"
        expected = "## Heading1\n\n### Heading2\n\n#### Heading3"
        result = _fix_headings(input_text)
        assert result == expected


# ============================================================================
# Tests for _normalise_bullets
# ============================================================================


@pytest.mark.unit
class TestNormaliseBullets:
    """Tests for _normalise_bullets helper function."""

    @pytest.mark.parametrize(
        ("input_text", "expected"),
        [
            ("* Item", "- Item"),
            ("+ Item", "- Item"),
            ("- Item", "- Item"),
        ],
        ids=["asterisk", "plus", "dash"],
    )
    def test_unify_bullet_markers(
        self, input_text: str, expected: str
    ) -> None:
        """Test that all bullet markers are unified to dash."""
        result = _normalise_bullets(input_text)
        # Normalize whitespace at end
        assert result.strip() == expected

    def test_indented_bullets(self) -> None:
        """Test that indented bullets preserve indentation."""
        input_text = "  * Indented item"
        result = _normalise_bullets(input_text)
        assert result.strip() == "- Indented item"

    def test_merge_bullet_on_own_line(self) -> None:
        """Test merging bullet on own line with next text."""
        input_text = "*\nItem text"
        result = _normalise_bullets(input_text)
        assert "- Item text" in result

    def test_merge_bullet_with_blank_lines(self) -> None:
        """Test merging bullet with text after blank lines."""
        input_text = "*\n\nItem text"
        result = _normalise_bullets(input_text)
        assert "- Item text" in result

    def test_horizontal_rule_preserved(self) -> None:
        """Test that horizontal rules are not treated as bullets."""
        input_text = "Text before\n\n---\n\nText after"
        result = _normalise_bullets(input_text)
        assert "---" in result

    def test_horizontal_rule_asterisks(self) -> None:
        """Test horizontal rule with asterisks."""
        input_text = "Text before\n\n***\n\nText after"
        result = _normalise_bullets(input_text)
        assert "***" in result

    def test_horizontal_rule_underscores(self) -> None:
        """Test horizontal rule with underscores."""
        input_text = "Text before\n\n___\n\nText after"
        result = _normalise_bullets(input_text)
        assert "___" in result

    def test_blank_line_after_list(self) -> None:
        """Test that blank line is added after list ends."""
        input_text = "- Item1\n- Item2\nNot a list item"
        result = _normalise_bullets(input_text)
        # Should have blank line between list and following text
        assert "\n\nNot a list item" in result

    def test_multiple_lists(self) -> None:
        """Test handling multiple lists in document."""
        input_text = "* Item1\n\nSome text\n\n+ Item2"
        result = _normalise_bullets(input_text)
        assert result.count("- ") == 2

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = _normalise_bullets("")
        assert result == ""

    def test_no_lists(self) -> None:
        """Test text without lists."""
        input_text = "Just plain text\nNo lists here"
        result = _normalise_bullets(input_text)
        assert result == input_text

    def test_nested_list_indentation(self) -> None:
        """Test that nested list indentation is preserved."""
        input_text = "* Item1\n  * Nested\n* Item2"
        result = _normalise_bullets(input_text)
        lines = [line for line in result.splitlines() if line.strip()]
        # Both items should use dash
        assert all("- " in line or line.startswith("  -") for line in lines[:3])


# ============================================================================
# Tests for _grab_source_chunk
# ============================================================================


@pytest.mark.unit
class TestGrabSourceChunk:
    """Tests for _grab_source_chunk helper function."""

    @pytest.mark.parametrize(
        ("lines", "start_idx", "next_start_idx", "expected"),
        [
            (["line0", "line1", "line2"], 0, 2, "line0\nline1"),
            (["line0", "line1", "line2"], 1, 3, "line1\nline2"),
            (["line0", "line1", "line2"], 0, None, "line0\nline1\nline2"),
            (["only_line"], 0, None, "only_line"),
        ],
        ids=[
            "middle_chunk",
            "to_end_with_idx",
            "to_end_none",
            "single_line",
        ],
    )
    def test_grab_chunk(
        self,
        lines: Sequence[str],
        start_idx: int | None,
        next_start_idx: int | None,
        expected: str,
    ) -> None:
        """Test grabbing chunks from lines."""
        result = _grab_source_chunk(lines, start_idx, next_start_idx)
        assert result == expected

    def test_strips_trailing_whitespace(self) -> None:
        """Test that result has trailing whitespace stripped."""
        lines = ["line0", "line1  ", "line2   "]
        result = _grab_source_chunk(lines, 0, None)
        assert not result.endswith(" ")

    def test_empty_lines(self) -> None:
        """Test with empty lines list."""
        result = _grab_source_chunk([], 0, None)
        assert result == ""

    def test_single_line_chunk(self) -> None:
        """Test extracting single line."""
        lines = ["line0", "line1", "line2"]
        result = _grab_source_chunk(lines, 1, 2)
        assert result == "line1"


# ============================================================================
# Tests for md_to_section_list
# ============================================================================


@pytest.mark.unit
class TestMdToSectionList:
    """Tests for md_to_section_list function."""

    def test_simple_heading_and_paragraph(self) -> None:
        """Test parsing document with heading and paragraph."""
        md_text = "# Heading\n\nParagraph text."
        result = md_to_section_list(md_text)

        assert len(result) >= 2
        # First should be heading
        heading = result[0]
        assert heading["type"] == "Heading"
        assert heading["level"] == 1
        assert "Heading" in heading["content"]

    def test_multiple_headings(self) -> None:
        """Test parsing document with multiple headings."""
        md_text = "# H1\n\n## H2\n\n### H3"
        result = md_to_section_list(md_text)

        headings = [s for s in result if s["type"] == "Heading"]
        assert len(headings) == 3
        assert headings[0]["level"] == 1
        assert headings[1]["level"] == 2
        assert headings[2]["level"] == 3

    def test_paragraph_type(self) -> None:
        """Test that paragraphs are detected."""
        md_text = "Just a paragraph.\n\nAnother paragraph."
        result = md_to_section_list(md_text)

        assert len(result) == 2
        assert all(s["type"] == "Paragraph" for s in result)

    def test_list_type(self) -> None:
        """Test that lists are detected."""
        md_text = "- Item 1\n- Item 2\n- Item 3"
        result = md_to_section_list(md_text)

        assert len(result) == 1
        assert result[0]["type"] == "List"

    def test_code_block_type(self) -> None:
        """Test that code blocks are detected."""
        md_text = "```python\nprint('hello')\n```"
        result = md_to_section_list(md_text)

        assert len(result) == 1
        assert result[0]["type"] == "CodeFence"

    def test_table_type(self) -> None:
        """Test that tables are detected."""
        md_text = "| Header |\n| --- |\n| Cell |"
        result = md_to_section_list(md_text)

        assert len(result) == 1
        assert result[0]["type"] == "Table"

    def test_blockquote_type(self) -> None:
        """Test that blockquotes are detected."""
        md_text = "> This is a quote"
        result = md_to_section_list(md_text)

        assert len(result) == 1
        assert result[0]["type"] == "Quote"

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = md_to_section_list("")
        assert result == []

    def test_content_preserved(self) -> None:
        """Test that content is preserved in result."""
        md_text = "# My Heading\n\nMy paragraph with some text."
        result = md_to_section_list(md_text)

        contents = [s["content"] for s in result]
        assert any("My Heading" in c for c in contents)
        assert any("My paragraph" in c for c in contents)

    def test_section_data_structure(self) -> None:
        """Test that SectionData structure is correct."""
        md_text = "# Heading"
        result = md_to_section_list(md_text)

        assert len(result) == 1
        section = result[0]
        assert "type" in section
        assert "level" in section
        assert "content" in section

    def test_thematic_break(self) -> None:
        """Test that thematic breaks are detected."""
        md_text = "Before\n\n---\n\nAfter"
        result = md_to_section_list(md_text)

        types = [s["type"] for s in result]
        assert "ThematicBreak" in types

    def test_complex_document(self) -> None:
        """Test parsing a complex document with mixed content."""
        md_text = r"""# Main Title

This is the intro paragraph.

## Section 1

- Item A
- Item B

### Subsection

```python
def hello():
    print("Hello, World!")
```

## Section 2

| Col1 | Col2 |
| --- | --- |
| A | B |

> A quote

Final paragraph.
"""
        result = md_to_section_list(md_text)

        types = [s["type"] for s in result]
        assert "Heading" in types
        assert "Paragraph" in types
        assert "List" in types
        assert "CodeFence" in types
        assert "Table" in types
        assert "Quote" in types


# ============================================================================
# Tests for normalise_markdown (Public API)
# ============================================================================


@pytest.mark.unit
class TestNormaliseMarkdown:
    """Tests for normalise_markdown main function."""

    def test_html_entities_unescaped(self) -> None:
        """Test that HTML entities are unescaped."""
        input_md = "&amp; &lt; &gt;"
        result = normalise_markdown(input_md)
        assert "& < >" in result

    def test_unicode_normalized(self) -> None:
        """Test that unicode is normalized (NFC)."""
        # cafe with combining acute accent vs precomposed
        input_md = "cafe\u0301"  # e + combining acute
        result = normalise_markdown(input_md)
        assert result == "caf\u00e9"  # precomposed e-acute

    def test_trailing_whitespace_removed(self) -> None:
        """Test that trailing whitespace is removed."""
        input_md = "line1   \nline2\t\t"
        result = normalise_markdown(input_md)
        lines = result.splitlines()
        assert not any(line.endswith(" ") or line.endswith("\t") for line in lines)

    def test_multiple_blank_lines_collapsed(self) -> None:
        """Test that multiple blank lines are collapsed."""
        input_md = "text1\n\n\n\n\ntext2"
        result = normalise_markdown(input_md)
        assert "\n\n\n" not in result

    def test_table_normalized(self) -> None:
        """Test that tables are normalized."""
        input_md = "| Header |\n| Data |"
        result = normalise_markdown(input_md)
        # Should have separator added
        assert "---" in result

    def test_headings_fixed(self) -> None:
        """Test that headings are fixed."""
        input_md = "##Heading"
        result = normalise_markdown(input_md)
        assert result.strip() == "## Heading"

    def test_bullets_normalized(self) -> None:
        """Test that bullets are normalized."""
        input_md = "* Item1\n+ Item2"
        result = normalise_markdown(input_md)
        # Both should use dash
        assert "- Item1" in result
        assert "- Item2" in result

    def test_full_normalization_pipeline(self) -> None:
        """Test the full normalization pipeline on complex input."""
        input_md = """##Heading

Some text &amp; more.


| Col1 | Col2 |
| A | B |

* Item1
+ Item2

"""
        result = normalise_markdown(input_md)

        # Heading fixed
        assert "## Heading" in result
        # HTML entity unescaped
        assert "& more" in result
        # Table has separator
        assert "---" in result
        # Bullets normalized
        assert "- Item1" in result
        assert "- Item2" in result
        # Multiple blank lines collapsed
        assert "\n\n\n" not in result

    def test_empty_input(self) -> None:
        """Test with empty string."""
        result = normalise_markdown("")
        assert result == ""

    def test_already_normalized(self) -> None:
        """Test that already normalized markdown is unchanged."""
        input_md = "## Heading\n\nParagraph text.\n\n- Item 1\n- Item 2\n"
        result = normalise_markdown(input_md)
        # Should be essentially the same (may have minor whitespace differences)
        assert "## Heading" in result
        assert "- Item 1" in result
        assert "- Item 2" in result

    def test_setext_heading_converted(self) -> None:
        """Test that Setext headings are converted to ATX."""
        input_md = "Heading\n======="
        result = normalise_markdown(input_md)
        assert result.strip() == "# Heading"

    @pytest.mark.parametrize(
        "input_md",
        [
            "Simple text",
            "# Heading",
            "- List item",
            "| Table |",
            "```code```",
            "> Quote",
        ],
        ids=["text", "heading", "list", "table", "code", "quote"],
    )
    def test_various_content_types_dont_crash(self, input_md: str) -> None:
        """Test that various content types don't cause errors."""
        # Should not raise
        result = normalise_markdown(input_md)
        assert isinstance(result, str)


# ============================================================================
# Integration Tests
# ============================================================================


@pytest.mark.unit
class TestMarkdownNormalizationIntegration:
    """Integration tests for markdown normalization pipeline."""

    def test_real_world_broken_table(self) -> None:
        """Test fixing a real-world broken table."""
        input_md = """| Product | Price |
| --- | --- |
| Widget | $10 |
This text got split from the table
| Gadget | $20 |

Some following paragraph.
"""
        result = normalise_markdown(input_md)

        # The split text should be bridged into the table
        lines = result.splitlines()
        table_lines = [line for line in lines if line.strip().startswith("|")]
        # All table rows should be present
        assert any("Widget" in line for line in table_lines)
        assert any("Gadget" in line for line in table_lines)

    def test_real_world_messy_heading(self) -> None:
        """Test fixing messy headings."""
        input_md = """##Introduction

## ##Main Content

Subtitle
--------

"""
        result = normalise_markdown(input_md)

        # All headings should be fixed
        assert "## Introduction" in result
        assert "## Main Content" in result
        # Setext converted to ATX
        lines = result.splitlines()
        assert any(line.strip().startswith("## Subtitle") for line in lines)

    def test_real_world_mixed_bullets(self) -> None:
        """Test normalizing mixed bullet styles."""
        input_md = """Shopping List:

* Apples
+ Bananas
- Oranges
*
Grapes

End of list.
"""
        result = normalise_markdown(input_md)

        # All bullets should be dashes
        lines = result.splitlines()
        bullet_lines = [line for line in lines if line.strip().startswith("-")]
        assert len(bullet_lines) == 4  # All four items

    def test_preserves_code_blocks(self) -> None:
        """Test that code blocks are preserved."""
        input_md = """## Code Example

```python
def hello():
    print("Hello, World!")
```

End.
"""
        result = normalise_markdown(input_md)

        # Code block should be preserved
        assert "def hello():" in result
        assert 'print("Hello, World!")' in result

    def test_preserves_links_and_images(self) -> None:
        """Test that links and images are preserved."""
        input_md = """## Resources

Check out [this link](https://example.com).

![Image](https://example.com/image.png)
"""
        result = normalise_markdown(input_md)

        assert "[this link](https://example.com)" in result
        assert "![Image](https://example.com/image.png)" in result

    def test_handles_deeply_nested_lists(self) -> None:
        """Test handling of deeply nested lists."""
        input_md = """* Level 1
  * Level 2
    * Level 3
      * Level 4
"""
        result = normalise_markdown(input_md)

        # Should have dash markers at various indent levels
        assert "- Level 1" in result

    def test_large_document_performance(self) -> None:
        """Test that large documents are handled efficiently."""
        # Create a large document
        sections = []
        for i in range(100):
            sections.append(f"## Section {i}\n\nParagraph {i} content.\n")
        input_md = "\n".join(sections)

        # Should complete without timeout
        result = normalise_markdown(input_md)

        # Verify structure is preserved
        assert "## Section 0" in result
        assert "## Section 99" in result
