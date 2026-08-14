#!/usr/bin/env python3
"""
webdocs/refresh_index.py

상위 폴더(Claude_code/)를 재귀 스캔해 *.html 파일을 webdocs/ 로 복사하고
주제별로 분류한 index.html을 재생성한다.

새 파일 분류 규칙을 바꾸려면 classify() 함수만 고치면 된다.
어떤 규칙에도 안 걸리는 새 문서는 자동으로 "미분류"에 들어가므로
나중에 여기 와서 classify()에 규칙을 추가해주면 된다.

사용법:
    python3 refresh_index.py
"""
import os
import re
import shutil
import unicodedata
import html as html_lib
from datetime import datetime


def nfc(s):
    """macOS 파일시스템은 한글을 NFD(분해형)로 저장하므로, 하드코딩한
    NFC 문자열과 비교 전에 둘 다 NFC로 정규화해야 매칭된다."""
    return unicodedata.normalize("NFC", s)

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOURCE_DIR = os.path.dirname(SCRIPT_DIR)  # webdocs/의 부모 = Claude_code/
WEBDOCS_DIR = SCRIPT_DIR

EXCLUDE_DIR_NAMES = {
    "webdocs", ".git", ".venv", "venv", "node_modules",
    "__pycache__", "site-packages", ".DS_Store",
}

# 완전히 목록에서 빼는 파일 (테스트 파일 등)
EXCLUDE_FILES = {"hello.html"}

CATEGORY_ORDER = [
    "정형외과 강의",
    "보건소 관련",
    "건강 상담",
    "여행",
    "투자·기술 분석 — 기술의 흐름에 올라타자",
    "미분류",
]

SUBGROUP_ORDER = {
    "투자·기술 분석 — 기술의 흐름에 올라타자": ["유튜브 다이제스트", "개별 리서치"],
}

_TRAVEL_FILES = {
    "chungju-trip-plan.html",
    "chungjuho_offgrid_car_camping.html",
    "seoul-offgrid-car-camping.html",
    "충주_노지캠핑_추천.html",
}

_RESEARCH_FILES = {
    "zoox_robotaxi_deep_dive.html",
    "데이터센터-OSC-공법-현황과-핵심기업.html",
    "tesla-fsd-nhtsa-robotaxi-report.html",
    "GM_뷰익_한국진출_현황조사_20260806.html",
}


def classify(rel_path):
    """rel_path -> (category, subgroup) 또는 완전 제외면 None. subgroup 없으면 None."""
    rp = nfc(rel_path)
    if rp in EXCLUDE_FILES:
        return None
    if rp.startswith(nfc("260704_대한정형외상학회_상지골절심포지엄/")):
        return ("정형외과 강의", None)
    if rp.startswith("260714/"):
        return ("보건소 관련", None)
    if rp.startswith("260630/"):
        return ("건강 상담", None)
    if rp in _TRAVEL_FILES:
        return ("여행", None)
    if rp.startswith("kpunch-digests/"):
        return ("투자·기술 분석 — 기술의 흐름에 올라타자", "유튜브 다이제스트")
    if rp.startswith("youtube-") and os.path.dirname(rp) == "":
        return ("투자·기술 분석 — 기술의 흐름에 올라타자", "유튜브 다이제스트")
    if rp in _RESEARCH_FILES:
        return ("투자·기술 분석 — 기술의 흐름에 올라타자", "개별 리서치")
    return ("미분류", None)


def should_skip_dir(dirname):
    if dirname.startswith("."):
        return True
    if dirname in EXCLUDE_DIR_NAMES:
        return True
    return False


def find_html_files(source_dir):
    results = []
    for root, dirs, files in os.walk(source_dir):
        dirs[:] = [d for d in dirs if not should_skip_dir(d)]
        for f in files:
            if f.lower().endswith((".html", ".htm")):
                full_path = os.path.join(root, f)
                rel_path = os.path.relpath(full_path, source_dir)
                # macOS(APFS)는 os.walk가 한글 파일명을 NFD(분해형)로 반환할 때가
                # 있다. dst 경로/href/타이틀에 그대로 쓰면, git이 커밋 시
                # core.precomposeunicode로 "파일명"만 NFC로 바꾸고 index.html
                # 안의 href 텍스트는 NFD로 남아 링크가 깨진다. 여기서 한 번에
                # NFC로 고정해 이후 모든 단계(classify/copy/href)가 일관되게 만든다.
                results.append(nfc(rel_path))
    return sorted(results)


