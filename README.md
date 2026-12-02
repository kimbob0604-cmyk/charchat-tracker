# 캐릭터챗 트래커 — 키다리스튜디오(티즈) · 엔키AX(탑툰챗)

웹툰 IP 위에 AI 캐릭터챗을 붙인 두 회사의 공개 웹·앱 지표를 매일 받아 매출군에 잇고, 백테스트로 지표가 실적·주가와 얼마나 맞았는지 보는 대시보드. 키다리 트래커와 엔키AX 트래커를 합친 것.

- 페이지: `docs/index.html` — 요약 · AI챗(탑툰챗·캐릭터·티즈) · 웹툰(탑툰·레진 KR/US/JP·레진스낵) · 앱 · 실적·주가 · 추정(엔키 4Q26·리포트, 키다리 27·28·티즈 계산기) · 백테스트 · 정의
- 수집: `collect.py` = `collect_e.py`(탑툰챗 공개 트래커·캐릭터·탑툰 랭킹·iOS·주가·KOSDAQ/KOSPI → e.db) + `collect_k.py`(티즈·레진·레진스낵·구글플레이·iOS·주가 → k.db)
- 백테스트: `bt.py` → `data/backtest.json` (탑툰챗 활동지수·세션 vs 회사 지표·챗 매출, 레진 KR 조회 vs 웹툰 매출, 티즈 4Q26 사전 추정). 레진 과거 조회는 `wayback_lezhin.py`(인터넷 아카이브)
- 손으로 넣는 값: `data/k_finance.json`, `data/e_finance.json`, `data/e_reports.json`, `benchmark/peers.json`
- 매일: `run.sh` (collect → thumbs → bt → build → commit/push), launchd 09:05
- 투자 권유가 아니며, 수치는 공개 지표 기반 추정치입니다.
