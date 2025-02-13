from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import router
from src.app.core.config import settings
from src.app.core.admin import setup_admin

app = FastAPI(
    title=settings.APP_NAME,
    description=settings.APP_DESCRIPTION,
    version=settings.APP_VERSION,
    license_info={
        "name": settings.LICENSE_NAME,
    },
    contact={
        "name": settings.CONTACT_NAME,
        "email": settings.CONTACT_EMAIL,
    },
)

# Set all CORS enabled origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Set up admin interface
admin = setup_admin(app)

app.include_router(router)
