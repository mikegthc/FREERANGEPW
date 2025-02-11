

rules:
  # 1. General Project Structure
  - name: "Project Structure"
    description: >
      Maintain a clear separation of concerns by organizing code into:
      - `api/` (routes), `core/` (configs, security, logging),
        `models/` (ORM), `crud/` (DB interactions), `schemas/` (Pydantic models).
      This keeps the codebase modular and helps new contributors quickly locate functionality.

  # 2. Pydantic and SQLAlchemy
  - name: "Pydantic & SQLAlchemy Integration"
    description: >
      - Keep your SQLAlchemy models in `models/` and your Pydantic schemas in `schemas/`.
      - For each new database entity:
         1. Create a model in `models`.
         2. Create corresponding schemas in `schemas`.
         3. Create CRUD operations in `crud`.
      - Avoid mixing raw SQL in routes; rely on CRUD functions for database operations.

  # 3. CRUD Operations with fastcrud
  - name: "CRUD Best Practices"
    description: >
      - Use `FastCRUD[...]` to auto-generate standard CRUD methods (get, create, update, delete).
      - When retrieving data with `get` or `get_multi`, specify `schema_to_select` for more efficient queries.
      - Soft-delete vs. Hard-delete:
        - `.delete(...)` for soft-deletion (if `PersistentDeletion`-like mixin is used).
        - `.db_delete(...)` for physically removing rows.

  # 4. Environment & Settings
  - name: "Environment Variables"
    description: >
      - Always load secret keys, credentials, and environment-based configs from `.env` or environment variables.
      - Keep secrets out of version control. The `.env` file should be excluded via `.gitignore`.
      - Use a central `Settings` class in `core/config.py` to store environment-specific variables (DB URL, Redis, JWT secrets, etc.).

  # 5. JWT Authentication
  - name: "JWT Auth"
    description: >
      - Store short-lived access tokens in memory on the client; store refresh tokens in HTTP-only cookies.
      - In routes that require authentication, prefer a `get_current_user` dependency.
      - When logging out, blacklist both the access token and refresh token to invalidate the user session.

  # 6. Caching Decorator
  - name: "Caching with Redis"
    description: >
      - For GET endpoints returning frequently fetched data, use `@cache(key_prefix=..., resource_id_name=...)`.
      - Use `to_invalidate_extra` or `pattern_to_invalidate_extra` for automatically invalidating caches on POST, PATCH, or DELETE requests.
      - Distinguish between “data-level” caching (via Redis keys) and “client-side” caching (via `Cache-Control` headers).

  # 7. Rate Limiter
  - name: "Rate Limiting"
    description: >
      - Protect key endpoints using the `rate_limiter_dependency`.
      - Set global fallback limits in `.env` (e.g., 10 requests per hour).
      - For advanced usage, define user tiers and per-tier rate limits in the `tier` and `rate_limit` tables.
      - If a user’s token is absent, fallback to IP-based limiting.

  # 8. Background Tasks (ARQ)
  - name: "Async Tasks with ARQ"
    description: >
      - Keep long-running, resource-intensive tasks off the request/response cycle. 
      - Define tasks in `core/worker/functions.py` and list them in `core/worker/settings.py`.
      - Spin up an ARQ worker as a separate service or container to process the tasks.

  # 9. Docker Compose & Deployment
  - name: "Docker / Gunicorn / Nginx"
    description: >
      - For local dev: prefer uvicorn `--reload`.
      - For production: switch to gunicorn with uvicorn workers.
      - Use Nginx as a reverse proxy, load balancer, or TLS terminator.
      - Maintain separate docker-compose services for API, worker, and DB.
      - Keep logs in a dedicated `logs/` folder (e.g., `core/logger.py` sets up rotating file handlers).

  # 10. Documentation & Testing
  - name: "Docs & Tests"
    description: >
      - Provide interactive docs using FastAPI’s OpenAPI routes.
      - Hide `/docs` and `/openapi.json` in production or secure them behind an authenticated route.
      - For testing:
        1. Use pytest (`python -m pytest`).
        2. Rely on local/temporary DB or use mocking/factories.
      - Store your test utilities in `tests/helpers` to keep them organized.

  # 11. HTTP Exceptions
  - name: "Consistent Error Handling"
    description: >
      - Use built-in `http_exceptions` from `core/exceptions.http_exceptions` (e.g., `NotFoundException`, `ForbiddenException`, etc.).
      - When the exact detail is important, pass a message to the exception. Otherwise, rely on the default text for simplicity.
      - Resist returning plain `{"detail": "..."}` dictionaries—use a custom or `fastcrud`-based exception class for consistency.

  # 12. Clean Code & Linting
  - name: "Code Quality"
    description: >
      - Use ruff or flake8 to detect code style issues and mypy for static type checking.
      - Maintain minimal complexity: prefer dividing big logic into smaller utilities.
      - Format code with black or your chosen formatter.
      - Use pre-commit hooks (e.g. `.pre-commit-config.yaml`) to automate lint checks and reformatting.
