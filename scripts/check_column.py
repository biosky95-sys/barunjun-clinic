"""칼럼 자동 발행 전 검사. 사용: python3 scripts/check_column.py posts/파일.md  (문제가 있으면 종료 코드 1)"""
import re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
REGION = r"성남|수진역|중원구"
BAN = r"완치|100\s?%|최고|유일|최저가|할인|무료|이벤트|후기|부작용(이|은|도)? ?없|보장|비대면|탕전실|잘하는|추천|1위|명의|특효|뿌리 ?뽑|확실히 낫|반드시 낫|치료 ?사례|환자 ?사례|다른 (한의원|병원)보다"
p = Path(sys.argv[1]); s = p.read_text(encoding="utf-8"); err = []
_, head, body = s.split("---", 2)
m = dict((a.strip(), b.strip()) for a, b in (l.split(":", 1) for l in head.strip().splitlines() if ":" in l))
for k in ("제목", "요약", "분류", "작성일", "주소", "병명"):
    if not m.get(k): err.append(f"머리말에 '{k}' 없음")
names = [x.strip() for x in m.get("병명", "").split(",") if x.strip()]
has = lambda t: any(n in t for n in names)
main, _, faq = body.partition("## 자주 묻는 질문")
paras = [x for x in main.strip().split("\n\n") if x and not x.startswith("#")]
for name, t in (("제목", m.get("제목", "")), ("요약", m.get("요약", "")), ("앞 세 문단", " ".join(paras[:3])), ("자주 묻는 질문", faq)):
    if not has(t): err.append(f"{name}에 병명 없음")
    if not re.search(REGION, t): err.append(f"{name}에 지역 없음")
n = len(re.findall(REGION, main))
if n > 5: err.append(f"본문 지역 표현이 {n}번으로 지나치게 많음(5번까지)")
for b in re.finditer(BAN, s): err.append(f"쓰면 안 되는 말: {b.group(0)}")
if re.search(r"^\s*(\||- |\d+\. )", main, re.M): err.append("본문에 표나 목록이 있음")
if len(re.findall(r"^## ", main, re.M)) > 2: err.append("소제목이 2개를 넘음")
if len(re.findall(r"^Q\. ", faq, re.M)) != 3 or len(re.findall(r"^A\. ", faq, re.M)) != 3: err.append("질문과 답이 3개가 아님")
size = len(re.sub(r"\s", "", main))
if not 800 <= size <= 1900: err.append(f"본문 길이 {size}자(800~1900자)")
if not re.search(r"진료를 받|병원으로|병원에|119", main): err.append("병원에 먼저 가야 할 때가 없음")
for l in re.findall(r"\]\(([^)#]+)(#[^)]*)?\)", s):
    if not l[0].startswith("http") and not (ROOT / l[0]).exists(): err.append(f"없는 연결: {l[0]}")
if not re.fullmatch(r"[a-z0-9-]+", m.get("주소", "")): err.append("주소 형식 오류")
if "공개" in m: err.append("'공개' 줄이 남아 있음")
for q in (ROOT / "posts").glob("*.md"):
    if q.resolve() != p.resolve() and not q.name.startswith("_") and re.search(rf"^(주소: {re.escape(m.get('주소',''))}|제목: {re.escape(m.get('제목',''))})$", q.read_text(encoding="utf-8"), re.M):
        err.append(f"{q.name} 와 주소나 제목이 같음")
print("\n".join("X " + e for e in err) or f"통과: 본문 {size}자, 지역 {n}번"); sys.exit(bool(err))
