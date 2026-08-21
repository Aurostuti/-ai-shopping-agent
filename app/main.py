from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.agent import run_agent, load_catalog

app = FastAPI(title="AI Shopping Agent", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"


class ShopRequest(BaseModel):
    query: str
    budget: Optional[float] = None


@app.get("/")
def serve_frontend():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/products")
def get_products():
    return load_catalog()


@app.post("/api/agent/shop")
def agent_shop(req: ShopRequest):
    return run_agent(req.query, req.budget)


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
