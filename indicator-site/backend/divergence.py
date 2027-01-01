"""RSI(14) 다이버전스 판정.

지그재그(반전 임계값 이상 움직일 때만 고점·저점 확정)로 스윙 고점/저점을 찾고,
최근 두 저점과 최근 두 고점의 가격·RSI를 비교해 네 가지 다이버전스를 판정한다.

- 상승 다이버전스(일반): 가격 저점 낮아짐 + RSI 저점 높아짐 → 하락 모멘텀 약화
- 하락 다이버전스(일반): 가격 고점 높아짐 + RSI 고점 낮아짐 → 상승 모멘텀 약화
- 히든 상승 다이버전스: 가격 저점 높아짐 + RSI 저점 낮아짐 → 상승 추세 지속 신호
- 히든 하락 다이버전스: 가격 고점 낮아짐 + RSI 고점 높아짐 → 하락 추세 지속 신호

사용법: python backend/divergence.py
출력: data/divergence.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# 지수별 지그재그 반전 임계값(%) — 변동성이 큰 자산일수록 크게 잡는다
TARGETS = {
    "kospi": ("코스피", 3.0),
    "kosdaq": ("코스닥", 3.0),
    "sp500": ("S&P 500", 3.0),
    "nasdaq": ("나스닥", 3.0),
    "btc": ("비트코인", 5.0),
    "gold": ("금", 3.0),
}


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def zigzag(close: pd.Series, threshold_pct: float) -> list[dict]:
    """반전 임계값 이상 되돌릴 때 직전 극값을 스윙 고점/저점으로 확정한다."""
    values = close.values
    dates = close.index
    pivots: list[dict] = []
    trend = 0  # 1 상승 구간(고점 추적), -1 하락 구간(저점 추적)
    extreme_idx = 0

    for i in range(1, len(values)):
        if trend >= 0 and values[i] > values[extreme_idx]:
            extreme_idx = i
            trend = 1
        elif trend <= 0 and values[i] < values[extreme_idx]:
            extreme_idx = i
            trend = -1
        elif trend == 1 and values[i] <= values[extreme_idx] * (1 - threshold_pct / 100):
            pivots.append({"type": "high", "idx": extreme_idx})
            trend = -1
            extreme_idx = i
        elif trend == -1 and values[i] >= values[extreme_idx] * (1 + threshold_pct / 100):
            pivots.append({"type": "low", "idx": extreme_idx})
            trend = 1
            extreme_idx = i

    # 마지막 진행 중인 극값도 후보로 포함 (미확정 표시)
    pivots.append({
        "type": "high" if trend >= 0 else "low",
        "idx": extreme_idx,
        "provisional": True,
    })
    for p in pivots:
        p["date"] = dates[p["idx"]].strftime("%Y-%m-%d")
        p["price"] = float(values[p["idx"]])
        p.setdefault("provisional", False)
    return pivots


RSI_MIN_DIFF = 2.0  # RSI 차이가 이보다 작으면 노이즈로 보고 신호로 치지 않는다


def classify_lows(prev: dict, cur: dict) -> dict | None:
    if abs(cur["rsi"] - prev["rsi"]) < RSI_MIN_DIFF:
        return None
    if cur["price"] < prev["price"] and cur["rsi"] > prev["rsi"]:
        return {"type": "상승 다이버전스", "kind": "bullish",
                "comment": "가격은 더 낮은 저점을 만들었지만 RSI 저점은 높아졌습니다. 하락 모멘텀이 약해지는 신호입니다."}
    if cur["price"] > prev["price"] and cur["rsi"] < prev["rsi"]:
        return {"type": "히든 상승 다이버전스", "kind": "hidden_bullish",
                "comment": "가격 저점은 높아졌지만 RSI 저점은 낮아졌습니다. 상승 추세가 이어질 수 있는 신호입니다."}
    return None


def classify_highs(prev: dict, cur: dict) -> dict | None:
    if abs(cur["rsi"] - prev["rsi"]) < RSI_MIN_DIFF:
        return None
    if cur["price"] > prev["price"] and cur["rsi"] < prev["rsi"]:
        return {"type": "하락 다이버전스", "kind": "bearish",
                "comment": "가격은 더 높은 고점을 만들었지만 RSI 고점은 낮아졌습니다. 상승 모멘텀이 약해지는 신호입니다."}
    if cur["price"] < prev["price"] and cur["rsi"] > prev["rsi"]:
        return {"type": "히든 하락 다이버전스", "kind": "hidden_bearish",
                "comment": "가격 고점은 낮아졌지만 RSI 고점은 높아졌습니다. 하락 추세가 이어질 수 있는 신호입니다."}
    return None


def analyze(history: dict, key: str, title: str, threshold: float) -> dict:
    item = history[key]
    index = pd.to_datetime(item["dates"])
    close = pd.Series(item["close"], index=index, dtype=float)
    high = pd.Series(item.get("high", item["close"]), index=index, dtype=float)
    low = pd.Series(item.get("low", item["close"]), index=index, dtype=float)
    rsi_series = rsi(close)
    # 고점은 high만, 저점은 low만 트레이싱한다
    highs = [p for p in zigzag(high, threshold) if p["type"] == "high"]
    lows = [p for p in zigzag(low, threshold) if p["type"] == "low"]
    for p in highs + lows:
        p["rsi"] = round(float(rsi_series.iloc[p["idx"]]), 1)
        p["price"] = round(p["price"], 2)
        del p["idx"]
    signals = []
    if len(lows) >= 2:
        sig = classify_lows(lows[-2], lows[-1])
        if sig:
            signals.append(sig)
    if len(highs) >= 2:
        sig = classify_highs(highs[-2], highs[-1])
        if sig:
            signals.append(sig)

    if signals:
        summary = " / ".join(s["type"] for s in signals) + " 감지"
    else:
        summary = "다이버전스 없음 — 가격과 RSI가 같은 방향으로 움직이고 있습니다."

    return {
        "title": title,
        "threshold_pct": threshold,
        "last_low": lows[-1] if lows else None,
        "prev_low": lows[-2] if len(lows) >= 2 else None,
        "last_high": highs[-1] if highs else None,
        "prev_high": highs[-2] if len(highs) >= 2 else None,
        "signals": signals,
        "summary": summary,
    }


def build() -> dict:
    history = json.loads((DATA_DIR / "history.json").read_text())
    return {key: analyze(history, key, title, thr) for key, (title, thr) in TARGETS.items()}


if __name__ == "__main__":
    result = build()
    (DATA_DIR / "divergence.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)
    )
    for item in result.values():
        print(f"[{item['title']}] {item['summary']}")
        for label, p in [("지난 저점", item["prev_low"]), ("이번 저점", item["last_low"]),
                         ("지난 고점", item["prev_high"]), ("이번 고점", item["last_high"])]:
            if p:
                mark = " (진행 중)" if p["provisional"] else ""
                print(f"  {label} {p['date']}  가격 {p['price']:,}  RSI {p['rsi']}{mark}")
    print(f"저장 완료: {DATA_DIR}/divergence.json")
