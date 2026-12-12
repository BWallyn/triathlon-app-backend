from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.auth import require_token
from app.config import get_config
from app.db import init_db
from app.routers import activities, metrics, settings, summary, wellness


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Tri Coach API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_config().cors_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


for r in (activities, metrics, settings, summary, wellness):
    app.include_router(r.router, dependencies=[Depends(require_token)])