def extract_title(full_path, rel_path):
    try:
        with open(full_path, "r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(20000)
        m = re.search(r"<title[^>]*>(.*?)</title>", head, re.IGNORECASE | re.DOTALL)
        if m:
            title = re.sub(r"\s+", " ", m.group(1)).strip()
            if title:
                return html_lib.unescape(title)
    except OSError:
        pass
    stem = os.path.splitext(os.path.basename(rel_path))[0]
    stem = re.sub(r"[_-]+", " ", stem).strip()
    return stem or rel_path


def copy_files(rel_paths):
    entries = []
    for rel_path in rel_paths:
        classification = classify(rel_path)
        if classification is None:
            continue  # 목록에서 제외 (webdocs로 복사도 안 함)
        category, subgroup = classification

        src = os.path.join(SOURCE_DIR, rel_path)
        dst = os.path.join(WEBDOCS_DIR, rel_path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        mtime = datetime.fromtimestamp(os.path.getmtime(src)).strftime("%Y-%m-%d")
        title = extract_title(src, rel_path)
        entries.append({
            "rel_path": rel_path,
            "title": title,
            "mtime": mtime,
            "category": category,
            "subgroup": subgroup,
        })
    return entries


def group_entries(entries):
    """{category: {subgroup_or_None: [entries...]}}"""
    groups = {}
    for e in entries:
        cat_bucket = groups.setdefault(e["category"], {})
        cat_bucket.setdefault(e["subgroup"], []).append(e)
    for cat_bucket in groups.values():
        for sub_list in cat_bucket.values():
            sub_list.sort(key=lambda e: e["mtime"], reverse=True)
    return groups


def esc(s):
    return html_lib.escape(s, quote=True)


def render_doclist(entries):
    rows = []
    for e in entries:
        rows.append(f'''          <li class="doc">
            <a href="{esc(e['rel_path'])}">{esc(e['title'])}</a>
            <span class="meta">{esc(e['mtime'])} · {esc(e['rel_path'])}</span>
          </li>''')
    return f'''        <ul class="doclist">
{chr(10).join(rows)}
        </ul>'''


def build_index_html(groups, generated_at, total):
    sections = []
    for category in CATEGORY_ORDER:
        if category not in groups:
            continue
        cat_bucket = groups[category]
        subgroup_keys = list(cat_bucket.keys())

        if subgroup_keys == [None]:
            body = render_doclist(cat_bucket[None])
        else:
            ordered = SUBGROUP_ORDER.get(category, [k for k in subgroup_keys if k])
            parts = []
            for sub in ordered:
                if sub in cat_bucket:
                    parts.append(f'        <h3>{esc(sub)}</h3>\n' + render_doclist(cat_bucket[sub]))
            for sub in subgroup_keys:
                if sub is not None and sub not in ordered:
                    parts.append(f'        <h3>{esc(sub)}</h3>\n' + render_doclist(cat_bucket[sub]))
                elif sub is None:
                    parts.append(render_doclist(cat_bucket[None]))
            body = "\n".join(parts)

        sections.append(f'''      <section class="card">
        <h2>{esc(category)}</h2>
{body}
      </section>''')

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>문서 인덱스</title>
<style>
:root{{
  --bg:#f5f7f9; --card:#fff; --text:#1a1d21; --muted:#5c6570;
  --line:#e2e7ec; --accent:#0f6e5c; --accent-soft:#e6f2ef;
}}
@media (prefers-color-scheme: dark){{
  :root{{
    --bg:#131619; --card:#1b1f23; --text:#e8eaed; --muted:#a3acb6;
    --line:#2b3137; --accent:#4fbfa5; --accent-soft:#16302b;
  }}
}}
*{{ box-sizing:border-box; }}
body{{
  margin:0; padding:32px 16px 64px; background:var(--bg); color:var(--text);
  font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Pretendard","Malgun Gothic",sans-serif;
  line-height:1.72; -webkit-text-size-adjust:100%; word-break:keep-all;
}}
.wrap{{ max-width:1000px; margin:0 auto; }}
header{{ margin-bottom:28px; }}
h1{{ font-size:28px; margin:0 0 6px; letter-spacing:-.01em; }}
.sub{{ color:var(--muted); font-size:14px; }}
.card{{
  background:var(--card); border:1px solid var(--line); border-radius:14px;
  padding:22px 24px; margin-bottom:18px;
}}
.card h2{{ font-size:17px; margin:0 0 12px; color:var(--accent); letter-spacing:-.01em; }}
.card h3{{ font-size:13.5px; color:var(--muted); margin:16px 0 8px; text-transform:none; }}
.card h3:first-of-type{{ margin-top:2px; }}
.doclist{{ list-style:none; margin:0 0 4px; padding:0; }}
.doc{{ padding:10px 0; border-top:1px solid var(--line); }}
.doc:first-child{{ border-top:none; padding-top:0; }}
.doc a{{ color:var(--text); text-decoration:none; font-size:15.5px; display:block; }}
.doc a:hover{{ color:var(--accent); text-decoration:underline; }}
.meta{{ display:block; color:var(--muted); font-size:12.5px; margin-top:2px; }}
footer{{ color:var(--muted); font-size:12.5px; margin-top:32px; text-align:center; }}

@media (max-width:820px){{
  h1{{ font-size:24px; }}
}}
@media (max-width:600px){{
  body{{ padding:20px 12px 48px; }}
  h1{{ font-size:21px; }}
  .card{{ padding:16px; }}
}}
@media print{{
  body{{ background:#fff; padding:0; }}
  .card{{ break-inside:avoid; }}
}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>문서 인덱스</h1>
    <div class="sub">총 {total}개 문서 · {esc(generated_at)} 갱신</div>
  </header>
{chr(10).join(sections)}
  <footer>refresh_index.py로 자동 생성됨</footer>
</div>
</body>
</html>
"""


def main():
    rel_paths = find_html_files(SOURCE_DIR)
    entries = copy_files(rel_paths)
    groups = group_entries(entries)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    index_html = build_index_html(groups, generated_at, len(entries))

    index_path = os.path.join(WEBDOCS_DIR, "index.html")
    with open(index_path, "w", encoding="utf-8") as fh:
        fh.write(index_html)

    print(f"{len(entries)}개 파일 복사 완료 (제외 {len(rel_paths) - len(entries)}개), index.html 생성됨: {index_path}")
    if "미분류" in groups:
        n = sum(len(v) for v in groups["미분류"].values())
        print(f"주의: {n}개 파일이 '미분류'로 들어감 — classify()에 규칙 추가 필요")


if __name__ == "__main__":
    main()
