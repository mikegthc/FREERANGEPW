# AI Marketing Suite Backend

A powerful backend system built with FastAPI for AI-driven marketing automation and analytics.

## Technologies Used

- FastAPI - Modern, fast web framework for building APIs with Python
- PostgreSQL - Advanced open-source relational database
- SQLAlchemy - SQL toolkit and ORM
- FastCRUD - Efficient CRUD operations
- Redis - In-memory data store for caching and queues
- ARQ - Job queues for background tasks
- JWT - Token-based authentication
- Pytest - Testing framework
- Docker - Containerization
- Poetry - Dependency management

## Project Structure

```
backend/
├── src/                    # Source code
│   ├── app/               # Application package
│   │   ├── api/          # API endpoints
│   │   ├── core/         # Core functionality
│   │   ├── crud/         # Database operations
│   │   ├── models/       # SQLAlchemy models
│   │   └── schemas/      # Pydantic schemas
│   ├── scripts/          # Utility scripts
│   └── tests/            # Test suite
├── migrations/            # Alembic migrations
└── docker/               # Docker configuration
```

## Getting Started

### Prerequisites

- Python 3.8+
- PostgreSQL
- Redis
- Docker (optional)

### Environment Setup

1. Create a `.env` file in the `src` directory with the following variables:

```bash
# App Settings
APP_NAME="AI Marketing Suite"
APP_DESCRIPTION="AI-powered marketing automation platform"
APP_VERSION="0.1"

# Database
POSTGRES_USER=your_user
POSTGRES_PASSWORD=your_password
POSTGRES_SERVER=localhost
POSTGRES_PORT=5432
POSTGRES_DB=your_db

# Redis
REDIS_CACHE_HOST=localhost
REDIS_CACHE_PORT=6379

# Admin User
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=admin123
ADMIN_NAME=Admin
ADMIN_USERNAME=admin

# JWT
SECRET_KEY=your_secret_key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
```

### Installation

1. Install dependencies:
```bash
poetry install
```

2. Run database migrations:
```bash
poetry run alembic upgrade head
```

3. Create first superuser:
```bash
poetry run python -m src.scripts.create_first_superuser
```

### Running the Application

#### Development
```bash
poetry run uvicorn src.app.main:app --reload
```

#### Production
```bash
poetry run gunicorn src.app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000
```

### Docker Deployment

1. Build and run with docker-compose:
```bash
docker-compose up --build
```

## API Documentation

Once the application is running, you can access:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

