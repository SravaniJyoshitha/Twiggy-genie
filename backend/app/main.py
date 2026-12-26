

from fastapi import FastAPI
from app.api.profile import router as profile_router
from app.core.config import settings
from app.api.eval import router as eval_router
from app.api.auth import router as auth_router
from app.api.commerce import router as commerce_router
from app.api.restaurants import router as restaurants_router
from app.mcp_server import mcp_http_app
from contextlib import asynccontextmanager
from app.mcp_server import mcp, mcp_http_app
from app.api.chat import router as chat_router
from app.api.group_orders import router as group_orders_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(
    title=settings.app_name,
    description="AI-powered food discovery and ordering platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(eval_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(profile_router, prefix="/api")
app.include_router(commerce_router, prefix="/api")
app.include_router(restaurants_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(group_orders_router, prefix="/api")

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": settings.app_name,
    }

app.mount("/", mcp_http_app)
