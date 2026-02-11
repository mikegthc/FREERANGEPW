import os
from typing import TypedDict
from urllib.parse import urlparse

from langfuse import get_client as get_langfuse_client


class ObservationMeta(TypedDict, total=False):
    langfuse_trace_id: str | None
    langfuse_parent_observation_id: str | None


def get_secret(secret_name: str) -> str:
    """Get secret from environment variable."""
    return os.getenv(secret_name, "")


def extract_domain(url: str) -> str:
    """Extract domain from URL."""
    parsed_uri = urlparse(url)
    return parsed_uri.netloc


async def get_observation_meta() ->ObservationMeta:
    """Get metadata for observations.

    trace_id and observation_id are used to correlate observations with traces. They are none if there is no trace
    context.
    """
    langfuse = get_langfuse_client()
    tracing_id = langfuse.get_current_trace_id()
    if tracing_id:
        return {
            "langfuse_trace_id": tracing_id,
            "langfuse_parent_observation_id": langfuse.get_current_observation_id()
        }
    return {}
