"""Test helper functions."""

import json
import random
from typing import Any, TypedDict, cast

from faker import Faker

faker = Faker()


SAMPLE_HEADINGS = [
    "Introduction",
    "What You Need to Know",
    "Key Benefits",
    "How It Works",
    "Getting Started",
    "Best Practices",
    "Common Questions",
    "Expert Tips",
    "Conclusion",
    "Related Topics",
]

# Sample paragraphs for generated content
SAMPLE_PARAGRAPHS = [
    "Understanding the fundamentals is crucial for making informed decisions. This comprehensive guide covers everything you need to know about the topic.",
    "Our experts have analyzed the latest trends and compiled the most important information to help you succeed.",
    "Whether you're a beginner or an experienced professional, these insights will help you optimize your approach.",
    "Research shows that following these best practices can significantly improve your results.",
    "Many people overlook these important factors, but they can make a substantial difference in outcomes.",
    "The key to success lies in understanding the underlying principles and applying them consistently.",
    "We've gathered insights from industry leaders to bring you the most up-to-date information available.",
    "This step-by-step approach has helped thousands of people achieve their goals.",
]


class HTMLResult(TypedDict):
    """TypedDict for HTML result structure."""

    markdown: str
    html: str
    rawHtml: str


def assert_response_success(response, expected_status: int = 200):
    """Assert that a response is successful."""
    assert (
        response.status_code == expected_status
    ), f"Expected {expected_status}, got {response.status_code}: {response.text}"


def assert_response_error(response, expected_status: int = 400):
    """Assert that a response contains an error."""
    assert (
        response.status_code == expected_status
    ), f"Expected {expected_status}, got {response.status_code}: {response.text}"


def assert_json_contains(response_json: dict[str, Any], expected_keys: list[str]):
    """Assert that JSON response contains expected keys."""
    for key in expected_keys:
        assert (
            key in response_json
        ), f"Expected key '{key}' not found in response: {response_json}"


def assert_json_excludes(response_json: dict[str, Any], excluded_keys: list[str]):
    """Assert that JSON response excludes certain keys."""
    for key in excluded_keys:
        assert (
            key not in response_json
        ), f"Unexpected key '{key}' found in response: {response_json}"


def get_json_response(response) -> dict[str, Any]:
    """Get JSON response and assert it's valid."""
    assert_response_success(response)
    try:
        return cast(dict[str, Any], response.json())
    except json.JSONDecodeError as e:
        raise AssertionError(f"Invalid JSON response: {e}") from e


def assert_pagination_response(response_json: dict[str, Any]):
    """Assert that response has pagination structure."""
    required_keys = ["items", "total", "page", "size", "pages"]
    assert_json_contains(response_json, required_keys)

    assert isinstance(response_json["items"], list)
    assert isinstance(response_json["total"], int)
    assert isinstance(response_json["page"], int)
    assert isinstance(response_json["size"], int)
    assert isinstance(response_json["pages"], int)


def create_test_payload(base_payload: dict[str, Any], **overrides) -> dict[str, Any]:
    """Create test payload by merging base with overrides."""
    payload = base_payload.copy()
    payload.update(overrides)
    return payload


def wait_for_task_completion(
    client, task_url: str, timeout: int = 30, interval: float = 0.5
) -> dict[str, Any]:
    """Wait for a background task to complete."""
    import time

    start_time = time.time()

    while time.time() - start_time < timeout:
        response = client.get(task_url)
        assert_response_success(response)

        task_data = cast(dict[str, Any], response.json())
        status = task_data.get("status", "").lower()

        if status in ["completed", "success"]:
            return task_data
        elif status in ["failed", "error"]:
            raise AssertionError(f"Task failed: {task_data}")

        time.sleep(interval)

    raise TimeoutError(f"Task did not complete within {timeout} seconds")


def mock_external_service_response(service_name: str, response_data: dict[str, Any]):
    """Create a mock response for external services."""
    return {
        "service": service_name,
        "status": "success",
        "data": response_data,
        "timestamp": "2023-01-01T00:00:00Z",
    }


def create_mock_serp_results(num_results: int = 10) -> list[dict[str, Any]]:
    """Create mock SERP results."""
    from faker import Faker

    fake = Faker()

    results = []
    for i in range(num_results):
        results.append(
            {
                "position": i + 1,
                "title": fake.sentence(nb_words=6),
                "link": fake.url(),
                "snippet": fake.text(max_nb_chars=150),
                "domain": fake.domain_name(),
            }
        )

    return results


def create_mock_keyword_data(keywords: list[str]) -> list[dict[str, Any]]:
    """Create mock keyword data."""
    import random

    data = []
    for keyword in keywords:
        data.append(
            {
                "keyword": keyword,
                "search_volume": random.randint(100, 10000),
                "difficulty": round(random.uniform(0.1, 1.0), 2),
                "cpc": round(random.uniform(0.5, 5.0), 2),
                "competition": round(random.uniform(0.1, 1.0), 2),
            }
        )

    return data


async def create_web_content(
    title: str | None = None,
    headings: list[str] | None = None,
    paragraphs: list[str] | None = None,
) -> HTMLResult:
    """Create realistic web content including markdown and HTML."""

    # Generate title from URL path
    title = title or faker.sentence(nb_words=6)
    headings = headings or random.sample(SAMPLE_HEADINGS, min(5, len(SAMPLE_HEADINGS)))
    paragraphs = paragraphs or random.sample(
        SAMPLE_PARAGRAPHS, min(6, len(SAMPLE_PARAGRAPHS))
    )

    # Generate markdown content
    markdown = _generate_markdown_content(title, headings, paragraphs)

    # Generate HTML content
    html = _generate_html_content(title, markdown)

    return {
        "markdown": markdown,
        "html": html,
        "rawHtml": html,
    }


def _generate_markdown_content(
    title: str, headings: list[str], paragraphs: list[str]
) -> str:
    """Generate realistic markdown content."""

    content_parts = [f"# {title}\n"]

    for i, heading in enumerate(headings):
        content_parts.append(f"\n## {heading}\n")
        if i < len(paragraphs):
            content_parts.append(f"\n{paragraphs[i]}\n")

        # Add a list to some sections
        if random.random() > 0.5:
            content_parts.append("\n")
            for j in range(random.randint(3, 5)):
                content_parts.append(f"- Point {j + 1} about {heading.lower()}\n")

    # Add a FAQ section sometimes
    if random.random() > 0.5:
        content_parts.append("\n## Frequently Asked Questions\n")
        content_parts.append(f"\n**Q: What is {title.lower()}?**\n")
        content_parts.append(
            f"A: {title} refers to the topic covered in this comprehensive guide.\n"
        )

    return "".join(content_parts)


def _generate_html_content(title: str, markdown: str) -> str:
    """Generate HTML content from markdown."""
    # Simple markdown to HTML conversion for testing
    html_content = markdown
    html_content = html_content.replace("# ", "<h1>").replace("\n## ", "</h1>\n<h2>")
    html_content = html_content.replace("**", "<strong>").replace("**", "</strong>")
    html_content = html_content.replace("- ", "<li>").replace("\n<li>", "</li>\n<li>")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <meta name="description" content="Comprehensive guide to {title.lower()}">
</head>
<body>
    <main>
        {html_content}
    </main>
</body>
</html>"""


def truncate_tables(db_session, *table_names: str):
    """Truncate specific tables (useful for test cleanup)."""
    for table_name in table_names:
        db_session.execute(f"TRUNCATE TABLE {table_name} RESTART IDENTITY CASCADE")
    db_session.commit()
