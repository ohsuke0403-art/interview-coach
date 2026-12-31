"""就活エージェントのHTTP API 入り口"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from routers.coach import router
from eval_scoring import collect_overalls, wilcoxon_pvalue

load_dotenv(Path(__file__).resolve().parent / ".env")

app = FastAPI(title="就活エージェント API")

app.include_router(router)


@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.post("/eval/mini")
def eval_mini():
    """プロンプトのA/Bのoverallを比べ、p値を返す。"""
    overalls_a, overalls_b = collect_overalls()
    pvalue = wilcoxon_pvalue(overalls_a, overalls_b)
    alpha = 0.05
    return{
        "pvalue": pvalue,
        "alpha": 0.05,
        "significant": pvalue < alpha,
        "n": len(overalls_a),
        "overalls_a": overalls_a,
        "overalls_b": overalls_b,
    }

