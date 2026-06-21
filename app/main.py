from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.routers import admin_products, catalog, query
from app.services.embeddings import preload_embedding_model

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    preload_embedding_model()
    if settings.use_ollama:
        from app.services.ollama import warmup

        warmup()
    yield


app = FastAPI(
    title="Insurance Product Assistant",
    description="Customer Q&A over product policy documents.",
    version="1.1.0",
    lifespan=lifespan,
)

app.include_router(catalog.router)
app.include_router(admin_products.router)
app.include_router(query.router)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def customer_home():
    page = STATIC_DIR / "index.html"
    if page.exists():
        return FileResponse(page)
    return {"message": "Customer portal not found."}


@app.get("/admin")
def admin_home():
    page = STATIC_DIR / "admin.html"
    if page.exists():
        return FileResponse(page)
    return {"message": "Admin portal not found."}


@app.get("/health")
def health() -> dict:
    payload: dict = {"status": "ok"}
    if settings.use_ollama:
        from app.services.ollama import is_available

        payload["ollama_available"] = is_available()
    return payload
