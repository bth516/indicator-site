"""공포·탐욕지수 계산.

야후파이낸스 시계열(data/history.json)만으로 국장·미장·코인 지수를 산출한다.
각 구성 요소를 최근 3년 분포에서의 백분위(0~100)로 바꾼 뒤 동일 가중 평균한다.
백분위 방식이라 시장이 달라도 같은 잣대로 비교할 수 있고, 산출 근거를 공개하기 쉽다.

구성 요소
- 국장: 코스피 모멘텀(125일선 대비), RSI(14), 실현변동성(역), 52주 위치,
        코스닥 상대강도, 원/달러 환율 변화(역)
- 미장: S&P500 모멘텀, RSI(14), VIX(역), 52주 위치, 나스닥 상대강도
- 코인: 비트코인 모멘텀, RSI(14), 실현변동성(역), 52주 위치, 고점 대비 낙폭

사용법: python backend/fear_greed.py
출력: data/fear_greed.json (최신값, 구성 요소 점수, 시계열, 구간별 이후 수익률)
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PCT_WINDOW = 756  # 백분위 기준 기간: 약 3년
MIN_PERIODS = 252


def load_series(history: dict, name: str) -> pd.Series:
    item = history[name]
    return pd.Series(item["close"], index=pd.to_datetime(item["dates"]), dtype=float)


def percentile_rank(s: pd.Series) -> pd.Series:
    """각 시점 값이 직전 PCT_WINDOW 구간에서 몇 번째 백분위인지 0~100으로."""
    def rank(window: np.ndarray) -> float:
        return float((window[:-1] < window[-1]).mean() * 100)

    return s.rolling(PCT_WINDOW, min_periods=MIN_PERIODS).apply(rank, raw=True)


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def components(history: dict) -> dict[str, dict[str, pd.Series]]:
    kospi = load_series(history, "kospi")
    kosdaq = load_series(history, "kosdaq")
    sp500 = load_series(history, "sp500")
    nasdaq = load_series(history, "nasdaq")
    vix = load_series(history, "vix")
    usdkrw = load_series(history, "usdkrw")
    btc = load_series(history, "btc")

    def momentum(c: pd.Series) -> pd.Series:
        return c / c.rolling(125).mean() - 1

    def realized_vol(c: pd.Series) -> pd.Series:
        return c.pct_change().rolling(20).std() * np.sqrt(252)

    def pos_52w(c: pd.Series) -> pd.Series:
        lo = c.rolling(252).min()
        hi = c.rolling(252).max()
        return (c - lo) / (hi - lo)

    def rel_strength(a: pd.Series, b: pd.Series) -> pd.Series:
        ratio = (a / b).dropna()
        return ratio / ratio.rolling(60).mean() - 1

    kr_fx = usdkrw.reindex(kospi.index, method="ffill")
    us_vix = vix.reindex(sp500.index, method="ffill")

    return {
        "kr": {
            "모멘텀": percentile_rank(momentum(kospi)),
            "RSI": rsi(kospi),
            "변동성": 100 - percentile_rank(realized_vol(kospi)),
            "52주 위치": pos_52w(kospi) * 100,
            "코스닥 상대강도": percentile_rank(rel_strength(kosdaq, kospi)),
            "환율": 100 - percentile_rank(kr_fx.pct_change(20)),
        },
        "us": {
            "모멘텀": percentile_rank(momentum(sp500)),
            "RSI": rsi(sp500),
            "VIX": 100 - percentile_rank(us_vix),
            "52주 위치": pos_52w(sp500) * 100,
            "나스닥 상대강도": percentile_rank(rel_strength(nasdaq, sp500)),
        },
        "crypto": {
            "모멘텀": percentile_rank(momentum(btc)),
            "RSI": rsi(btc),
            "변동성": 100 - percentile_rank(realized_vol(btc)),
            "52주 위치": pos_52w(btc) * 100,
            "고점 대비 낙폭": percentile_rank(btc / btc.rolling(365).max() - 1),
        },
    }


def label(score: float) -> str:
    if score < 25:
        return "극단적 공포"
    if score < 45:
        return "공포"
    if score <= 55:
        return "중립"
    if score < 75:
        return "탐욕"
    return "극단적 탐욕"


def zone_forward_returns(index: pd.Series, price: pd.Series) -> dict:
    """지수 구간별로 1·3·6개월 뒤 가격 수익률 평균 (검증용)."""
    zones = [(0, 25, "극단적 공포"), (25, 45, "공포"), (45, 55, "중립"),
             (55, 75, "탐욕"), (75, 101, "극단적 탐욕")]
    result = {}
    for lo, hi, name in zones:
        mask = (index >= lo) & (index < hi)
        entry = {}
        for days, key in [(21, "1m"), (63, "3m"), (126, "6m")]:
            fwd = price.shift(-days) / price - 1
            vals = fwd[mask].dropna()
            entry[key] = {
                "avg_pct": round(float(vals.mean() * 100), 2) if len(vals) else None,
                "count": int(len(vals)),
            }
        result[name] = entry
    return result


def build() -> dict:
    history = json.loads((DATA_DIR / "history.json").read_text())
    comps = components(history)
    prices = {
        "kr": load_series(history, "kospi"),
        "us": load_series(history, "sp500"),
        "crypto": load_series(history, "btc"),
    }
    titles = {"kr": "국장", "us": "미장", "crypto": "코인"}

    output = {}
    for market, comp in comps.items():
        frame = pd.DataFrame(comp)
        index = frame.mean(axis=1, skipna=False).dropna()
        latest_date = index.index[-1]
        score = float(index.iloc[-1])
        prev = float(index.iloc[-2]) if len(index) > 1 else score
        week_ago = float(index.iloc[-6]) if len(index) > 6 else score

        output[market] = {
            "title": titles[market],
            "date": latest_date.strftime("%Y-%m-%d"),
            "score": round(score, 1),
            "label": label(score),
            "change_1d": round(score - prev, 1),
            "change_1w": round(score - week_ago, 1),
            "components": {
                name: round(float(frame[name].loc[latest_date]), 1) for name in frame.columns
            },
            "history": {
                "dates": [d.strftime("%Y-%m-%d") for d in index.index],
                "score": [round(float(v), 1) for v in index],
            },
            "zone_forward_returns": zone_forward_returns(
                index, prices[market].reindex(index.index, method="ffill")
            ),
        }
    return output


if __name__ == "__main__":
    result = build()
    (DATA_DIR / "fear_greed.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2)
    )
    for market, item in result.items():
        print(
            f"{item['title']} {item['date']}: {item['score']}점 ({item['label']}) "
            f"전일 {item['change_1d']:+.1f} / 1주 {item['change_1w']:+.1f}"
        )
        print("  구성:", ", ".join(f"{k} {v}" for k, v in item["components"].items()))
    print(f"저장 완료: {DATA_DIR}/fear_greed.json")
