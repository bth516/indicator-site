"""지표해석 FastAPI 앱 (개발 확인용).

실행: uvicorn backend.main:app --reload
- GET /api/latest  : 지표별 최신값 요약
- GET /api/history/{name} : 지표 시계열
"""
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

app = FastAPI(title="지표해석 API")


def load(name: str) -> dict:
    path = DATA_DIR / name
    if not path.exists():
        raise HTTPException(404, "데이터가 없습니다. 먼저 backend/fetch.py를 실행하세요.")
    return json.loads(path.read_text())


@app.get("/api/latest")
def latest():
    return load("latest.json")


@app.get("/api/fear-greed")
def fear_greed():
    return load("fear_greed.json")


@app.get("/api/divergence")
def divergence():
    return load("divergence.json")


@app.get("/api/history/{name}")
def history(name: str):
    data = load("history.json")
    if name not in data:
        raise HTTPException(404, f"알 수 없는 지표: {name}")
    return data[name]
