"""바른준한의원 건강정보(칼럼) 생성·보강 스크립트.

하는 일
1. posts/*.md (원장님이 쓰는 글) → column-<주소>.html 페이지로 변환
2. 모든 column-*.html 에 작성자·작성일·분류, 관련 글, 병원 안내, 구조화 데이터를 보강
   (BlogStudio 로 올린 글도 똑같이 보강됨)
3. columns.html(건강정보 목록)을 분류 탭이 있는 목록으로 다시 만듦
4. 홈 화면에 '최신 건강정보' 영역을 넣고, llms.txt 에 글 목록을 추가

GitHub Actions(.github/workflows/seo-sync.yml)에서 자동 실행된다.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POSTS = ROOT / "posts"
BASE = "https://barunjoon.com"
CLINIC = "바른준한의원"
DOCTOR = "조형준"
DOCTOR_TITLE = "대표원장"
PHONE = "031-722-2161"
TEL = "tel:0317222161"
ADDRESS = "경기도 성남시 중원구 광명로 119, 금성빌딩 2층"
NAVER_MAP = "https://naver.me/GeUXqdb0"
BLOG = "https://blog.naver.com/barnjun"
HOURS = "평일 09:00~19:00 · 토요일 09:00~14:00 · 점심시간 13:00~14:00 · 일요일·공휴일 휴진"
DEFAULT_IMAGE = f"{BASE}/barunjoon-search-thumb.jpg"
TODAY = date.today().isoformat()
GENERATOR = "barunjoon-posts"

# 분류 이름, 관련 진료 페이지, 자동 분류 키워드(제목 기준, 위에서부터 먼저 맞는 것)
CATEGORIES = [
    ("ADHD", "columns.html", "건강정보", ["ADHD"]),
    ("교통사고", "traffic.html", "자동차사고 후유증", ["교통사고", "자동차사고", "자동차보험", "추돌"]),
    ("소아·성장", "children.html", "소아 클리닉", ["아이", "소아", "어린이", "성장", "틱", "수험생"]),
    ("여성건강", "women.html", "여성 클리닉", ["생리", "갱년기", "산후", "임신", "난임", "여성"]),
    ("진료·치료 안내", "index.html#information", "진료 안내", ["약침", "실비", "실손", "보험", "주차", "첫 방문", "초진", "진료 과정", "예약", "비용"]),
    ("피로·보약", "tonic.html", "보약 클리닉", ["피로", "피곤", "보약", "공진단", "기력", "한약"]),
    ("호흡기·알레르기", "allergy.html", "알레르기 클리닉", ["비염", "코막힘", "후비루", "기침", "가래", "아토피", "두드러기", "알레르기", "감기"]),
    ("소화기", "digestive.html", "소화기 클리닉", ["소화", "더부룩", "내시경", "역류", "속쓰림", "변비", "설사", "체기", "위염", "과민성"]),
    ("수면·심신", "mind.html", "심신 클리닉", ["불면", "수면", "잠", "불안", "공황", "스트레스", "우울", "두근"]),
    ("통증·근골격", "pain.html", "통증 클리닉", ["허리", "목", "어깨", "무릎", "디스크", "통증", "손목", "손가락", "방아쇠", "엘보", "발목", "발뒤꿈치", "관절", "MRI", "담", "근육"]),
]
CAT_NAMES = [c[0] for c in CATEGORIES]
DEFAULT_CAT = "진료·치료 안내"

BYLINE_START, BYLINE_END = "<!-- BJ_BYLINE_START -->", "<!-- BJ_BYLINE_END -->"
MORE_START, MORE_END = "<!-- BJ_MORE_START -->", "<!-- BJ_MORE_END -->"
STYLE_START, STYLE_END = "<!-- BJ_STYLE_START -->", "<!-- BJ_STYLE_END -->"
SCHEMA_START, SCHEMA_END = "<!-- BJ_SCHEMA_START -->", "<!-- BJ_SCHEMA_END -->"
HOME_START, HOME_END = "<!-- BJ_COLUMNS_HOME_START -->", "<!-- BJ_COLUMNS_HOME_END -->"
HOME_CSS_START, HOME_CSS_END = "/* BJ_COLUMNS_HOME_CSS_START */", "/* BJ_COLUMNS_HOME_CSS_END */"
LLMS_START, LLMS_END = "<!-- COLUMNS_START -->", "<!-- COLUMNS_END -->"


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def strip_tags(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def dot_date(iso: str) -> str:
    return iso.replace("-", ".") if iso else ""


def replace_block(doc: str, start: str, end: str, block: str) -> tuple[str, bool]:
    if start in doc and end in doc:
        return re.sub(re.escape(start) + r".*?" + re.escape(end), lambda _m: block, doc, count=1, flags=re.S), True
    return doc, False


def get_meta(doc: str, attr: str, name: str) -> str:
    m = re.search(rf'<meta\s+{attr}="{re.escape(name)}"\s+content="([^"]*)"', doc, flags=re.I)
    return html.unescape(m.group(1)).strip() if m else ""


def set_meta(doc: str, attr: str, name: str, value: str) -> str:
    tag = f'<meta {attr}="{name}" content="{esc(value)}">'
    pattern = rf'<meta\s+{attr}="{re.escape(name)}"\s+content="[^"]*">'
    if re.search(pattern, doc, flags=re.I):
        return re.sub(pattern, lambda _m: tag, doc, count=1, flags=re.I)
    return doc.replace("</head>", tag + "\n</head>", 1)


def git_first_date(path: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "log", "--diff-filter=A", "--format=%ad", "--date=short", "--", path.name],
            cwd=ROOT, capture_output=True, text=True, timeout=20,
        ).stdout.split()
        return out[-1] if out else ""
    except Exception:
        return ""


def guess_category(title: str, desc: str) -> str:
    for text in (title, desc):
        for name, _page, _label, words in CATEGORIES:
            if any(w in text for w in words):
                return name
    return DEFAULT_CAT


def cat_info(name: str) -> tuple[str, str]:
    for n, page, label, _w in CATEGORIES:
        if n == name:
            return page, label
    return "index.html#information", "진료 안내"


# ---------------------------------------------------------------- Markdown

def md_inline(text: str) -> str:
    out = esc(text)
    out = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", lambda m: img_tag(m.group(2), m.group(1)), out)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: link_tag(m.group(2), m.group(1)), out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    return out


def media_src(src: str) -> str:
    src = html.unescape(src)
    if re.match(r"^(https?:)?//", src) or src.startswith("/"):
        return src
    return "posts/" + src.lstrip("./")


def img_tag(src: str, alt: str) -> str:
    return f'<img loading="lazy" src="{esc(media_src(src))}" alt="{alt}">'


def link_tag(href: str, label: str) -> str:
    href = html.unescape(href)
    ext = href.startswith("http") and "barunjoon.com" not in href
    extra = ' target="_blank" rel="noopener"' if ext else ""
    return f'<a href="{esc(href)}"{extra}>{label}</a>'


def md_to_html(md: str) -> tuple[str, list[tuple[str, str]], list[tuple[str, str]], str]:
    """본문 HTML, 소제목 목록(id, 제목), FAQ 목록(질문, 답), 첫 이미지 주소를 돌려준다."""
    lines = md.replace("\r\n", "\n").split("\n")
    body: list[str] = []
    toc: list[tuple[str, str]] = []
    faqs: list[tuple[str, str]] = []
    first_img = ""
    para: list[str] = []
    in_faq = False
    pending_q = ""
    i = 0

    def flush_para():
        if para:
            body.append("<p>" + "<br>".join(md_inline(x) for x in para) + "</p>")
            para.clear()

    while i < len(lines):
        raw = lines[i]
        line = raw.strip()
        if not line:
            flush_para(); i += 1; continue
        if in_faq:
            mq = re.match(r"^(?:Q|질문)\s*[.:：)]\s*(.+)$", line)
            ma = re.match(r"^(?:A|답)\s*[.:：)]\s*(.+)$", line)
            if mq:
                pending_q = mq.group(1).strip(); i += 1; continue
            if ma and pending_q:
                ans = [ma.group(1).strip()]
                i += 1
                while i < len(lines) and lines[i].strip() and not re.match(r"^(?:Q|질문)\s*[.:：)]", lines[i].strip()) and not lines[i].startswith("#"):
                    ans.append(lines[i].strip()); i += 1
                faqs.append((pending_q, " ".join(ans))); pending_q = ""
                continue
            if not line.startswith("#"):
                i += 1; continue
        m = re.match(r"^(#{2,3})\s+(.+)$", line)
        if m:
            flush_para()
            level, title = len(m.group(1)), m.group(2).strip()
            if level == 2 and re.sub(r"\s", "", title) in ("자주묻는질문", "FAQ", "자주하는질문"):
                in_faq = True; i += 1; continue
            in_faq = False
            if level == 2:
                hid = f"s{len(toc) + 1}"
                toc.append((hid, title))
                body.append(f'<h2 id="{hid}">{md_inline(title)}</h2>')
            else:
                body.append(f"<h3>{md_inline(title)}</h3>")
            i += 1; continue
        if line.startswith("# "):
            i += 1; continue  # 큰 제목은 머리말의 '제목'을 쓴다
        mi = re.match(r"^!\[([^\]]*)\]\(([^)\s]+)\)$", line)
        if mi:
            flush_para()
            src, alt = mi.group(2), mi.group(1)
            if not first_img:
                first_img = media_src(src)
            cap = f"<figcaption>{esc(alt)}</figcaption>" if alt else ""
            body.append(f"<figure>{img_tag(src, esc(alt))}{cap}</figure>")
            i += 1; continue
        if line.startswith(">"):
            flush_para()
            quote = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quote.append(lines[i].strip().lstrip(">").strip()); i += 1
            body.append("<blockquote>" + "<br>".join(md_inline(x) for x in quote) + "</blockquote>")
            continue
        if line.startswith("!!") or line.startswith("※"):
            flush_para()
            body.append(f'<div class="note"><p>{md_inline(line.lstrip("!").strip())}</p></div>')
            i += 1; continue
        if re.match(r"^[-*]\s+", line):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]).strip()); i += 1
            body.append("<ul>" + "".join(f"<li>{md_inline(x)}</li>" for x in items) + "</ul>")
            continue
        if re.match(r"^\d+[.)]\s+", line):
            flush_para()
            items = []
            while i < len(lines) and re.match(r"^\s*\d+[.)]\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+[.)]\s+", "", lines[i]).strip()); i += 1
            body.append("<ol>" + "".join(f"<li>{md_inline(x)}</li>" for x in items) + "</ol>")
            continue
        if line.startswith("|"):
            flush_para()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            if rows:
                head = "".join(f"<th>{md_inline(c)}</th>" for c in rows[0])
                rest = "".join("<tr>" + "".join(f"<td>{md_inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
                body.append(f'<div class="table-wrap"><table><thead><tr>{head}</tr></thead><tbody>{rest}</tbody></table></div>')
            continue
        para.append(line)
        i += 1
    flush_para()
    return "\n".join(body), toc, faqs, first_img


def parse_post(path: Path) -> dict | None:
    text = path.read_text(encoding="utf-8-sig")
    meta: dict[str, str] = {}
    m = re.match(r"^\s*---\s*\n(.*?)\n---\s*\n?(.*)$", text, flags=re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip('"').strip("'")
        body = m.group(2)
    else:
        body = text
    if meta.get("공개", "예").strip() in ("아니오", "아니요", "no", "false", "비공개"):
        return None
    title = meta.get("제목", "").strip()
    if not title:
        h = re.search(r"^#\s+(.+)$", body, flags=re.M)
        title = h.group(1).strip() if h else ""
    if not title:
        print(f"[posts] 제목이 없어 건너뜀: {path.name}")
        return None
    # 홈페이지 칼럼 제목에 지역과 업종을 함께 표시한다.
    if "성남 수진역 한의원" not in title:
        title = re.sub(r"성남 수진역(?=에서|의 |[ ·,:|]|$)(?!\s*(?:바른준)?한의원|\s*\d+번)", "성남 수진역 한의원", title, count=1)
    slug = meta.get("주소", "").strip() or re.sub(r"^\d{4}-\d{2}-\d{2}-", "", path.stem)
    slug = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    if not slug:
        slug = "post-" + re.sub(r"\D", "", meta.get("작성일", TODAY))
    pub = meta.get("작성일", "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", pub):
        mdate = re.match(r"^(\d{4}-\d{2}-\d{2})", path.stem)
        pub = mdate.group(1) if mdate else TODAY
    mod = meta.get("수정일", "").strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", mod):
        mod = pub
    body_html, toc, faqs, first_img = md_to_html(body)
    desc = meta.get("요약", "").strip() or strip_tags(body_html)[:150]
    cat = meta.get("분류", "").strip()
    if cat not in CAT_NAMES:
        cat = guess_category(title, desc)
    return {
        "source": path, "slug": slug, "title": title, "desc": desc, "cat": cat,
        "pub": pub, "mod": mod, "body": body_html, "toc": toc, "faqs": faqs,
        "image": first_img,
    }


POST_CSS = """
:root{--green:#267a4a;--dark:#26382f;--mint:#eef8f2;--line:#e2eae4}
*{box-sizing:border-box}body{margin:0;font-family:"Pretendard","Noto Sans KR",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--dark);line-height:1.8;word-break:keep-all;background:#fff}
a{color:inherit;text-decoration:none}.wrap{width:min(900px,90%);margin:0 auto}
header{border-bottom:1px solid #eef2ef}.head{height:76px;display:flex;align-items:center;justify-content:space-between}.brand{font-weight:900;color:var(--green);font-size:19px}.nav{display:flex;gap:18px;font-size:12px;font-weight:800;color:#53665b}
.hero{padding:54px 0 46px;background:var(--mint)}.crumb{font-size:11px;color:#86948c;margin-bottom:18px}.label{font-size:10px;letter-spacing:1.2px;color:var(--green);font-weight:900}.hero h1{font-size:40px;line-height:1.28;letter-spacing:-1.6px;margin:10px 0 17px}.lead{font-size:16px;color:#596a61;max-width:780px;margin:0}
.article{padding:50px 0}.article h2{font-size:26px;line-height:1.4;letter-spacing:-1px;margin:46px 0 14px;padding-top:18px;border-top:1px solid var(--line)}.article h3{font-size:19px;margin:28px 0 8px;color:#2d5a41}.article p{font-size:16px;color:#4b5d53;margin:0 0 16px}.article ul,.article ol{margin:0 0 18px;padding-left:22px;color:#4b5d53;font-size:16px}.article li{margin:6px 0}.article strong{color:#24452f}.article a{color:var(--green);text-decoration:underline}
.article blockquote{margin:22px 0;padding:18px 22px;border-left:4px solid var(--green);background:#f1f8f4;color:#2c5a40;font-weight:700}
.article figure{margin:28px 0}.article figure img{width:100%;height:auto;border-radius:14px;display:block}.article figcaption{text-align:center;font-size:13px;color:#6c7a72;margin-top:8px}
.table-wrap{overflow-x:auto;margin:20px 0}.article table{width:100%;border-collapse:collapse;font-size:14px}.article th,.article td{border:1px solid var(--line);padding:10px 12px;text-align:left;vertical-align:top}.article th{background:#f3f8f5;color:#2d5a41}
.toc{margin:0 0 34px;padding:20px 24px;border:1px solid var(--line);border-radius:14px;background:#fafcfb}.toc strong{display:block;font-size:13px;margin-bottom:6px}.toc ol{margin:0;padding-left:20px;font-size:14px}.toc a{color:#3e6050;text-decoration:none}
.note{margin:28px 0;padding:22px;border:1px solid #e5e5da;border-radius:16px;background:#fbfaf6}.note p{font-size:14px;margin:0}
.faq{padding:50px 0;background:#fbfaf6}.faq h2{font-size:29px;margin:5px 0 22px}.faq details{background:#fff;border:1px solid var(--line);border-radius:13px;padding:15px 17px;margin:9px 0}.faq summary{font-size:15px;font-weight:900;cursor:pointer}.faq p{font-size:14px;color:#65756c;margin:9px 0 0}
.cta{padding:50px 0}.cta-box{text-align:center;padding:34px;border-radius:20px;background:#eef7f1}.cta-box h2{margin:0 0 8px;font-size:25px}.cta-box p{font-size:13px;color:#64736b}.buttons{display:flex;justify-content:center;gap:8px;flex-wrap:wrap;margin-top:18px}.btn{display:inline-flex;padding:10px 16px;border-radius:999px;border:1px solid #dce6df;background:#fff;font-size:12px;font-weight:900}.btn.primary{background:var(--green);border-color:var(--green);color:#fff}
footer{padding:42px 0 55px;background:#edf5f0;color:#64736b;font-size:11px;line-height:1.9}
@media(max-width:720px){.head{height:auto;padding:17px 0;display:block}.nav{margin-top:12px;overflow-x:auto;white-space:nowrap}.hero{padding:40px 0 36px}.hero h1{font-size:30px}.article{padding:38px 0}.article h2{font-size:22px}.lead{font-size:15px}}
"""

NAV = '<nav class="nav"><a href="index.html#clinic">진료분야</a><a href="topics.html">증상·목적별</a><a href="columns.html">건강정보</a><a href="naver-blog.html">네이버 블로그</a><a href="index.html#location">오시는 길</a></nav>'


def footer_html() -> str:
    return (f'<footer><div class="wrap">\n<strong>{CLINIC}</strong><br>\n{ADDRESS} · 수진역 2번 출구 인근<br>\n'
            f'대표전화 {PHONE}<br>\n{HOURS}<br><br>\n'
            '※ 이 글은 일반적인 건강정보 제공을 위한 내용이며 개인의 진단이나 치료를 대신하지 않습니다.\n</div></footer>')


ADHD_LINKS = '<div style="display:flex;flex-wrap:wrap;gap:10px;margin:14px 0"><a style="background:#164f41;color:white;padding:12px 16px;border-radius:12px" href="adhd.html">ADHD 보호자 간이 관찰표 →</a><a style="background:#f5e5bf;color:#193d33;padding:12px 16px;border-radius:12px" href="herbal-consult.html">비대면진료 상담 · 지역과 비용 →</a></div>'


def render_post(p: dict) -> str:
    url = f"{BASE}/column-{p['slug']}.html"
    image = (BASE + "/" + p["image"]) if p["image"] and not p["image"].startswith(("http", "/")) else (p["image"] or DEFAULT_IMAGE)
    page, label = cat_info(p["cat"])
    toc = ""
    if len(p["toc"]) >= 3:
        toc = '<nav class="toc"><strong>목차</strong><ol>' + "".join(f'<li><a href="#{hid}">{esc(t)}</a></li>' for hid, t in p["toc"]) + "</ol></nav>"
    faq = ""
    if p["faqs"]:
        items = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in p["faqs"])
        faq = f'<section class="faq"><div class="wrap"><div class="label">FAQ</div><h2>자주 묻는 질문</h2>{items}</div></section>'
    return f'''<!doctype html><html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(p['title'])} | 성남 수진역 {CLINIC}</title>
<meta name="description" content="{esc(p['desc'])}">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<meta name="generator" content="{GENERATOR}">
<meta name="barunjoon:source" content="posts/{esc(p['source'].name)}">
<meta name="barunjoon:category" content="{esc(p['cat'])}">
<meta property="article:published_time" content="{p['pub']}">
<meta property="article:modified_time" content="{p['mod']}">
<link rel="canonical" href="{url}"><link rel="icon" type="image/png" href="{BASE}/favicon.png">
<meta property="og:type" content="article"><meta property="og:locale" content="ko_KR"><meta property="og:site_name" content="{CLINIC}">
<meta property="og:title" content="{esc(p['title'])}"><meta property="og:description" content="{esc(p['desc'])}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{esc(image)}">
<style>{POST_CSS}</style>
</head><body>
<header><div class="wrap head"><a class="brand" href="index.html">{CLINIC}</a>{NAV}</div></header>
<section class="hero"><div class="wrap"><div class="crumb"><a href="index.html">홈</a> › <a href="columns.html">건강정보</a> › {esc(p['cat'])}</div><div class="label">BARUNJOON HEALTH COLUMN</div><h1>{esc(p['title'])}</h1><p class="lead">{esc(p['desc'])}</p>{ADHD_LINKS if p['cat'] == 'ADHD' else ''}</div></section>
<main><section class="article"><div class="wrap">{toc}
{p['body']}
</div></section>
{faq}
<section class="cta"><div class="wrap"><div class="cta-box"><h2>현재 상태를 편하게 상담해 보세요</h2><p>수진역 2번 출구 인근 {CLINIC}입니다.</p><div class="buttons"><a class="btn primary" href="{TEL}">전화 문의 {PHONE}</a><a class="btn" href="{esc(page)}">{esc(label)} 보기</a><a class="btn" href="{NAVER_MAP}" target="_blank" rel="noopener">오시는 길</a></div></div></div></section>
</main>
{footer_html()}
</body></html>
'''


def build_posts() -> None:
    wanted: set[str] = set()
    if POSTS.exists():
        for path in sorted(POSTS.glob("*.md")):
            if path.name.startswith("_") or path.name.upper().startswith("README"):
                continue
            p = parse_post(path)
            if not p:
                continue
            out = ROOT / f"column-{p['slug']}.html"
            if out.exists():
                old = out.read_text(encoding="utf-8")
                if GENERATOR not in old:
                    print(f"[posts] {out.name} 은 이미 다른 방식으로 만든 글이라 덮어쓰지 않습니다. '주소'를 바꿔 주세요.")
                    continue
                src = get_meta(old, "name", "barunjoon:source")
                if src and src != f"posts/{path.name}":
                    print(f"[posts] 주소 '{p['slug']}' 가 {src} 와 겹칩니다. '주소'를 바꿔 주세요.")
                    continue
            wanted.add(out.name)
            new = render_post(p)
            # 이전 실행에서 보강한 영역은 다음 단계에서 다시 넣는다
            if not out.exists() or strip_enrichment(out.read_text(encoding="utf-8")) != strip_enrichment(new):
                out.write_text(new, encoding="utf-8")
                print(f"[posts] {path.name} → {out.name}")
    # 원본 글(md)이 지워졌으면 만들어 둔 페이지도 지운다
    for out in ROOT.glob("column-*.html"):
        doc = out.read_text(encoding="utf-8")
        if GENERATOR in doc and out.name not in wanted:
            src = get_meta(doc, "name", "barunjoon:source")
            if src and not (ROOT / src).exists():
                out.unlink()
                print(f"[posts] 원본이 없어 삭제: {out.name}")


def strip_enrichment(doc: str) -> str:
    for s, e in ((BYLINE_START, BYLINE_END), (MORE_START, MORE_END), (STYLE_START, STYLE_END), (SCHEMA_START, SCHEMA_END)):
        doc = re.sub(re.escape(s) + r".*?" + re.escape(e), "", doc, flags=re.S)
    return re.sub(r"\n\s*\n", "\n", doc)


# ---------------------------------------------------------------- 보강

ENRICH_CSS = f"""{STYLE_START}<style>
.bj-byline{{display:flex;flex-wrap:wrap;gap:6px 16px;margin:18px 0 0;font-size:13px;color:#5d6e65}}
.bj-byline b{{color:#267a4a}}.bj-byline a{{text-decoration:underline}}
.bj-more{{padding:46px 0 44px}}.bj-more .bj-wrap{{width:min(900px,90%);margin:0 auto}}
.bj-more h2{{font-size:23px;margin:0 0 14px;letter-spacing:-.6px}}
.bj-more-list{{display:grid;grid-template-columns:1fr 1fr;gap:12px}}
.bj-more-card{{display:block;padding:18px 20px;border:1px solid #e2eae4;border-radius:14px;background:#fff}}
.bj-more-card small{{color:#267a4a;font-size:11px;font-weight:900}}.bj-more-card strong{{display:block;font-size:15px;line-height:1.5;margin-top:4px;color:#2d3d34}}
.bj-links{{display:flex;flex-wrap:wrap;gap:8px;margin-top:16px}}.bj-links a{{padding:8px 13px;border:1px solid #dfe7e1;border-radius:999px;font-size:12px;font-weight:900;color:#42624f;background:#fff}}
.bj-clinic{{margin-top:30px;padding:24px 26px;border-radius:16px;background:#edf7f1;font-size:14px;line-height:1.9;color:#4f6157}}
.bj-clinic strong{{font-size:17px;color:#2d3d34}}.bj-clinic a.bj-call{{display:inline-block;margin-top:10px;margin-right:6px;padding:9px 15px;border-radius:999px;background:#267a4a;color:#fff;font-size:12px;font-weight:900}}
.bj-clinic a.bj-map{{display:inline-block;margin-top:10px;padding:9px 15px;border-radius:999px;background:#fff;border:1px solid #d8e4dc;font-size:12px;font-weight:900}}
@media(max-width:720px){{.bj-more-list{{grid-template-columns:1fr}}}}
</style>{STYLE_END}"""


def column_info(path: Path) -> dict:
    doc = path.read_text(encoding="utf-8")
    plain = strip_enrichment(doc)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", plain, flags=re.S)
    title = strip_tags(h1.group(1)) if h1 else ""
    if not title:
        t = re.search(r"<title>(.*?)</title>", plain, flags=re.S)
        title = strip_tags(t.group(1)).split(" | ")[0] if t else path.stem
    desc = get_meta(plain, "name", "description")
    cat = get_meta(plain, "name", "barunjoon:category")
    if cat not in CAT_NAMES:
        cat = guess_category(title, desc)
    pub = get_meta(plain, "property", "article:published_time")[:10] or git_first_date(path) or TODAY
    mod = get_meta(plain, "property", "article:modified_time")[:10] or pub
    image = get_meta(plain, "property", "og:image") or DEFAULT_IMAGE
    faqs = []
    for q, a in re.findall(r"<details[^>]*>\s*<summary>(.*?)</summary>(.*?)</details>", plain, flags=re.S):
        q, a = strip_tags(q), strip_tags(a)
        if q and a:
            faqs.append((q, a))
    return {"path": path, "file": path.name, "title": title, "desc": desc, "cat": cat,
            "pub": pub, "mod": mod, "image": image, "faqs": faqs}


def schema_block(c: dict) -> str:
    url = f"{BASE}/{c['file']}"
    graph: list[dict] = [
        {
            "@type": "Article",
            "@id": url + "#article",
            "headline": c["title"][:110],
            "description": c["desc"],
            "url": url,
            "mainEntityOfPage": url,
            "inLanguage": "ko-KR",
            "datePublished": c["pub"],
            "dateModified": c["mod"],
            "image": c["image"],
            "articleSection": c["cat"],
            "author": {"@type": "Person", "@id": f"{BASE}/#doctor", "name": DOCTOR, "jobTitle": f"{DOCTOR_TITLE} · 한의사", "url": f"{BASE}/#doctor"},
            "publisher": {"@type": "MedicalClinic", "@id": f"{BASE}/#clinic", "name": CLINIC, "url": f"{BASE}/", "telephone": PHONE},
            "isPartOf": {"@id": f"{BASE}/#website"},
        },
        {
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "홈", "item": f"{BASE}/"},
                {"@type": "ListItem", "position": 2, "name": "건강정보", "item": f"{BASE}/columns.html"},
                {"@type": "ListItem", "position": 3, "name": c["title"], "item": url},
            ],
        },
    ]
    if c["faqs"]:
        graph.append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in c["faqs"]]})
    data = {"@context": "https://schema.org", "@graph": graph}
    return f'{SCHEMA_START}<script type="application/ld+json">{json.dumps(data, ensure_ascii=False, separators=(",", ":"))}</script>{SCHEMA_END}'


def byline_block(c: dict) -> str:
    mod = f'<span>수정일 <time datetime="{c["mod"]}">{dot_date(c["mod"])}</time></span>' if c["mod"] != c["pub"] else ""
    return (f'{BYLINE_START}<div class="bj-byline"><span><b>작성</b> <a href="index.html#doctor">{CLINIC} {DOCTOR} {DOCTOR_TITLE}</a>(한의사)</span>'
            f'<span>작성일 <time datetime="{c["pub"]}">{dot_date(c["pub"])}</time></span>{mod}'
            f'<span>분류 <a href="columns.html?cat={esc(c["cat"])}">{esc(c["cat"])}</a></span></div>{BYLINE_END}')


def more_block(c: dict, all_cols: list[dict]) -> str:
    same = [x for x in all_cols if x["cat"] == c["cat"] and x["file"] != c["file"]]
    others = [x for x in all_cols if x["cat"] != c["cat"] and x["file"] != c["file"]]
    picks = (same + others)[:4]
    cards = "".join(f'<a class="bj-more-card" href="{esc(x["file"])}"><small>{esc(x["cat"])}</small><strong>{esc(x["title"])}</strong></a>' for x in picks)
    page, label = cat_info(c["cat"])
    return (f'{MORE_START}<section class="bj-more"><div class="bj-wrap"><h2>함께 읽으면 좋은 건강정보</h2>'
            f'<div class="bj-more-list">{cards}</div>'
            f'<div class="bj-links"><a href="{esc(page)}">{esc(label)} →</a><a href="topics.html">증상·목적별 진료정보 →</a><a href="columns.html">건강정보 전체 보기 →</a></div>'
            f'<div class="bj-clinic"><strong>{CLINIC}</strong><br>{ADDRESS} · 수진역 2번 출구 인근<br>{HOURS}<br>'
            f'<a class="bj-call" href="{TEL}">전화 문의 {PHONE}</a><a class="bj-map" href="{NAVER_MAP}" target="_blank" rel="noopener">네이버지도 길찾기</a></div>'
            f'</div></section>{MORE_END}')


def insert_after_lead(doc: str, block: str) -> str:
    m = re.search(r'<p class="lead">.*?</p>', doc, flags=re.S)
    if m:
        return doc[:m.end()] + block + doc[m.end():]
    m = re.search(r"<h1[^>]*>.*?</h1>", doc, flags=re.S)
    if m:
        return doc[:m.end()] + block + doc[m.end():]
    return doc


def enrich_column(c: dict, all_cols: list[dict]) -> None:
    path = c["path"]
    doc = path.read_text(encoding="utf-8")
    original = doc
    # 예전 방식의 Article 구조화 데이터는 새 것으로 바꾼다
    doc = re.sub(r'<script type="application/ld\+json">(?:(?!</script>).)*"@type"\s*:\s*"Article"(?:(?!</script>).)*</script>', "", doc, flags=re.S)
    doc = set_meta(doc, "name", "barunjoon:category", c["cat"])
    doc = set_meta(doc, "property", "article:published_time", c["pub"])
    doc = set_meta(doc, "property", "article:modified_time", c["mod"])
    if 'name="robots"' not in doc:
        doc = doc.replace("</head>", '<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">\n</head>', 1)
    for start, end, block, where in (
        (STYLE_START, STYLE_END, ENRICH_CSS, "head"),
        (SCHEMA_START, SCHEMA_END, schema_block(c), "head"),
        (BYLINE_START, BYLINE_END, byline_block(c), "lead"),
        (MORE_START, MORE_END, more_block(c, all_cols), "foot"),
    ):
        doc, done = replace_block(doc, start, end, block)
        if done:
            continue
        if where == "head":
            doc = doc.replace("</head>", block + "\n</head>", 1)
        elif where == "lead":
            doc = insert_after_lead(doc, block)
        else:
            doc = doc.replace("<footer", block + "\n<footer", 1) if "<footer" in doc else doc.replace("</body>", block + "\n</body>", 1)
    # 메뉴 이름 통일: 건강칼럼 → 건강정보
    doc = doc.replace('<a href="columns.html">건강칼럼</a>', '<a href="columns.html">건강정보</a>')
    if doc != original:
        path.write_text(doc, encoding="utf-8")


# ---------------------------------------------------------------- 목록·홈

def card(c: dict) -> str:
    return (f'<a class="card" href="{esc(c["file"])}" data-cat="{esc(c["cat"])}"><div class="label">{esc(c["cat"])} · '
            f'<time datetime="{c["pub"]}">{dot_date(c["pub"])}</time></div><h2>{esc(c["title"])}</h2><p>{esc(c["desc"])}</p><span>읽어보기 →</span></a>')


def build_hub(cols: list[dict]) -> None:
    counts = {n: sum(1 for c in cols if c["cat"] == n) for n in CAT_NAMES}
    tabs = f'<button class="tab on" data-cat="">전체 <em>{len(cols)}</em></button>' + "".join(
        f'<button class="tab" data-cat="{esc(n)}">{esc(n)} <em>{counts[n]}</em></button>' for n in CAT_NAMES if counts[n])
    items = [{"@type": "ListItem", "position": i, "url": f"{BASE}/{c['file']}", "name": c["title"]} for i, c in enumerate(cols, 1)]
    schema = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": f"{CLINIC} 건강정보", "url": f"{BASE}/columns.html", "inLanguage": "ko-KR",
        "description": "성남 수진역 바른준한의원 조형준 대표원장이 진료실에서 자주 받는 질문을 정리한 건강정보 글 모음입니다.",
        "publisher": {"@id": f"{BASE}/#clinic"}, "isPartOf": {"@id": f"{BASE}/#website"},
        "mainEntity": {"@type": "ItemList", "itemListElement": items},
    }
    page = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>건강정보 | 성남 수진역 {CLINIC}</title>
<meta name="description" content="통증·교통사고 후유증·비염·소화기·소아·여성건강·피로와 보약 등 성남 수진역 {CLINIC}이 진료실에서 자주 받는 질문을 정리한 건강정보입니다.">
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<link rel="icon" type="image/png" href="{BASE}/favicon.png">
<link rel="canonical" href="{BASE}/columns.html">
<meta property="og:type" content="website"><meta property="og:locale" content="ko_KR"><meta property="og:site_name" content="{CLINIC}"><meta property="og:title" content="건강정보 | 성남 수진역 {CLINIC}"><meta property="og:description" content="{CLINIC}이 진료실에서 자주 받는 건강 질문을 알기 쉽게 정리한 공식 건강정보 페이지입니다."><meta property="og:url" content="{BASE}/columns.html"><meta property="og:image" content="{BASE}/naver-thumb.png">
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False, separators=(",", ":"))}</script>
<style>
:root{{--green:#267a4a;--dark:#26382f;--mint:#eef8f2;--line:#e2eae4}}
*{{box-sizing:border-box}}body{{margin:0;font-family:"Pretendard","Noto Sans KR",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--dark);line-height:1.8;word-break:keep-all;background:#fff}}
a{{color:inherit;text-decoration:none}}.wrap{{width:min(960px,90%);margin:0 auto}}
header{{border-bottom:1px solid #eef2ef}}.head{{height:76px;display:flex;align-items:center;justify-content:space-between}}.brand{{font-weight:900;color:var(--green);font-size:19px}}.nav{{display:flex;gap:18px;font-size:12px;font-weight:800;color:#53665b}}
.hero{{padding:54px 0 40px;background:var(--mint)}}.label{{font-size:10px;letter-spacing:1px;color:var(--green);font-weight:900}}.hero h1{{font-size:42px;line-height:1.25;letter-spacing:-1.8px;margin:10px 0 14px}}.lead{{font-size:16px;color:#596a61;max-width:780px;margin:0}}.meta{{margin-top:14px;font-size:13px;color:#5d6e65}}.meta b{{color:var(--green)}}
.tabs{{display:flex;flex-wrap:wrap;gap:8px;padding:28px 0 0}}.tab{{font:inherit;cursor:pointer;padding:8px 14px;border:1px solid #dce6df;border-radius:999px;background:#fff;font-size:13px;font-weight:800;color:#4d6457}}.tab em{{font-style:normal;color:#8a988f;font-weight:700;margin-left:2px}}.tab.on{{background:var(--green);border-color:var(--green);color:#fff}}.tab.on em{{color:#d9efe2}}
.cards{{display:grid;grid-template-columns:1fr 1fr;gap:15px;padding:24px 0 30px}}.card{{display:block;padding:24px;border:1px solid var(--line);border-radius:16px;background:#fff;transition:.15s ease}}.card:hover{{transform:translateY(-2px);box-shadow:0 10px 26px rgba(39,93,61,.07)}}.card .label time{{color:#89958e;font-weight:700;letter-spacing:0}}.card h2{{font-size:19px;line-height:1.45;margin:8px 0 10px}}.card p{{font-size:13px;color:#6c7a72;margin:0;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}}.card span{{display:inline-block;margin-top:12px;color:var(--green);font-weight:900;font-size:12px}}.card.hide{{display:none}}
.guide{{margin:10px 0 50px;padding:26px;border-radius:18px;background:#fbfaf6;border:1px solid #ece9dd}}.guide h2{{margin:0 0 6px;font-size:21px}}.guide p{{margin:0 0 14px;font-size:14px;color:#64736b}}
.cta{{padding:0 0 50px}}.cta-box{{text-align:center;padding:34px;border-radius:20px;background:#eef7f1}}.cta-box h2{{margin:0 0 8px;font-size:25px}}.cta-box p{{font-size:13px;color:#64736b}}.buttons{{display:flex;justify-content:center;gap:8px;flex-wrap:wrap;margin-top:18px}}.btn{{display:inline-flex;padding:10px 16px;border-radius:999px;border:1px solid #dce6df;background:#fff;font-size:12px;font-weight:900}}.btn.primary{{background:var(--green);border-color:var(--green);color:#fff}}
footer{{padding:42px 0 55px;background:#edf5f0;color:#64736b;font-size:11px;line-height:1.9}}
@media(max-width:720px){{.head{{height:auto;padding:17px 0;display:block}}.nav{{margin-top:12px;overflow-x:auto;white-space:nowrap}}.hero{{padding:40px 0 32px}}.hero h1{{font-size:34px}}.lead{{font-size:15px}}.cards{{grid-template-columns:1fr}}.tabs{{flex-wrap:nowrap;overflow-x:auto;padding-bottom:4px}}.tab{{white-space:nowrap}}}}
</style>
</head><body>
<header><div class="wrap head">
<a class="brand" href="index.html">{CLINIC}</a>
{NAV}
</div></header>

<section class="hero"><div class="wrap"><div class="label">HEALTH INFORMATION</div><h1>{CLINIC} 건강정보</h1><p class="lead">진료실에서 자주 받는 질문을 중심으로 증상을 이해하는 데 도움이 되는 내용을 정리했습니다. {CLINIC}은 성남시 중원구 수진역 2번 출구 인근에 있습니다.</p><p class="meta">글 <b>{len(cols)}</b>개 · 작성 {DOCTOR} {DOCTOR_TITLE}(한의사)</p></div></section>
<div class="wrap"><div class="tabs" role="tablist">{tabs}</div><div id="adhd-tools" hidden>{ADHD_LINKS}</div></div>
<div class="wrap"><div class="cards">{"".join(card(c) for c in cols)}</div></div>
<div class="wrap"><div class="guide"><h2>증상별로 찾아보기</h2><p>허리·목·손목 통증, 비염, 소화불량, 불면, 산후회복처럼 증상과 목적별로 정리한 진료정보도 함께 확인해 보세요.</p><a class="btn primary" href="topics.html">증상·목적별 진료정보 →</a></div></div>
<section class="cta"><div class="wrap"><div class="cta-box"><div class="label">OFFICIAL NAVER BLOG</div><h2>네이버 블로그 글도 함께 보세요</h2><p>{CLINIC} 공식 네이버 블로그의 최신 글을 홈페이지에서 한 번에 확인할 수 있습니다.</p><div class="buttons"><a class="btn primary" href="naver-blog.html">최신 블로그 글 보기 →</a><a class="btn" href="{BLOG}" target="_blank" rel="noopener">네이버 블로그 바로가기 →</a></div></div></div></section>
{footer_html()}
<script>
(function(){{
  var tabs=document.querySelectorAll('.tab'),cards=document.querySelectorAll('.cards .card');
  function show(cat){{
    document.getElementById('adhd-tools').hidden=cat!=='ADHD';
    tabs.forEach(function(t){{t.classList.toggle('on',t.getAttribute('data-cat')===cat)}});
    cards.forEach(function(c){{c.classList.toggle('hide',!!cat&&c.getAttribute('data-cat')!==cat)}});
  }}
  tabs.forEach(function(t){{t.addEventListener('click',function(){{
    var cat=t.getAttribute('data-cat');show(cat);
    try{{history.replaceState(null,'',cat?'?cat='+encodeURIComponent(cat):location.pathname)}}catch(e){{}}
  }})}});
  try{{var q=new URLSearchParams(location.search).get('cat');if(q&&document.querySelector('.tab[data-cat="'+q+'"]'))show(q)}}catch(e){{}}
}})();
</script>
</body></html>
'''
    (ROOT / "columns.html").write_text(page, encoding="utf-8")


def patch_homepage(cols: list[dict]) -> None:
    path = ROOT / "index.html"
    doc = path.read_text(encoding="utf-8")
    latest = cols[:6]
    cards = "".join(
        f'<a class="col-home-card" href="{esc(c["file"])}"><span>{esc(c["cat"])} · {dot_date(c["pub"])}</span><b>{esc(c["title"])}</b><p>{esc(c["desc"])}</p></a>'
        for c in latest)
    section = (f'{HOME_START}<section class="section soft" id="health-info"><div class="container">'
               '<div class="section-label">HEALTH INFORMATION</div>'
               f'<h2 class="section-title">{CLINIC} 건강정보</h2>'
               f'<p class="section-desc">{DOCTOR} {DOCTOR_TITLE}이 진료실에서 자주 받는 질문을 정리했습니다. 증상과 분야별로 모아 보실 수 있습니다.</p>'
               f'<div class="col-home-grid">{cards}</div>'
               '<div class="col-home-actions"><a class="btn primary" href="columns.html">건강정보 전체 보기 →</a><a class="btn" href="topics.html">증상·목적별 진료정보 →</a></div>'
               f'</div></section>{HOME_END}')
    doc, done = replace_block(doc, HOME_START, HOME_END, section)
    if not done:
        old = re.search(r'<section class="section soft">\s*<div class="health-box">.*?</section>', doc, flags=re.S)
        if old:
            doc = doc[:old.start()] + section + doc[old.end():]
        elif "<!-- NAVER_BLOG_SYNC_START -->" in doc:
            doc = doc.replace("<!-- NAVER_BLOG_SYNC_START -->", section + "\n<!-- NAVER_BLOG_SYNC_START -->", 1)
        else:
            doc = doc.replace("</main>", section + "\n</main>", 1)
    css = f'''{HOME_CSS_START}
.col-home-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:13px;margin-top:24px}}
.col-home-card{{display:block;padding:20px;border:1px solid #e1e9e3;border-radius:15px;background:#fff;transition:.18s ease}}
.col-home-card:hover{{transform:translateY(-2px);box-shadow:0 10px 26px rgba(39,93,61,.07)}}
.col-home-card span{{display:block;font-size:10px;color:#267a4a;font-weight:900}}
.col-home-card b{{display:block;margin:7px 0 6px;font-size:16px;line-height:1.45;color:#34443b}}
.col-home-card p{{margin:0;font-size:12px;line-height:1.7;color:#6d7b73;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.col-home-actions{{display:flex;gap:8px;flex-wrap:wrap;margin-top:18px}}
@media(max-width:900px){{.col-home-grid{{grid-template-columns:1fr 1fr}}}}
@media(max-width:520px){{.col-home-grid{{grid-template-columns:1fr}}.col-home-card p{{display:none}}.col-home-card:nth-child(n+5){{display:none}}}}
{HOME_CSS_END}'''
    doc, done = replace_block(doc, HOME_CSS_START, HOME_CSS_END, css)
    if not done:
        doc = doc.replace("footer{", css + "\nfooter{", 1)
    nav_end = doc.find("</nav>")
    if nav_end != -1 and 'href="columns.html"' not in doc[:nav_end]:
        doc = doc.replace('      <a href="index.html#information">진료안내</a>',
                          '      <a href="columns.html">건강정보</a>\n      <a href="index.html#information">진료안내</a>', 1)
    path.write_text(doc, encoding="utf-8")


def patch_llms(cols: list[dict]) -> None:
    path = ROOT / "llms.txt"
    text = path.read_text(encoding="utf-8") if path.exists() else f"# {CLINIC}\n"
    lines = [LLMS_START, f"## 홈페이지 건강정보 글 (작성: {DOCTOR} {DOCTOR_TITLE})", f"- [건강정보 전체 목록]({BASE}/columns.html)"]
    for c in cols:
        lines.append(f'- [{c["title"]}]({BASE}/{c["file"]}) — {c["cat"]}, {c["pub"]}')
    lines.append(LLMS_END)
    block = "\n".join(lines)
    text, done = replace_block(text, LLMS_START, LLMS_END, block)
    if not done:
        text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8")


def main() -> None:
    from adhd_series import publish_due
    publish_due(POSTS)
    build_posts()
    cols = [column_info(p) for p in sorted(ROOT.glob("column-*.html"))]
    cols.sort(key=lambda c: (c["pub"], c["file"]), reverse=True)
    for c in cols:
        enrich_column(c, cols)
    build_hub(cols)
    patch_homepage(cols)
    patch_llms(cols)
    print(f"건강정보 글 {len(cols)}개 정리 완료")


if __name__ == "__main__":
    main()
