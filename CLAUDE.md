# 홈페이지 정기 건강 칼럼 일정

한국 시간 2026-12-30부터 2027-01-12까지 정기 자동 칼럼은 ADHD 특집이다. 이 기간에는 scripts/adhd_series.py에 준비된 당일 원고를 scripts/columns_build.py와 기존 SEO 동기화 일정으로 발행한다. 별도의 정기 한약 칼럼이나 같은 주제의 중복 글은 추가하지 않는다. 당일 원고가 아직 없으면 저장소 루트에서 python -c "from scripts.adhd_series import publish_due; from pathlib import Path; publish_due(Path('posts'))"로 생성하고 새로 생긴 해당 연재 원고만 커밋한다. 이미 있으면 정기 작업은 변경 없이 마친다.

2027-01-13부터 기존 정기 칼럼 주제 선정을 재개한다. 이 안내는 정기 칼럼에만 적용한다.
