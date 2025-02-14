import sys
from pathlib import Path

# Add both the backend and src directories to the Python path
backend_path = str(Path(__file__).parent)
sys.path.insert(0, backend_path)

from src.app.main import app

# This file just re-exports the app from src.app.main
# This allows us to run uvicorn main:app from the backend directory
# while keeping our src/app structure intact 

app = FastAPI(
    title=settings.APP_NAME, openapi_url=f"{settings.API_V1_STR}/openapi.json"
)

@app.get(f"{settings.API_V1_STR}/health")
async def healthcheck():
    return {"status": "ok"}

# Include auth endpoints
app.include_router(login.router, prefix=settings.API_V1_STR)
app.include_router(logout.router, prefix=settings.API_V1_STR)

# Include SEO endpoints (e.g., briefs, tracked pages, SERP)
app.include_router(seo.router, prefix=settings.API_V1_STR) 