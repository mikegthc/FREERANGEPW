# dev-only autoreload wrapper for ARQ worker
from watchfiles import DefaultFilter, run_process


class IgnoreStuff(DefaultFilter):
    def __call__(self, change, path):
        if any(p in path for p in ("/.venv/", "/.git/", "/__pycache__/", "/migrations/", "/logs/")):
            return False
        return super().__call__(change, path)

def _run_worker():
    import asyncio

    from loguru import logger

    from src.scripts.run_graph_worker import main
    try:
        asyncio.run(main())
    except asyncio.CancelledError:
        logger.debug("Reload: asyncio task cancelled")
    except SystemExit:
        # avoid noisy tracebacks on clean exits
        pass

if __name__ == "__main__":
    # watch your source dirs; add more paths as needed
    run_process(
        "src",
        target=_run_worker,
        # optional: ignore noisy dirs
        kwargs={},
        # Debounce restarts (ms)
        debounce=400,
        watch_filter=IgnoreStuff(),
    )
