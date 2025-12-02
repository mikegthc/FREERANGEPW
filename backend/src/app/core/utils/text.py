import re
import unicodedata

SOFT_HYPHEN = "\u00ad"
ZERO_WIDTH_CHARS = "".join(
    [
        "\u200b",  # zero width space
        "\u200c",  # zero width non-joiner
        "\u200d",  # zero width joiner
        "\ufeff",  # zero width no-break space
    ]
)

INVISIBLE_RE = re.compile(f"[{re.escape(SOFT_HYPHEN + ZERO_WIDTH_CHARS)}]")
NBSP = "\u00a0"
MULTI_SPACE_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    # 1. Unicode normalize
    v = unicodedata.normalize("NFKC", value)

    # 2. Remove invisible chars (soft hyphens, zero-width)
    v = INVISIBLE_RE.sub("", v)

    # 3. Normalize whitespace (incl. NBSP)
    v = v.replace(NBSP, " ")
    v = MULTI_SPACE_RE.sub(" ", v).strip()

    # 4. Case-fold for case-insensitive SEO handling
    v = v.casefold()

    return v
