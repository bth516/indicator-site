# 지표해석

공포·탐욕지수, PBR 밴드, 다이버전스, 모멘텀 등 시장 지표를 해석해 보여주는 사이트.

## 구조

- `backend/fetch.py` — 야후파이낸스에서 데이터 수집 → `data/*.json` 생성
- `backend/fear_greed.py` — 국장·미장·코인 공포·탐욕지수 계산 → `data/fear_greed.json`
- `backend/main.py` — FastAPI (개발 확인용, 향후 알림·회원 기능 시 실서버 승격)
- 프론트엔드는 정적 페이지로 Cloudflare Pages 무료 배포 예정

## 실행

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python backend/fetch.py
.venv/bin/uvicorn backend.main:app --reload
```

## 데이터 소스

초기에는 야후파이낸스만 사용한다. 신용잔고·수급·PBR 같은 국내 전용 데이터는
필요해지는 시점에 공공데이터포털·한국은행 ECOS 등을 추가한다.
