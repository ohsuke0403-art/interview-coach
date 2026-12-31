"""就活エージェントのHTTP API 入り口"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from routers.coach import router

load_dotenv(Path(__file__).resolve().parent / ".env")

app = FastAPI(title="就活エージェント API")

app.include_router(router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
