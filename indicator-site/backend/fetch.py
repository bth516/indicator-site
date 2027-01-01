"""야후파이낸스에서 지표 원천 데이터를 수집해 JSON으로 저장한다.

사용법: python backend/fetch.py
출력: data/latest.json (요약), data/history.json (시계열)
"""
import json
from pathlib import Path

import yfinance as yf

TICKERS = {
    "kospi": "^KS11",
    "kosdaq": "^KQ11",
    "sp500": "^GSPC",
    "nasdaq": "^IXIC",
    "vix": "^VIX",
    "usdkrw": "KRW=X",
    "btc": "BTC-USD",
    "gold": "GC=F",
    "wti": "CL=F",
    "us10y": "^TNX",
}

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def fetch_all(period: str = "5y") -> dict:
    result = {}
    for name, symbol in TICKERS.items():
        hist = yf.Ticker(symbol).history(period=period, auto_adjust=False)
        if hist.empty:
            print(f"[warn] {name} ({symbol}): 데이터 없음")
            continue
        closes = hist["Close"].dropna()
        volumes = hist["Volume"].fillna(0)
        # 야후가 가끔 고가/저가를 0으로 주는 날이 있어 종가로 대체한다
        highs = hist["High"].loc[closes.index].where(lambda s: s > 0, closes)
        lows = hist["Low"].loc[closes.index].where(lambda s: s > 0, closes)
        result[name] = {
            "symbol": symbol,
            "dates": [d.strftime("%Y-%m-%d") for d in closes.index],
            "close": [round(float(v), 4) for v in closes],
            "high": [round(float(v), 4) for v in highs],
            "low": [round(float(v), 4) for v in lows],
            "volume": [int(v) for v in volumes.loc[closes.index]],
        }
        print(f"[ok] {name} ({symbol}): {len(closes)}일, 최근 {closes.index[-1].date()} {closes.iloc[-1]:,.2f}")
    return result


def summarize(data: dict) -> dict:
    summary = {}
    for name, series in data.items():
        close = series["close"]
        last = close[-1]
        prev = close[-2] if len(close) > 1 else last
        summary[name] = {
            "date": series["dates"][-1],
            "close": last,
            "change_pct": round((last / prev - 1) * 100, 2) if prev else None,
            "high_52w": max(close[-252:]),
            "low_52w": min(close[-252:]),
        }
    return summary


if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    data = fetch_all()
    (DATA_DIR / "history.json").write_text(json.dumps(data, ensure_ascii=False))
    (DATA_DIR / "latest.json").write_text(
        json.dumps(summarize(data), ensure_ascii=False, indent=2)
    )
    print(f"저장 완료: {DATA_DIR}/history.json, latest.json")
