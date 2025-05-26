import time
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, REGISTRY, Counter, Histogram, generate_latest
from starlette.types import Message, Receive, Scope, Send

router = APIRouter()

# Metrics
REQUEST_COUNTER = Counter(
    "http_requests_total",
    "Total number of HTTP requests",
    ["endpoint", "method", "status"]
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["endpoint", "method"]
)


@router.get("/", response_class=Response)
async def metrics() -> Response:
    """
    Endpoint that exposes Prometheus metrics
    """
    return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)


# Middleware to track request metrics
class PrometheusMiddleware:
    def __init__(self, app: Callable[[Scope, Receive, Send], Awaitable[None]]) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        request = Request(scope)
        method = request.method
        path = request.url.path

        start_time = time.time()

        # Create a response interceptor
        original_send = send
        status_code = None

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
            await original_send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            # Record metrics after the response is sent
            if status_code:
                duration = time.time() - start_time
                REQUEST_COUNTER.labels(endpoint=path, method=method, status=str(status_code)).inc()
                REQUEST_LATENCY.labels(endpoint=path, method=method).observe(duration)
