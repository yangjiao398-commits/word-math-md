"""FastAPI web service for MathDoc Converter (default port 3010)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from word_math_md import __version__
from word_math_md.core.cleaner import preprocess_docx
from word_math_md.gaokao_docx_convert import (
    convert_docx_like_gaokao,
    parse_markdown_like_gaokao,
)
from word_math_md.inspect import inspect_docx
from word_math_md.ole_to_latex import convert_ole_docx, format_formula_list
from word_math_md.batch_import import import_docx_pipeline, is_parsed_edition_docx
from word_math_md.exam_bank import (
    PAPER_EXAM_TYPES,
    PAPER_GAOKAO_PAPERS,
    PAPER_PROVINCES,
    PAPER_SEMESTERS,
    exam_bank_configured,
    find_papers_by_paper_filename,
    find_papers_by_source_filename,
    get_answer_sheet,
    get_deepseek_animation,
    get_paper_questions,
    get_questions_by_ids,
    import_markdown_file,
    list_animations_for_codes,
    list_animations_for_question,
    list_answer_sheets,
    list_deepseek_animation_lessons,
    list_knowledge_points,
    delete_paper,
    get_variant_comparison,
    list_papers,
    auto_link_untagged_knowledge,
    list_variant_papers,
    save_variant_question,
    list_questions_by_knowledge,
    paper_filter_options,
    questions_to_markdown,
    save_answer_sheet,
    set_question_knowledge_points,
    sync_geogebra_pep_animations,
    update_paper_meta,
)
from word_math_md.sheet_grade import grade_paper
from word_math_md.sheet_ocr import ocr_configured, ocr_images
from word_math_md.sheet_ocr_v2 import ocr_images_v2, ocr_v2_configured
from word_math_md.knowledge_catalog import (
    bulk_upsert_catalog,
    create_catalog_item,
    delete_catalog_item,
    list_catalog,
    seed_gaokao_catalog,
    update_catalog_item,
)
from word_math_md.formula_daily_page import page_html as formula_daily_page_html
from word_math_md.formula_drill import (
    get_session as get_formula_session,
    knowledge_points_with_formulas,
    next_item as next_formula_item,
    recall_knowledge_points,
    recall_semesters,
    reveal_hint as reveal_formula_hint,
    memory_report as formula_memory_report,
    self_check as formula_self_check,
    show_answer as show_formula_answer,
    start_match as start_formula_match,
    start_recall as start_formula_recall,
    submit_answer as submit_formula_answer,
)
from word_math_md.formula_library import (
    list_formula_categories,
    list_formula_semesters,
    list_formulas,
    seed_formula_library,
)
from word_math_md.formula_match_page import page_html as formula_match_page_html
from word_math_md.formulas_page import page_html as formulas_page_html
from word_math_md.knowledge_page import page_html as knowledge_page_html
from word_math_md.plane_scenes import (
    draft_scene,
    load_lessons,
    load_scene,
    plain_solution,
    save_scene,
)
from word_math_md.question_rewrite import rewrite_question
from word_math_md.question_variant import variant_question
from word_math_md.deepseek_animation import generate_animation
from word_math_md.daily_page import page_html as daily_page_html
from word_math_md.daily_practice import (
    cached_session_variant,
    daily_check,
    daily_hint,
    daily_step,
    daily_variant_check,
    daily_variant_failed,
    daily_variant_ready,
    get_daily_session,
    load_daily,
    load_daily_question,
    next_daily_question,
    public_variant,
    remember_session_variant,
    start_daily_round,
)
from word_math_md.knowledge_courseware import (
    courseware_job,
    delete_courseware,
    get_courseware_file,
    list_courseware,
    list_courseware_for_codes,
    start_courseware_job,
)
from word_math_md.knowledge_practice import (
    check_variant as practice_check_variant,
    explain_current as practice_explain,
    start_variant as practice_start_variant,
    submit_current_step as practice_step,
    finish_round as practice_finish,
    get_session as practice_session,
    list_practice_points,
    next_question as practice_next,
    start_round as practice_start,
    submit_answer as practice_submit,
)
from word_math_md.practice_page import page_html as practice_page_html
from word_math_md.app_api import (
    app_runtime_config,
    decode_token,
    load_user,
    login_with_sms,
    public_user,
    register_device,
    rewrite_html_assets,
    rewrite_preview_payload,
    send_sms_code,
    slim_papers,
)
from word_math_md.paper_pdf import html_to_pdf_bytes, paper_stem_html, pdf_filename
from word_math_md.app_pay import (
    create_order,
    fulfill_order,
    handle_alipay_notify,
    handle_wechat_notify,
    load_order,
    mock_page_html,
    mock_result_html,
    public_order,
    verify_mock_token,
)

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "3010"))
PROJECT_ROOT = Path(__file__).resolve().parent.parent
KATEX_DIR = PROJECT_ROOT / "node_modules" / "katex" / "dist"

app = FastAPI(
    title="MathDoc Converter",
    description="Word (OMML / MathType / WMF/EMF) → Markdown + LaTeX",
    version=__version__,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

WORK = Path(tempfile.gettempdir()) / "word-math-md-uploads"
WORK.mkdir(parents=True, exist_ok=True)


@app.on_event("startup")
def _warm_daily_question() -> None:
    if not exam_bank_configured():
        return

    def warm() -> None:
        try:
            load_daily()
        except Exception:
            pass
        try:
            from word_math_md.exam_bank import start_exam_bank_keepalive, warm_exam_bank

            warm_exam_bank()
            start_exam_bank_keepalive()
        except Exception:
            return

    threading.Thread(target=warm, daemon=True).start()
PREVIEWS = WORK / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)
_PREVIEW_ROOTS: dict[str, Path] = {}

_bearer = HTTPBearer(auto_error=False)


def _app_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    if not creds or not creds.credentials:
        raise HTTPException(401, "请先登录")
    try:
        payload = decode_token(creds.credentials)
        return load_user(str(payload.get("sub") or ""))
    except ValueError as exc:
        raise HTTPException(401, str(exc)) from exc


def _require_member(user: dict) -> dict:
    """Attach membership for display. Content stays available without a paid plan."""
    from word_math_md.app_api import get_membership

    user["membership"] = get_membership(user["id"])
    return user


_PREVIEW_PARSE_VERSION = "5"


def _preview_source_digest(source: str) -> str:
    payload = f"{_PREVIEW_PARSE_VERSION}\n{source}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _cached_parse_markdown(paper_id: str, source: str) -> dict:
    dest = WORK / "preview-bank" / paper_id
    dest.mkdir(parents=True, exist_ok=True)
    digest = _preview_source_digest(source)
    stamp = dest / "source.sha256"
    parsed_path = dest / "paper.md.parse.json"
    if stamp.is_file() and parsed_path.is_file():
        try:
            if stamp.read_text(encoding="utf-8").strip() == digest:
                cached = json.loads(parsed_path.read_text(encoding="utf-8"))
                if isinstance(cached, dict):
                    cached.setdefault("questions", [])
                    cached.setdefault("notices", [])
                    cached.setdefault("warnings", [])
                    cached.setdefault("unresolvedImages", [])
                    return cached
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    src = dest / "paper.md"
    src.write_text(source, encoding="utf-8")
    data = parse_markdown_like_gaokao(src)
    parsed_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    stamp.write_text(digest, encoding="utf-8")
    return data


def build_paper_preview(paper_id: str) -> dict:
    raw = get_paper_questions(paper_id)
    paper = raw.get("paper") or {}
    source = (paper.get("source_md") or "").strip()
    if not source:
        source = questions_to_markdown(raw.get("questions") or [])
    if not source.strip():
        raise HTTPException(404, "该试卷没有可显示的内容。")
    from word_math_md.solution_steps import question_has_steps, saved_variant_ids

    question_ids = [str(row.get("id") or "") for row in (raw.get("questions") or []) if row.get("id")]
    with ThreadPoolExecutor(max_workers=2) as pool:
        parse_future = pool.submit(_cached_parse_markdown, paper_id, source)
        variant_future = pool.submit(saved_variant_ids, question_ids)
        data = parse_future.result()
        variant_ids = variant_future.result()
    data["ok"] = True
    data["paper"] = {
        "id": paper.get("id"),
        "paper_code": paper.get("paper_code"),
        "title": paper.get("title"),
        "source_filename": paper.get("source_filename"),
        "semester": paper.get("semester") or "",
        "exam_type": paper.get("exam_type") or "",
        "province": paper.get("province") or "",
        "gaokao_paper": paper.get("gaokao_paper") or "",
    }
    data["file_name"] = paper.get("source_filename") or paper.get("title")
    by_no = {}
    for row in raw.get("questions") or []:
        try:
            by_no[int(row.get("question_no"))] = row
        except (TypeError, ValueError):
            continue
    for item in data.get("questions") or []:
        try:
            dbq = by_no.get(int(item.get("index")))
        except (TypeError, ValueError):
            dbq = None
        if not dbq:
            continue
        item["question_id"] = dbq.get("id")
        item["type_code"] = dbq.get("type_code") or ""
        item["score"] = dbq.get("score")
        item["knowledge_points"] = dbq.get("knowledge_points") or []
        item["knowledge_codes"] = dbq.get("knowledge_codes") or []
    by_id = {str(row.get("id") or ""): row for row in (raw.get("questions") or [])}
    for item in data.get("questions") or []:
        dbq = by_id.get(str(item.get("question_id") or ""))
        if not dbq:
            continue
        item["has_steps"] = question_has_steps(dbq)
        item["has_variant"] = str(dbq.get("id") or "") in variant_ids
    return data


class Health(BaseModel):
    status: str
    version: str
    port: int


def _safe_job(job: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_\-\u4e00-\u9fff]+", job or ""):
        # allow simpler ascii job ids only for URL segment
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", job or ""):
            raise HTTPException(400, "Invalid job id")
    return job


def _register_preview_dir(src_dir: Path, job_id: str | None = None) -> str:
    """Copy/link a folder with .md + assets into PREVIEWS and return job id."""
    src_dir = src_dir.resolve()
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Not a directory: {src_dir}")
    mds = list(src_dir.glob("*.md"))
    if not mds:
        raise FileNotFoundError(f"No .md in {src_dir}")

    job = job_id or f"local_{abs(hash(str(src_dir))) % 10_000_000}"
    dest = PREVIEWS / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)

    # copy md + assets (assets may be large; use copytree)
    for md in mds:
        shutil.copy2(md, dest / md.name)
    assets = src_dir / "assets"
    if assets.is_dir():
        shutil.copytree(assets, dest / "assets")

    _PREVIEW_ROOTS[job] = dest
    return job


def _render_markdown_html(md_text: str, job: str) -> str:
    import markdown as mdlib

    def _img_md(match: re.Match) -> str:
        alt, name = match.group(1), match.group(2)
        url = f"/files/{job}/assets/{name}"
        kind = "formula" if re.match(r"(formula|glyph)\d+\.", name, re.I) else "figure"
        # Use HTML so we can tag formula vs figure images.
        return f'<img class="{kind}" src="{url}" alt="{alt}">'

    md_text = re.sub(r"!\[([^\]]*)\]\(assets/([^)]+)\)", _img_md, md_text)
    html = mdlib.markdown(
        md_text,
        extensions=["tables", "fenced_code", "sane_lists", "nl2br"],
    )
    # markdown may wrap bare <img> and also leave unconverted md images
    html = re.sub(
        r"<img(?![^>]*class=)([^>]*src=\"[^\"]*(?:formula|glyph)[^\"]*\"[^>]*)>",
        r'<img class="formula"\1>',
        html,
        flags=re.I,
    )
    html = re.sub(
        r"<img(?![^>]*class=)([^>]*src=\"[^\"]*/image[^\"]*\"[^>]*)>",
        r'<img class="figure"\1>',
        html,
        flags=re.I,
    )
    return html


def _viewer_html(title: str, body_html: str) -> str:
    from html import escape

    safe_title = escape(title)
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{safe_title}</title>
  <style>
    :root {{
      --bg: #f6f3ec;
      --paper: #fffdf8;
      --ink: #1c2430;
      --muted: #5c6b7a;
      --line: #e4ddd0;
      --accent: #1f6feb;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; color: var(--ink);
      font-family: "Source Han Serif SC", "Noto Serif SC", "Songti SC", "SimSun", Georgia, serif;
      background:
        radial-gradient(1000px 480px at 0% 0%, #e8f0fa 0%, transparent 55%),
        linear-gradient(180deg, #efe9df, var(--bg));
    }}
    header {{
      position: sticky; top: 0; z-index: 5;
      backdrop-filter: blur(10px);
      background: color-mix(in srgb, var(--bg) 82%, white);
      border-bottom: 1px solid var(--line);
      padding: 12px 20px; display: flex; gap: 16px; align-items: center;
    }}
    header .brand {{ font-family: "Segoe UI", sans-serif; font-weight: 700; color: var(--accent); }}
    header a {{ color: var(--muted); text-decoration: none; font-family: "Segoe UI", sans-serif; font-size: 0.9rem; }}
    header .title {{ color: var(--muted); font-family: "Segoe UI", sans-serif; font-size: 0.9rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
    main {{
      max-width: 920px; margin: 24px auto 80px; padding: 28px 32px 48px;
      background: var(--paper); border: 1px solid var(--line);
      box-shadow: 0 18px 50px rgba(40, 30, 10, 0.08);
    }}
    #content {{ line-height: 1.75; font-size: 1.05rem; }}
    #content h1, #content h2, #content h3 {{ font-family: "Segoe UI", "PingFang SC", sans-serif; line-height: 1.35; }}
    #content p {{ margin: 0.7em 0; }}
    #content img.formula {{
      height: auto; width: auto;
      max-width: 100%;
      vertical-align: -0.12em;
      margin: 0 0.04em;
      background: #fff;
      display: inline;
    }}
    #content img.figure {{
      max-height: none; max-width: 100%; height: auto;
      display: block; margin: 12px auto;
    }}
    #content strong {{ font-weight: 700; }}
    #content hr {{ border: 0; border-top: 1px solid var(--line); margin: 1.4em 0; }}
  </style>
</head>
<body>
  <header>
    <div class="brand">word-math-md</div>
    <a href="/">← 转换工具</a>
    <span class="title">{safe_title}</span>
  </header>
  <main>
    <div id="content">{body_html}</div>
  </main>
  <script>
    (function () {{
      const imgs = Array.from(document.querySelectorAll('#content img'));
      const ready = imgs.map((img) =>
        img.complete && img.naturalHeight
          ? Promise.resolve()
          : new Promise((res) => {{ img.onload = res; img.onerror = res; }})
      );
      Promise.all(ready).then(() => {{
        imgs.forEach((img) => {{
          const w = img.naturalWidth, h = img.naturalHeight;
          if (!h) return;
          // PNGs are rasterized at 2×; show at Word point size (50%).
          const cssH = Math.max(1, Math.round(h / 2));
          const cssW = Math.max(1, Math.round(w / 2));
          const isFormula = img.classList.contains('formula');
          const isInline = isFormula || (cssH <= 42 && cssW <= 220);
          if (isInline) {{
            img.classList.add('formula');
            img.classList.remove('figure');
            img.style.height = cssH + 'px';
            img.style.width = 'auto';
            img.style.display = 'inline';
          }} else {{
            img.classList.add('figure');
            img.classList.remove('formula');
            img.style.height = 'auto';
            img.style.maxWidth = '100%';
          }}
        }});
      }});
    }})();
  </script>
</body>
</html>"""


@app.get("/view/{job}", response_class=HTMLResponse)
def view_markdown(job: str) -> str:
    job = _safe_job(job)
    root = _PREVIEW_ROOTS.get(job) or (PREVIEWS / job)
    if not root.exists():
        raise HTTPException(404, "Preview not found")
    mds = sorted(root.glob("*.md"))
    if not mds:
        raise HTTPException(404, "No markdown in preview")
    md = mds[0]
    text = md.read_text(encoding="utf-8", errors="ignore")
    body = _render_markdown_html(text, job)
    return _viewer_html(md.stem, body)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>MathDoc Converter</title>
  <style>
    :root {{
      --bg: #0f1419; --panel: #1a222c; --ink: #e8eef5; --muted: #8b9aab;
      --accent: #3d9cf0; --line: #2a3542;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; min-height: 100vh; color: var(--ink);
      font-family: "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
      background:
        radial-gradient(900px 500px at 10% -10%, #1c3a5a 0%, transparent 55%),
        radial-gradient(700px 400px at 100% 0%, #243048 0%, transparent 50%),
        var(--bg);
    }}
    main {{ max-width: 1080px; margin: 0 auto; padding: 48px 20px 80px; }}
    h1 {{ font-size: clamp(1.8rem, 4vw, 2.4rem); letter-spacing: -0.02em; margin: 0 0 8px; font-weight: 650; }}
    .brand {{ color: var(--accent); font-weight: 700; }}
    p.lead {{ color: var(--muted); margin: 0 0 28px; line-height: 1.6; }}
    form {{
      background: color-mix(in srgb, var(--panel) 88%, black);
      border: 1px solid var(--line); border-radius: 14px; padding: 22px;
    }}
    label {{ display: block; font-size: 0.85rem; color: var(--muted); margin: 14px 0 6px; }}
    input[type=file], select, input[type=text] {{
      width: 100%; padding: 10px 12px; border-radius: 8px;
      border: 1px solid var(--line); background: #12181f; color: var(--ink);
    }}
    .row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
    .btn-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 16px; }}
    #bankForm .btn-row {{ grid-template-columns: 1fr 1fr 1fr; }}
    pre.latex {{
      white-space: pre-wrap; background: #0d1218; border-radius: 8px;
      padding: 10px 12px; margin: 8px 0 14px; color: #d6e4f0;
    }}
    button {{
      width: 100%; padding: 12px 16px; border: 0; border-radius: 10px;
      background: linear-gradient(135deg, #3d9cf0, #2a7fd4); color: white;
      font-weight: 600; font-size: 1rem; cursor: pointer;
    }}
    button.secondary {{
      background: #243140; border: 1px solid var(--line);
    }}
    button:disabled {{ opacity: 0.6; cursor: wait; }}
    #result, #analysis {{
      margin-top: 22px; background: #12181f;
      border: 1px solid var(--line); border-radius: 12px; padding: 16px;
      color: #c5d0dc; font-size: 0.92rem;
    }}
    #result {{ white-space: pre-wrap; min-height: 80px; }}
    #result pre {{ margin: 0; font: inherit; white-space: pre-wrap; }}
    #result.paper-view {{ white-space: normal; }}
    table.report {{
      width: 100%; border-collapse: collapse; margin: 10px 0 22px; font-size: 0.86rem;
    }}
    table.report th, table.report td {{
      border-bottom: 1px solid var(--line); padding: 8px 10px; text-align: left; vertical-align: top;
    }}
    table.report th {{ color: #9ecbff; font-weight: 600; }}
    table.report td.num {{ font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .yes {{ color: #7dcea0; }}
    .no {{ color: #6b7785; }}
    .tag {{ display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 0.75rem; background: #243140; }}
    .tag.warn {{ background: #3a2a12; color: #f0c674; }}
    h2.sec {{ font-size: 1.05rem; margin: 18px 0 8px; color: var(--ink); }}
    .summary {{ color: #e8eef5; line-height: 1.6; margin-bottom: 8px; }}
    a.dl, p.lead a {{ color: var(--accent); }}
    footer {{ margin-top: 28px; color: var(--muted); font-size: 0.8rem; }}
    #questions {{ margin-top: 22px; }}
    .q-card {{
      background: #12181f; border: 1px solid var(--line); border-radius: 12px;
      padding: 16px; margin-bottom: 14px;
    }}
    .rewrite-panel {{
      margin-top: 12px; padding: 12px 14px;
      border: 1px solid #3d6f4a; border-radius: 10px;
      background: #15241c; line-height: 1.75;
    }}
    .rewrite-panel h4 {{ margin: 12px 0 4px; color: #8fd0a8; font-size: 0.92rem; }}
    .rewrite-panel h4:first-child {{ margin-top: 0; }}
    .rewrite-panel p, .rewrite-panel li {{ margin: 0.25em 0; }}
    .rewrite-panel .katex-display,
    .rewrite-panel .katex-display > .katex {{ margin: 6px 0; overflow-x: auto; text-align: left; }}
    .rewrite-opt {{ margin: 0.35em 0; }}
    .paper-card {{ cursor: default; }}
    .paper-card:hover {{ border-color: var(--accent); }}
    .paper-head {{
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
    }}
    .paper-title {{
      flex: 1 1 160px; cursor: pointer; line-height: 1.5;
    }}
    select.paper-meta-btn {{
      width: auto; min-width: 9.5em; padding: 6px 10px;
      font-size: 0.82rem; font-weight: 600; cursor: pointer;
      background: #243140;
    }}
    .paper-filter-bar {{
      display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; align-items: center;
    }}
    .paper-filter-bar select, .paper-filter-bar input[type=search] {{
      width: auto; min-width: 10em; margin: 0; padding: 10px 12px;
      border-radius: 8px; border: 1px solid var(--line);
      background: #12181f; color: var(--ink);
    }}
    .paper-filter-bar input[type=search] {{
      flex: 1 1 14em; min-width: 14em;
    }}
    button.paper-action-btn {{
      width: auto; min-width: 0; margin: 0; padding: 6px 12px;
      font-size: 0.82rem; font-weight: 600; background: #243140;
    }}
    button.paper-delete-btn {{
      background: #5a2430; border: 1px solid #7a3344;
    }}
    button.paper-delete-btn:hover {{ background: #6e2c3a; }}
    button.linkish {{
      width: auto; display: inline-block; padding: 8px 14px; margin-bottom: 10px;
      font-size: 0.85rem;
    }}
    .paper-preview-bar {{
      position: sticky; top: 8px; z-index: 15;
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
      background: #1a222c; border: 1px solid var(--accent);
      border-radius: 12px; padding: 12px 14px; margin-bottom: 14px;
    }}
    .paper-preview-bar button {{
      width: auto; margin: 0; padding: 10px 18px; font-size: 0.95rem;
    }}
    .compare-bar {{
      display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px;
    }}
    .compare-bar button {{ width: auto; margin: 0; }}
    .compare-grid {{
      display: grid; grid-template-columns: 1fr 1fr; gap: 12px;
    }}
    .compare-col {{
      border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px;
      background: #12181f; line-height: 1.7;
    }}
    .compare-col h3 {{ margin: 0 0 8px; font-size: 1rem; }}
    @media (max-width: 800px) {{
      .compare-grid {{ grid-template-columns: 1fr; }}
    }}
    .print-paper-title {{ font-weight: 650; line-height: 1.5; margin: 0 0 12px; }}
    body.viewing-paper .brand,
    body.viewing-paper h1,
    body.viewing-paper p.lead,
    body.viewing-paper #f,
    body.viewing-paper #bankForm,
    body.viewing-paper #bankStatus,
    body.viewing-paper footer {{
      display: none;
    }}
    body.viewing-paper main {{ padding-top: 20px; }}
    body.viewing-paper #result {{
      min-height: 0; margin-top: 0; margin-bottom: 12px;
    }}
    .kp-row {{ display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }}
    .kp-row button.linkish {{ margin-bottom: 0; }}
    #kpDialog {{
      position: fixed; inset: 0; z-index: 30;
      display: flex; align-items: center; justify-content: center;
    }}
    #kpDialog[hidden] {{ display: none; }}
    .kp-backdrop {{ position: absolute; inset: 0; background: rgba(0,0,0,0.55); }}
    .kp-panel {{
      position: relative; width: min(720px, 94vw); max-height: 86vh;
      display: flex; flex-direction: column;
      background: #1a222c; border: 1px solid var(--line); border-radius: 14px; padding: 18px 18px 14px;
    }}
    .kp-panel h3 {{ margin: 0 0 10px; font-size: 1.05rem; }}
    .kp-toolbar {{ display: grid; grid-template-columns: 1fr 220px; gap: 8px; margin: 8px 0 10px; }}
    @media (max-width: 700px) {{ .kp-toolbar {{ grid-template-columns: 1fr; }} }}
    .kp-list {{ margin: 0 0 14px; overflow: auto; max-height: 52vh; padding-right: 4px; }}
    .kp-group {{
      color: var(--accent); font-size: 0.82rem; font-weight: 600;
      margin: 12px 0 4px; padding-top: 4px;
    }}
    .kp-item {{
      display: flex; gap: 10px; align-items: flex-start;
      padding: 8px 0; border-bottom: 1px solid var(--line);
    }}
    .kp-item input {{ width: auto; margin-top: 3px; }}
    .kp-item label {{ margin: 0; color: var(--ink); cursor: pointer; }}
    .kp-item .muted {{ color: var(--muted); font-size: 0.82rem; }}
    .kp-actions {{ display: flex; gap: 8px; justify-content: flex-end; align-items: center; }}
    .kp-actions a {{ color: var(--accent); margin-right: auto; font-size: 0.85rem; }}
    .kp-actions button {{ width: auto; padding: 8px 16px; font-size: 0.9rem; }}
    #sheetDialog {{
      position: fixed; inset: 0; z-index: 32;
      display: flex; align-items: center; justify-content: center;
    }}
    #sheetDialog[hidden] {{ display: none; }}
    #sheetDialog2 {{
      position: fixed; inset: 0; z-index: 33;
      display: flex; align-items: center; justify-content: center;
    }}
    #sheetDialog2[hidden] {{ display: none; }}
    .sheet-panel {{
      position: relative; width: min(920px, 96vw); max-height: 90vh;
      display: flex; flex-direction: column;
      background: #1a222c; border: 1px solid var(--line); border-radius: 14px; padding: 18px 18px 14px;
    }}
    .sheet-panel h3 {{ margin: 0 0 8px; font-size: 1.05rem; }}
    .sheet-fields {{
      display: grid; grid-template-columns: 1fr auto; gap: 8px; margin: 8px 0 10px; align-items: end;
    }}
    @media (max-width: 700px) {{ .sheet-fields {{ grid-template-columns: 1fr; }} }}
    .sheet-fields label {{ margin: 0; }}
    .sheet-thumbs {{
      display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 10px; max-height: 18vh; overflow: auto;
    }}
    .sheet-thumbs img {{
      width: 92px; height: 92px; object-fit: cover; border-radius: 8px;
      border: 1px solid var(--line); background: #fff;
    }}
    .sheet-body {{ overflow: auto; max-height: 48vh; margin-bottom: 10px; }}
    .sheet-score {{ font-size: 1.15rem; font-weight: 700; margin: 0 0 8px; }}
    .sheet-ok {{ color: #7dcea0; }}
    .sheet-bad {{ color: #e07a7a; }}
    .sheet-warn {{ color: #f0c674; }}
    table.sheet-table {{ width: 100%; border-collapse: collapse; font-size: 0.86rem; }}
    table.sheet-table th, table.sheet-table td {{
      border-bottom: 1px solid var(--line); padding: 7px 6px; text-align: left; vertical-align: top;
    }}
    table.sheet-table input {{
      margin: 0; padding: 6px 8px; font-size: 0.85rem;
    }}
    table.sheet-table td.sheet-answer {{ color: var(--ink); line-height: 1.65; }}
    table.sheet-table td.sheet-answer .katex {{ font-size: 1.05em; color: inherit; }}
    table.sheet-table .ans-or {{ color: var(--muted); margin: 0 0.35em; }}
    .sheet-history {{ color: var(--muted); font-size: 0.82rem; margin: 0 0 8px; }}
    .q-meta {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
    .chip {{
      display: inline-block; padding: 2px 8px; border-radius: 999px;
      font-size: 0.75rem; background: #243140; color: #c5d0dc;
    }}
    .chip.ok, .chip.kp-ok {{ background: #1b3a2a; color: #7dcea0; font-weight: 700; }}
    .chip.warn, .chip.kp-missing {{ background: #5a3410; color: #ffd27a; font-weight: 700; }}
    .q-card.kp-linked {{
      border-color: #2f6b4a;
      box-shadow: inset 5px 0 0 #3dba7a;
    }}
    .q-card.kp-missing {{
      border-color: #8a5a16;
      box-shadow: inset 5px 0 0 #f0c674;
      background: #1c1812;
    }}
    .kp-summary {{
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
      margin: 0 0 14px; padding: 10px 12px;
      border-radius: 10px; background: #1a222c; border: 1px solid var(--line);
    }}
    .kp-summary button {{
      width: auto; margin: 0; padding: 6px 12px; font-size: 0.82rem;
    }}
    .kp-banner {{
      display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
      margin: 0 0 12px; padding: 10px 12px; border-radius: 10px;
    }}
    .kp-banner.kp-banner-ok {{
      background: #15241c; border: 1px solid #2f6b4a;
    }}
    .kp-banner.kp-banner-missing {{
      background: #2a1d10; border: 1px solid #c4892a;
    }}
    .kp-banner strong {{ font-size: 0.95rem; }}
    .kp-banner-ok strong {{ color: #7dcea0; }}
    .kp-banner-missing strong {{ color: #ffd27a; }}
    .kp-banner .kp-note {{ color: #f0c674; font-size: 0.85rem; }}
    .kp-banner button {{
      width: auto; margin: 0; padding: 7px 14px; font-size: 0.88rem;
    }}
    body.kp-only-missing .q-card.kp-linked {{ display: none; }}
    body.kp-only-missing .paper-section:not(:has(.q-card.kp-missing)) {{ display: none; }}
    .q-card h3 {{ font-size: 0.85rem; color: var(--muted); margin: 0 0 6px; font-weight: 600; }}
    .q-card h4 {{ font-size: 0.85rem; color: var(--accent); margin: 0 0 6px; font-weight: 600; }}
    .q-block {{
      margin-top: 12px; padding: 10px 12px; border-radius: 10px;
      background: #1a222c; border: 1px solid var(--line);
    }}
    .rich-content {{ line-height: 1.85; color: var(--ink); font-size: 1.06rem; }}
    .rich-content img {{
      max-width: 100%; max-height: 12rem; height: auto; display: inline-block;
      vertical-align: middle; border-radius: 6px; border: 1px solid var(--line);
      background: #fff; margin: 4px 0;
    }}
    .paper-masthead {{
      text-align: center;
      margin: 4px 0 18px;
      line-height: 1.9;
      font-size: 1.05rem;
      color: var(--ink);
    }}
    .paper-masthead p {{ margin: 0.2em 0; }}
    .paper-masthead img {{
      max-width: 100%; max-height: 3.5rem; height: auto;
      display: inline-block; vertical-align: middle; margin: 4px 0;
    }}
    .paper-section {{
      margin: 0 0 22px;
    }}
    .paper-section-title {{
      font-size: 0.98rem;
      font-weight: 700;
      line-height: 1.75;
      margin: 0 0 12px;
      padding: 10px 14px;
      border-left: 3px solid var(--accent);
      background: #1a222c;
      border-radius: 8px;
      color: var(--ink);
    }}
    .paper-section-title p {{ margin: 0.15em 0; }}
    .rich-content .katex {{ font-size: 1.22em; line-height: 1.35; }}
    .rich-content .katex .mfrac {{ margin: 0.08em 0.1em; }}
    .rich-content .katex-display {{ margin: 10px 0; overflow-x: auto; }}
    .rich-content table {{ border-collapse: collapse; width: 100%; font-size: 0.86rem; }}
    .rich-content .md-table-wrap {{ overflow-x: auto; margin: 8px 0; }}
    .rich-content th, .rich-content td {{
      border: 1px solid var(--line); padding: 6px 8px; text-align: center;
    }}
    @media screen {{
      .print-exam-title, .print-answer-space, .print-q-head {{ display: none; }}
    }}
    @media print {{
      @page {{ size: A4; margin: 16mm; }}
      body.viewing-paper {{
        background: #fff !important;
        color: #111 !important;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
      }}
      body.viewing-paper .no-print,
      body.viewing-paper .kp-row,
      body.viewing-paper .kp-banner,
      body.viewing-paper .kp-summary,
      body.viewing-paper #kpDialog,
      body.viewing-paper #sheetDialog,
      body.viewing-paper #vsDialog,
      body.viewing-paper #result,
      body.viewing-paper .q-meta,
      body.viewing-paper .q-block,
      body.viewing-paper .q-card h3,
      body.viewing-paper .summary,
      body.viewing-paper .print-paper-title,
      body.viewing-paper .paper-preview-bar {{
        display: none !important;
      }}
      body.viewing-paper main {{
        max-width: none; margin: 0; padding: 0;
      }}
      body.viewing-paper #questions {{
        display: block !important;
        background: #fff; border: 0; color: #111;
        margin: 0; padding: 0; min-height: 0;
      }}
      body.viewing-paper .print-exam-title {{
        display: block !important;
        text-align: center;
        font-size: 18pt;
        font-weight: 700;
        margin: 0 0 12mm;
        color: #111;
      }}
      body.viewing-paper .paper-masthead {{
        display: block !important;
        text-align: center;
        color: #111;
        margin: 0 0 10mm;
        font-size: 12pt;
        line-height: 1.85;
      }}
      body.viewing-paper .paper-section-title {{
        display: block !important;
        background: none !important;
        border: 0 !important;
        padding: 0;
        margin: 0 0 5mm;
        font-size: 11.5pt;
        font-weight: 700;
        color: #111;
        text-align: left;
        line-height: 1.65;
      }}
      body.viewing-paper.has-paper-masthead .print-exam-title {{
        display: none !important;
      }}
      body.viewing-paper .print-q-head {{
        display: block !important;
        font-weight: 700;
        margin: 0 0 2mm;
        color: #111;
      }}
      body.viewing-paper .q-card {{
        background: #fff; border: 0; border-radius: 0;
        padding: 0; margin: 0 0 8mm; color: #111;
        box-shadow: none;
      }}
      body.kp-only-missing .q-card.kp-linked {{ display: block !important; }}
      body.kp-only-missing .paper-section {{ display: block !important; }}
      body.viewing-paper .print-stem {{
        color: #111; line-height: 1.65;
      }}
      body.viewing-paper .print-stem table,
      body.viewing-paper .rich-content table {{
        border-collapse: collapse;
        width: 100%;
        margin: 3mm 0;
      }}
      body.viewing-paper .print-stem th,
      body.viewing-paper .print-stem td,
      body.viewing-paper .rich-content th,
      body.viewing-paper .rich-content td {{
        border: 1px solid #111 !important;
        padding: 2mm 3mm;
        text-align: center;
        color: #111;
      }}
      body.viewing-paper .print-stem img,
      body.viewing-paper .rich-content img {{
        max-width: 100% !important;
        max-height: none !important;
        height: auto !important;
        display: block;
        background: #fff;
        border: 0;
        -webkit-print-color-adjust: exact;
        print-color-adjust: exact;
        break-inside: avoid;
        page-break-inside: avoid;
      }}
      body.viewing-paper .print-answer-space {{
        display: block !important;
        height: 297mm;
      }}
      body.viewing-paper #vsDialog {{
        display: none !important;
      }}
    }}
  </style>
  <link rel="stylesheet" href="/vendor/katex/katex.min.css"/>
  <link rel="stylesheet" href="/static/visual-solve.css"/>
  <link rel="stylesheet" href="/static/knowledge-courseware.css"/>
</head>
<body>
  <main>
    <div class="brand no-print">word-math-md</div>
    <h1 class="no-print">MathDoc Converter</h1>
    <p class="lead no-print">「word转换md文件」与高考数学助理「选择 Word 并转换为 Markdown」同一套流水线：OMML→LaTeX、mammoth、选项公式修复；图片以 data URL 嵌入并下载 .md。服务端口 {PORT}。独立模块：<a href="/today">今日学习</a> · <a href="/daily">每日一题</a> · <a href="/wrong-book">错题本</a> · <a href="/weekly">家长周报</a> · <a href="/formula-daily">每日背公式</a> · <a href="/formulas">公式库</a> · <a href="/formula-match">知识点对应公式</a> · <a href="/knowledge">维护知识点</a> · <a href="/practice">知识点专项训练</a>。</p>
    <form id="f" class="no-print">
      <label>Word 文件 (.docx)</label>
      <input type="file" name="file" accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document" required />
      <div class="btn-row">
        <button type="button" class="secondary" id="btnInspect">分析公式与文档结构</button>
        <button type="button" class="secondary" id="btnOle">OLE公式转Latex</button>
        <button type="button" class="secondary" id="btnPreprocess">格式预处理（word元素处理）</button>
        <button type="submit" id="btn">word转换md文件</button>
        <button type="button" class="secondary" id="btnParseMd">上传markdown并显示题目</button>
      </div>
      <input type="file" id="oleFile" accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document" hidden />
    </form>
    <form id="bankForm" class="no-print" style="margin-top:16px">
      <label>试卷编号（导入题库用，可空则用文件名）</label>
      <input type="text" id="paperCode" placeholder="如 SZ-G1-2024-QM-01" />
      <label>试卷名称</label>
      <input type="text" id="paperTitle" placeholder="如 2024学年高一上学期期末数学" />
      <div class="row">
        <div>
          <label>所在省份</label>
          <select id="paperProvince"></select>
        </div>
        <div>
          <label>高考试卷</label>
          <select id="paperGaokao"></select>
        </div>
      </div>
      <div class="btn-row">
        <button type="button" class="secondary" id="btnImportMd">导入 Markdown 到题库</button>
        <button type="button" class="secondary" id="btnBatchImport">批量导入试卷</button>
        <button type="button" class="secondary" id="btnListPapers">查看已入库试卷</button>
        <button type="button" class="secondary" id="btnCompareVariants">对比变式试卷</button>
        <button type="button" class="secondary" id="btnKpAdmin">维护知识点</button>
        <button type="button" class="secondary" id="btnToday">今日学习</button>
        <button type="button" class="secondary" id="btnQuickFormula">3分钟默写公式</button>
        <button type="button" class="secondary" id="btnQuickDaily">3分钟做1道题</button>
        <button type="button" class="secondary" id="btnDaily">每日一题</button>
        <button type="button" class="secondary" id="btnWrongBook">错题本</button>
        <button type="button" class="secondary" id="btnStudentWeekly">我的一周</button>
        <button type="button" class="secondary" id="btnWeekly">家长周报</button>
        <button type="button" class="secondary" id="btnFormulaDaily">每日背公式</button>
        <button type="button" class="secondary" id="btnFormulas">公式库</button>
        <button type="button" class="secondary" id="btnFormulaMatch">知识点对应公式</button>
        <button type="button" class="secondary" id="btnPractice">知识点专项训练</button>
      </div>
    </form>
    <input type="file" id="mdFile" accept=".md,.markdown,.mdown,text/markdown,text/plain" hidden />
    <input type="file" id="importMdFile" accept=".md,.markdown,.mdown,text/markdown,text/plain" hidden />
    <input type="file" id="batchFolder" webkitdirectory directory multiple hidden />
    <p id="bankStatus" class="lead no-print"></p>
    <div id="result">选择 .docx 后可转换或分析。点「上传markdown并显示题目」可预览；「导入 Markdown 到题库」会按题号写入 Supabase。「批量导入试卷」会选择文件夹，自动处理其中带「解析版」的 Word，并按题目分析和详解关联知识点。入库后仍可在「查看已入库试卷」中手工修改知识点。</div>
    <div id="analysis" class="no-print" hidden></div>
    <div id="questions" hidden></div>
    <div id="vsDialog" hidden>
      <div class="vs-backdrop" id="vsBackdrop"></div>
      <div class="vs-panel" role="dialog" aria-labelledby="vsTitle">
        <div class="vs-head">
          <div>
            <h3 id="vsTitle">可视化解题</h3>
            <p class="muted" id="vsSub">动画演示本题的审题、建模与求解思路。</p>
          </div>
          <button type="button" class="vs-close secondary" id="vsClose">关闭</button>
        </div>
        <div class="vs-layout">
          <ul class="vs-phases" id="vsPhases"></ul>
          <div class="vs-stage">
            <svg id="vsCanvas" viewBox="0 0 720 340" role="img" aria-label="解题思路动画"></svg>
          </div>
        </div>
        <div class="vs-step" id="vsStep"></div>
        <div class="vs-controls">
          <button type="button" class="secondary" id="vsPrev">上一步</button>
          <button type="button" id="vsPlay">播放</button>
          <button type="button" class="secondary" id="vsNext">下一步</button>
          <button type="button" class="secondary" id="vsReplay">重播</button>
          <div class="vs-progress"><i id="vsBar"></i></div>
          <span class="vs-count" id="vsCount">0 / 0</span>
        </div>
      </div>
    </div>
    <input type="file" id="sheetFiles" accept="image/jpeg,image/png,image/webp,image/bmp,.jpg,.jpeg,.png,.webp,.bmp" multiple hidden />
    <div id="sheetDialog" hidden>
      <div class="kp-backdrop" id="sheetBackdrop"></div>
      <div class="sheet-panel" role="dialog" aria-labelledby="sheetTitle">
        <h3 id="sheetTitle">上传答卷评分</h3>
        <p class="summary" id="sheetHint">拍摄做完的试卷照片，系统会 OCR 识别答案并与题库标准答案比对。</p>
        <div class="sheet-fields">
          <label>学生姓名（可空）
            <input type="text" id="sheetStudent" placeholder="如 张三" />
          </label>
          <button type="button" class="secondary" id="sheetPick">选择照片</button>
        </div>
        <div class="sheet-thumbs" id="sheetThumbs"></div>
        <p class="sheet-history" id="sheetHistory"></p>
        <div class="sheet-body" id="sheetResult"></div>
        <div class="kp-actions">
          <button type="button" class="secondary" id="sheetClose">关闭</button>
          <button type="button" class="secondary" id="sheetRegrade" hidden>按修改重评</button>
          <button type="button" id="sheetGrade">识别并评分</button>
        </div>
      </div>
    </div>
    <input type="file" id="sheetFiles2" accept="image/jpeg,image/png,image/webp,image/bmp,.jpg,.jpeg,.png,.webp,.bmp" multiple hidden />
    <div id="sheetDialog2" hidden>
      <div class="kp-backdrop" id="sheetBackdrop2"></div>
      <div class="sheet-panel" role="dialog" aria-labelledby="sheetTitle2">
        <h3 id="sheetTitle2">上传答卷评分2</h3>
        <p class="summary" id="sheetHint2">版面检测后，PaddleOCR 识别中文和题号，pix2tex 识别公式，再与标准答案比对。</p>
        <div class="sheet-fields">
          <label>学生姓名（可空）
            <input type="text" id="sheetStudent2" placeholder="如 张三" />
          </label>
          <button type="button" class="secondary" id="sheetPick2">选择照片</button>
        </div>
        <div class="sheet-thumbs" id="sheetThumbs2"></div>
        <p class="sheet-history" id="sheetHistory2"></p>
        <div class="sheet-body" id="sheetResult2"></div>
        <div class="kp-actions">
          <button type="button" class="secondary" id="sheetClose2">关闭</button>
          <button type="button" class="secondary" id="sheetRegrade2" hidden>按修改重评</button>
          <button type="button" id="sheetGrade2">识别并评分</button>
        </div>
      </div>
    </div>
    <div id="kpDialog" hidden>
      <div class="kp-backdrop" id="kpBackdrop"></div>
      <div class="kp-panel" role="dialog" aria-labelledby="kpTitle">
        <h3 id="kpTitle">相关知识点</h3>
        <p class="summary" id="kpHint">从课标知识点中多选，可按学期或关键词筛选。</p>
        <div class="kp-toolbar">
          <input type="text" id="kpFilter" placeholder="搜索编号、大类或小类" />
          <select id="kpSemester">
            <option value="">全部学期</option>
          </select>
        </div>
        <div class="kp-list" id="kpList"></div>
        <div class="kp-actions">
          <a href="/knowledge" target="_blank" rel="noopener">维护知识点</a>
          <button type="button" class="secondary" id="kpCancel">取消</button>
          <button type="button" id="kpSave">保存</button>
        </div>
      </div>
    </div>
    <footer class="no-print">API: POST /api/convert · POST /api/exam-bank/import-markdown · POST /api/exam-bank/import-docx · GET /api/exam-bank/papers · POST /api/exam-bank/papers/&#123;id&#125;/grade-sheet · v{__version__}</footer>
  </main>
  <script src="/vendor/katex/katex.min.js"></script>
  <script>
    const f = document.getElementById('f');
    const result = document.getElementById('result');
    const analysis = document.getElementById('analysis');
    const btn = document.getElementById('btn');
    const btnInspect = document.getElementById('btnInspect');
    const btnPreprocess = document.getElementById('btnPreprocess');
    const btnOle = document.getElementById('btnOle');
    const btnParseMd = document.getElementById('btnParseMd');
    const btnImportMd = document.getElementById('btnImportMd');
    const btnBatchImport = document.getElementById('btnBatchImport');
    const btnListPapers = document.getElementById('btnListPapers');
    const btnKpAdmin = document.getElementById('btnKpAdmin');
    if (btnKpAdmin) btnKpAdmin.addEventListener('click', () => {{ location.href = '/knowledge'; }});
    const btnToday = document.getElementById('btnToday');
    if (btnToday) btnToday.addEventListener('click', () => {{ location.href = '/today'; }});
    const btnQuickFormula = document.getElementById('btnQuickFormula');
    if (btnQuickFormula) btnQuickFormula.addEventListener('click', () => {{ location.href = '/formula-daily?type=dictation&count=3'; }});
    const btnQuickDaily = document.getElementById('btnQuickDaily');
    if (btnQuickDaily) btnQuickDaily.addEventListener('click', () => {{ location.href = '/daily?count=1'; }});
    const btnDaily = document.getElementById('btnDaily');
    if (btnDaily) btnDaily.addEventListener('click', () => {{ location.href = '/daily'; }});
    const btnWrongBook = document.getElementById('btnWrongBook');
    if (btnWrongBook) btnWrongBook.addEventListener('click', () => {{ location.href = '/wrong-book'; }});
    const btnStudentWeekly = document.getElementById('btnStudentWeekly');
    if (btnStudentWeekly) btnStudentWeekly.addEventListener('click', () => {{ location.href = '/my-week'; }});
    const btnWeekly = document.getElementById('btnWeekly');
    if (btnWeekly) btnWeekly.addEventListener('click', () => {{ location.href = '/weekly'; }});
    const btnFormulaDaily = document.getElementById('btnFormulaDaily');
    if (btnFormulaDaily) btnFormulaDaily.addEventListener('click', () => {{ location.href = '/formula-daily'; }});
    const btnFormulas = document.getElementById('btnFormulas');
    if (btnFormulas) btnFormulas.addEventListener('click', () => {{ location.href = '/formulas'; }});
    const btnFormulaMatch = document.getElementById('btnFormulaMatch');
    if (btnFormulaMatch) btnFormulaMatch.addEventListener('click', () => {{ location.href = '/formula-match'; }});
    const btnPractice = document.getElementById('btnPractice');
    if (btnPractice) btnPractice.addEventListener('click', () => {{ location.href = '/practice'; }});
    const oleFile = document.getElementById('oleFile');
    const mdFile = document.getElementById('mdFile');
    const importMdFile = document.getElementById('importMdFile');
    const batchFolder = document.getElementById('batchFolder');
    const questions = document.getElementById('questions');
    function esc(s) {{
      return String(s ?? '').replace(/[&<>]/g, c => ({{'&':'&amp;','<':'&lt;','>':'&gt;'}}[c]));
    }}
    function formatScore(v) {{
      if (v == null || v === '') return '';
      const n = Number(v);
      if (!Number.isFinite(n)) return '';
      return Number.isInteger(n) ? String(n) : String(n);
    }}
    function mathCheckLine(check) {{
      if (!check) return '';
      if (check.error) return '\\n公式核对未完成：' + check.error;
      const failed = check.failed_questions || [];
      if (check.ok) return '\\n公式核对：' + (check.checked || 0) + ' 题均已正常渲染。';
      return '\\n公式核对：第 ' + failed.join('、') + ' 题仍有公式未能正常渲染。';
    }}
    const PAPER_SEMESTERS = {json.dumps(list(PAPER_SEMESTERS), ensure_ascii=False)};
    const PAPER_EXAM_TYPES = {json.dumps(list(PAPER_EXAM_TYPES), ensure_ascii=False)};
    const PAPER_PROVINCES = {json.dumps(list(PAPER_PROVINCES), ensure_ascii=False)};
    const PAPER_GAOKAO_PAPERS = {json.dumps(list(PAPER_GAOKAO_PAPERS), ensure_ascii=False)};
    const PAPER_META_LABELS = {{semester:'学期', exam_type:'考试类型', province:'省份', gaokao_paper:'高考试卷'}};
    function fillNamedSelect(el, values, placeholder, current) {{
      if (!el) return;
      el.innerHTML = '<option value="">' + esc(placeholder) + '</option>' +
        values.map(v => '<option value="' + esc(v) + '"' +
          (v === current ? ' selected' : '') + '>' + esc(v) + '</option>').join('');
    }}
    fillNamedSelect(document.getElementById('paperProvince'), PAPER_PROVINCES, '选择省份（可空）', '');
    fillNamedSelect(document.getElementById('paperGaokao'), PAPER_GAOKAO_PAPERS, '全国A卷 / 全国B卷（可空）', '');
    function paperMetaSelect(paperId, field, values, current, placeholder) {{
      return '<select class="paper-meta-btn" data-paper-meta data-paper-id="' + esc(paperId) +
        '" data-field="' + esc(field) + '">' +
        '<option value="">' + esc(placeholder) + '</option>' +
        values.map(v => '<option value="' + esc(v) + '"' +
          (v === current ? ' selected' : '') + '>' + esc(v) + '</option>').join('') +
        '</select>';
    }}
    async function readJson(res) {{
      const raw = await res.text();
      try {{ return JSON.parse(raw); }}
      catch (e) {{
        throw new Error('接口未返回 JSON，请确认打开的是 http://127.0.0.1:3010 （word-math-md）。' + raw.slice(0, 120));
      }}
    }}
    (async () => {{
      const el = document.getElementById('bankStatus');
      try {{
        const res = await fetch('/api/exam-bank/status');
        const data = await readJson(res);
        if (data.configured) {{
          el.textContent = '题库已连接 Supabase，可直接导入 Markdown。';
        }} else {{
          el.textContent = '题库未连接：请确认项目根目录 .env 已填写 SUPABASE_URL 与 SUPABASE_SERVICE_ROLE_KEY，然后重启 3010。';
        }}
      }} catch (err) {{
        el.textContent = '无法检查题库状态。';
      }}
    }})();
    function table(headers, rows, rowFn) {{
      return '<table class="report"><thead><tr>' +
        headers.map(h => '<th>' + esc(h) + '</th>').join('') +
        '</tr></thead><tbody>' + rows.map(rowFn).join('') + '</tbody></table>';
    }}
    f.addEventListener('submit', async (e) => {{
      e.preventDefault();
      const fileInput = f.querySelector('input[name=file]');
      if (!fileInput.files || !fileInput.files[0]) {{
        result.textContent = '请先选择一个 .docx 文件。';
        return;
      }}
      btn.disabled = true; result.textContent = '正在转换…';
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      try {{
        const res = await fetch('/api/convert', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        if (data.download_url) {{
          const a = document.createElement('a');
          a.href = data.download_url;
          a.download = data.file_name || 'converted.md';
          document.body.appendChild(a);
          a.click();
          a.remove();
        }}
        let html = '已将 Word 转换为 Markdown，并开始下载：' + esc(data.file_name) + '\\n';
        if (data.math_converted > 0) {{
          html += '其中转换了 ' + data.math_converted + ' 处公式为 LaTeX。\\n';
        }}
        if (data.image_count > 0) {{
          html += '已嵌入 ' + data.image_count + ' 张图片（data URL），打开该 md 即可显示配图。\\n';
        }}
        (data.warnings || []).forEach(w => {{ html += esc(w) + '\\n'; }});
        html += '\\n<a class="dl" href="' + data.download_url + '">再次下载 Markdown</a>';
        if (data.view_url) {{
          html += '\\n<a class="dl" href="' + data.view_url + '">在网页中查看 Markdown</a>';
        }}
        if (data.preview) {{
          html += '\\n\\n<details><summary>文本预览</summary><pre>' + esc(data.preview) + '</pre></details>';
        }}
        result.innerHTML = html;
      }} catch (err) {{
        result.textContent = '错误: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
    btnInspect.addEventListener('click', async () => {{
      const fileInput = f.querySelector('input[type=file]');
      if (!fileInput.files || !fileInput.files[0]) {{
        result.textContent = '请先选择一个 .docx 文件。';
        return;
      }}
      btnInspect.disabled = true;
      analysis.hidden = false;
      analysis.textContent = '正在分析文档…';
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      try {{
        const res = await fetch('/api/inspect', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const mathRows = (data.math.types || []);
        const oleRows = (data.math.ole_by_progid || []);
        const stRows = (data.structure.rows || []);
        const impact = (data.impact || []);
        const mediaExt = Object.entries(data.media.by_ext || {{}});
        let html = '<p class="summary"><strong>' + esc(data.file_name) + '</strong> · ' +
          Math.round((data.file_size||0)/1024) + ' KB<br>' + esc(data.summary) + '</p>';
        html += '<h2 class="sec">1. 数学公式类型</h2>';
        html += table(['类型','是否存在','数量','存储方式','对本工具转换的影响','证据'], mathRows, r =>
          '<tr><td>' + esc(r.label) + '</td><td class="' + (r.present?'yes':'no') + '">' +
          (r.present?'有':'无') + '</td><td class="num">' + r.count + '</td><td>' +
          esc(r.how_stored) + '</td><td>' + esc(r.convert_path) + '</td><td>' + esc(r.evidence) + '</td></tr>');
        if (oleRows.length) {{
          html += '<h2 class="sec">OLE ProgID 明细</h2>';
          html += table(['ProgID','含义','数量'], oleRows, r =>
            '<tr><td>' + esc(r.prog_id) + '</td><td>' + esc(r.label) + '</td><td class="num">' + r.count + '</td></tr>');
        }}
        html += '<h2 class="sec">2. 会影响 Markdown 转换的文档元素</h2>';
        html += table(['元素','是否存在','数量','检测细节','转换影响'], stRows, r =>
          '<tr><td>' + esc(r.name) + '</td><td class="' + (r.present?'yes':'no') + '">' +
          esc(r.status) + '</td><td class="num">' + r.count + '</td><td>' + esc(r.detail) +
          '</td><td>' + esc(r.impact) + '</td></tr>');
        html += '<h2 class="sec">3. 媒体文件</h2>';
        html += table(['扩展名','数量'], mediaExt, r =>
          '<tr><td>' + esc(r[0]) + '</td><td class="num">' + r[1] + '</td></tr>');
        if (impact.length) {{
          html += '<h2 class="sec">4. 转换风险摘要</h2>';
          html += table(['级别','项目','说明'], impact, r =>
            '<tr><td><span class="tag warn">' + esc(r.level) + '</span></td><td>' +
            esc(r.item) + '</td><td>' + esc(r.note) + '</td></tr>');
        }}
        analysis.innerHTML = html;
        result.textContent = '分析完成，见下方表格。';
      }} catch (err) {{
        analysis.textContent = '分析失败: ' + err.message;
      }} finally {{
        btnInspect.disabled = false;
      }}
    }});
    btnPreprocess.addEventListener('click', async () => {{
      const fileInput = f.querySelector('input[type=file]');
      if (!fileInput.files || !fileInput.files[0]) {{
        result.textContent = '请先选择一个 .docx 文件。';
        return;
      }}
      btnPreprocess.disabled = true;
      result.textContent = '正在预处理：Tab → 空格，删除页脚，删除空段落…';
      const fd = new FormData();
      fd.append('file', fileInput.files[0]);
      try {{
        const res = await fetch('/api/preprocess', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const s = data.stats || {{}};
        result.innerHTML =
          '预处理完成\\n' +
          'Tab 替换: ' + (s.tabs_replaced || 0) + ' · 页脚清除: ' + (s.footers_cleared || 0) +
          ' · 空段落删除: ' + (s.empty_paragraphs_removed || 0) + '\\n\\n' +
          '<a class="dl" href="' + data.download_url + '">下载预处理后的 Word（.docx）</a>\\n' +
          '可用该文件继续「分析」或「转换」。';
      }} catch (err) {{
        result.textContent = '预处理失败: ' + err.message;
      }} finally {{
        btnPreprocess.disabled = false;
      }}
    }});
    async function runOleConvert(file) {{
      btnOle.disabled = true;
      analysis.hidden = false;
      analysis.textContent = '';
      result.textContent = '正在从 OLE 对象提取 MathML 并转换为 LaTeX…';
      const fd = new FormData();
      fd.append('file', file);
      try {{
        const res = await fetch('/api/ole-to-latex', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const items = data.formulas || [];
        result.innerHTML =
          'OLE 公式转换完成（源文件未修改）\\n' +
          '文件: ' + esc(data.file_name) + ' · 共 ' + items.length + ' 个 OLE 公式\\n\\n' +
          (data.docx_url
            ? '<a class="dl" href="' + data.docx_url + '">下载转换后的 Word（.docx）</a>\\n'
            : '') +
          (data.download_url
            ? '<a class="dl" href="' + data.download_url + '">下载公式输出清单.txt</a>'
            : '');
        if (!items.length) {{
          analysis.innerHTML = '<p class="summary">文档中没有找到 MathType / Equation OLE 对象。</p>';
          return;
        }}
        let html = '<p class="summary">共提取 <strong>' + items.length + '</strong> 个 OLE 公式</p>';
        items.forEach((item, i) => {{
          html += '<h2 class="sec">公式 ' + (i + 1) +
            (item.source ? ' · ' + esc(item.source) : '') + '</h2>';
          html += '<pre class="latex">$' + esc(item.latex || '') + '$</pre>';
        }});
        analysis.innerHTML = html;
      }} catch (err) {{
        result.textContent = 'OLE 转换失败: ' + err.message;
      }} finally {{
        btnOle.disabled = false;
      }}
    }}
    btnOle.addEventListener('click', async () => {{
      const fileInput = f.querySelector('input[name=file]');
      if (fileInput.files && fileInput.files[0]) {{
        await runOleConvert(fileInput.files[0]);
        return;
      }}
      oleFile.value = '';
      oleFile.click();
    }});
    oleFile.addEventListener('change', async () => {{
      if (oleFile.files && oleFile.files[0]) {{
        await runOleConvert(oleFile.files[0]);
      }}
    }});
    let lastPreviewData = null;
    function kpItems(q) {{
      if (q && q.knowledge_points && q.knowledge_points.length) return q.knowledge_points;
      return ((q && q.knowledge_codes) || []).map(code => ({{ code: code }}));
    }}
    function kpChips(items) {{
      return (items || []).map(kp => {{
        const label = kp.minor_category || kp.major_category || kp.description || '';
        return '<span class="chip kp-ok">' + esc(kp.code) +
          (label ? ' ' + esc(label) : '') + '</span>';
      }}).join('');
    }}
    function refreshKpSummary() {{
      const cards = document.querySelectorAll('[data-kp-card]');
      let tagged = 0;
      let missing = 0;
      cards.forEach(card => {{
        if (card.classList.contains('kp-linked')) tagged += 1;
        else if (card.classList.contains('kp-missing')) missing += 1;
      }});
      const ok = document.querySelector('[data-kp-count="ok"]');
      const miss = document.querySelector('[data-kp-count="missing"]');
      if (ok) ok.textContent = '已关联 ' + tagged + ' 题';
      if (miss) miss.textContent = '未标注 ' + missing + ' 题';
    }}
    function applyKpVisual(questionId, points) {{
      const card = document.querySelector('[data-kp-card="' + questionId + '"]');
      if (!card) return;
      const tagged = (points || []).length > 0;
      card.classList.toggle('kp-linked', tagged);
      card.classList.toggle('kp-missing', !tagged);
      const banner = card.querySelector('[data-kp-banner]');
      if (banner) {{
        banner.className = 'kp-banner no-print ' + (tagged ? 'kp-banner-ok' : 'kp-banner-missing');
        const note = banner.querySelector('[data-kp-note]');
        if (note) note.textContent = tagged ? '' : '这道题还没有关联课标知识点';
      }}
      card.querySelectorAll('[data-kp-badge]').forEach(badge => {{
        badge.textContent = tagged ? '已关联知识点' : '未标注知识点';
        if (badge.classList.contains('chip')) {{
          badge.className = tagged ? 'chip kp-ok' : 'chip kp-missing';
        }}
      }});
      const btn = card.querySelector('[data-kp-btn]');
      if (btn) btn.textContent = tagged ? '修改知识点' : '去关联';
      const holder = card.querySelector('[data-kp-list]');
      if (holder) holder.innerHTML = kpChips(points);
      const cw = card.querySelector('[data-cw-btn]');
      if (cw) cw.setAttribute('data-cw-codes', (points || []).map(k => k.code).filter(Boolean).join(','));
      refreshKpSummary();
    }}
    function examPrintTitle(paper) {{
      const raw = String((paper && (paper.title || paper.source_filename || paper.paper_code)) || '试卷');
      const cut = raw.split(/[（(]解析版[）)]/)[0]
        .replace(/\\.(?:ole-latex|preprocessed).*$/i, '')
        .replace(/[.\\s]+$/g, '')
        .trim();
      return cut || raw.trim() || '试卷';
    }}
    function questionTypeCode(q) {{
      if (q && q.type_code) return q.type_code;
      const html = String((q && q.stemHtml) || '');
      const text = String((q && q.stemText) || '') + html;
      if (/(?:^|>|\\s)A[\\.．、)]/.test(html) && /(?:^|>|\\s)B[\\.．、)]/.test(html)) {{
        return /多选/.test(text) ? 'multi_choice' : 'single_choice';
      }}
      if (/_{3,}|(?:\\\\_){{3,}}|填空/.test(text)) return 'fill_blank';
      return 'solution';
    }}
    function fallbackTypeLabel(code) {{
      if (code === 'multi_choice') return '二、多项选择题';
      if (code === 'fill_blank') return '三、填空题';
      if (code === 'solution') return '四、解答题';
      if (code === 'single_choice') return '一、单项选择题';
      return '';
    }}
    function groupPaperQuestions(data) {{
      const qs = data.questions || [];
      const byNo = {{}};
      qs.forEach((q, i) => {{ byNo[String(q.index)] = {{ q: q, i: i }}; }});
      const groups = [];
      const used = new Set();
      (data.sections || []).forEach(function(s) {{
        const items = [];
        (s.questionIndexes || []).forEach(function(n) {{
          const hit = byNo[String(n)];
          if (!hit || used.has(hit.i)) return;
          used.add(hit.i);
          items.push(hit);
        }});
        if (!items.length) return;
        groups.push({{
          titleHtml: s.titleHtml || '',
          title: s.title || '',
          items: items,
        }});
      }});
      const rest = qs.map((q, i) => ({{ q: q, i: i }})).filter(hit => !used.has(hit.i));
      if (!rest.length) return groups;
      if (groups.length) {{
        groups.push({{ titleHtml: '', title: '', items: rest }});
        return groups;
      }}
      const buckets = {{}};
      rest.forEach(function(hit) {{
        const code = hit.q.type_code || questionTypeCode(hit.q) || '';
        if (!buckets[code]) buckets[code] = [];
        buckets[code].push(hit);
      }});
      ['single_choice', 'multi_choice', 'fill_blank', 'solution'].forEach(function(code) {{
        if (!buckets[code] || !buckets[code].length) return;
        groups.push({{ titleHtml: '', title: fallbackTypeLabel(code), items: buckets[code] }});
        delete buckets[code];
      }});
      Object.keys(buckets).forEach(function(code) {{
        groups.push({{ titleHtml: '', title: fallbackTypeLabel(code), items: buckets[code] }});
      }});
      return groups;
    }}
    function eagerImages(html) {{
      return String(html || '').replace(/<img\\b([^>]*)>/gi, function(_, attrs) {{
        var a = String(attrs || '');
        a = a.replace(/\\sloading\\s*=\\s*(['"][^'"]*['"])/gi, '');
        a = a.replace(/\\sdecoding\\s*=\\s*(['"][^'"]*['"])/gi, '');
        return '<img loading="eager" decoding="sync"' + a + '>';
      }});
    }}
    function waitForPrintImages() {{
      const imgs = Array.from(document.querySelectorAll('.print-stem img, .paper-masthead img'));
      return Promise.all(imgs.map(function(img) {{
        img.loading = 'eager';
        if (img.complete) return Promise.resolve();
        return new Promise(function(resolve) {{
          const done = function() {{ resolve(); }};
          img.addEventListener('load', done, {{ once: true }});
          img.addEventListener('error', done, {{ once: true }});
        }});
      }}));
    }}
    function renderQuestions(data, paper) {{
      lastPreviewData = data;
      const qs = data.questions || [];
      const notices = data.notices || [];
      let html = '';
      if (paper) {{
        const metaBits = [paper.semester, paper.exam_type, paper.province, paper.gaokao_paper].filter(Boolean).join(' · ');
        const totalScore = qs.reduce((s, q) => s + (Number(q.score) || 0), 0);
        const heading = esc(paper.title || paper.paper_code || '试卷') +
          (paper.paper_code ? ' · 编号 ' + esc(paper.paper_code) : '') +
          (metaBits ? ' · ' + esc(metaBits) : '') +
          ' · 共 ' + qs.length + ' 题' +
          (totalScore ? ' · 满分 ' + formatScore(totalScore) + ' 分' : '');
        html += '<div class="paper-preview-bar no-print" id="paperPreviewBar">' +
          '<button type="button" class="secondary" id="btnBackPapers">返回试卷列表</button>' +
          '<button type="button" id="btnPrintPaper">打印试卷</button>' +
          '<button type="button" class="secondary" id="btnPaperVariants" data-paper-id="' +
          esc(paper.id || '') + '">整卷题型变式</button>' +
          '<button type="button" class="secondary" id="btnUploadSheetPreview" data-upload-sheet data-paper-id="' +
          esc(paper.id || '') + '" data-paper-title="' + esc(paper.title || paper.paper_code || '') +
          '">上传答卷评分</button>' +
          '<button type="button" class="secondary" id="btnUploadSheetPreview2" data-upload-sheet-v2 data-paper-id="' +
          esc(paper.id || '') + '" data-paper-title="' + esc(paper.title || paper.paper_code || '') +
          '">上传答卷评分2</button>' +
          '<button type="button" class="paper-delete-btn" data-delete-paper data-paper-id="' +
          esc(paper.id || '') + '" data-paper-title="' + esc(paper.title || paper.paper_code || '') +
          '">删除试卷</button>' +
          '</div>';
        html += '<div class="print-paper-title no-print">' + heading + '</div>';
        html += '<h1 class="print-exam-title">' + esc(examPrintTitle(paper)) + '</h1>';
        if (qs.some(q => q.question_id)) {{
          html += '<div class="kp-summary no-print">' +
            '<span class="chip kp-ok" data-kp-count="ok">已关联 0 题</span>' +
            '<span class="chip kp-missing" data-kp-count="missing">未标注 0 题</span>' +
            '<button type="button" class="secondary" data-kp-filter>只看未标注</button>' +
            '<button type="button" class="secondary" data-kp-autolink data-paper-id="' +
            esc(paper.id || '') + '">本卷按分析和详解关联未标注题</button>' +
            '</div>';
        }}
      }}
      if (data.headerHtml) {{
        html += '<div class="paper-masthead">' + eagerImages(data.headerHtml) + '</div>';
        document.body.classList.add('has-paper-masthead');
      }} else {{
        document.body.classList.remove('has-paper-masthead');
      }}
      if (!paper) {{
        html += notices.map(n => '<p class="summary">' + esc(n.text) + '</p>').join('');
      }}
      if (!qs.length) {{
        html += '<p>未能解析出题目，请检查题号与【答案】【分析】【详解】标记。</p>';
        questions.innerHTML = html;
        questions.hidden = false;
        return;
      }}
      function renderQuestionCard(q, qi) {{
        const points = kpItems(q);
        const tagged = points.length > 0;
        let card = '<article class="q-card' +
          (q.question_id ? (tagged ? ' kp-linked' : ' kp-missing') : '') + '"' +
          (q.question_id ? ' data-kp-card="' + esc(q.question_id) + '"' : '') +
          '><div class="q-meta">';
        card += '<span class="chip">第 ' + esc(q.index) + ' 题</span>';
        if (formatScore(q.score)) card += '<span class="chip">' + esc(formatScore(q.score)) + ' 分</span>';
        card += q.answerHtml ? '<span class="chip ok">含答案</span>' : '<span class="chip warn">缺答案</span>';
        if (q.analysisHtml) card += '<span class="chip">含分析</span>';
        if (q.detailHtml) card += '<span class="chip">含详解</span>';
        if (q.question_id) {{
          card += q.has_steps
            ? '<span class="chip kp-ok">有步骤</span>'
            : '<span class="chip kp-missing">无步骤</span>';
          card += q.has_variant
            ? '<span class="chip kp-ok">有变式</span>'
            : '<span class="chip kp-missing">无变式</span>';
        }}
        if (q.question_id) {{
          card += tagged
            ? '<span class="chip kp-ok" data-kp-badge>已关联知识点</span>'
            : '<span class="chip kp-missing" data-kp-badge>未标注知识点</span>';
        }}
        card += '</div>';
        if (q.question_id) {{
          card += '<div class="kp-banner no-print ' + (tagged ? 'kp-banner-ok' : 'kp-banner-missing') +
            '" data-kp-banner>';
          card += '<strong data-kp-badge>' + (tagged ? '已关联知识点' : '未标注知识点') + '</strong>';
          card += '<span class="kp-note" data-kp-note>' +
            (tagged ? '' : '这道题还没有关联课标知识点') + '</span>';
          card += '<span data-kp-list="' + esc(q.question_id) + '">' + kpChips(points) + '</span>';
          card += '<button type="button" class="secondary" data-kp-btn data-question-id="' +
            esc(q.question_id) + '">' + (tagged ? '修改知识点' : '去关联') + '</button>';
          card += '<button type="button" class="secondary linkish" data-cw-btn data-cw-codes="' +
            esc(points.map(k => k.code).join(',')) + '">PDF 课件</button>';
          card += '</div>';
        }}
        card += '<h3 class="no-print">题干</h3>';
        card += '<div class="print-q-head">' + esc(q.index) + '.' +
          (formatScore(q.score) ? '（' + esc(formatScore(q.score)) + '分）' : '') + '</div>';
        card += '<div class="rich-content print-stem">' + eagerImages(q.stemHtml || '') + '</div>';
        if (questionTypeCode(q) === 'solution') {{
          card += '<div class="print-answer-space"></div>';
        }}
        if (q.answerHtml) {{
          card += '<div class="q-block"><h4>【答案】</h4><div class="rich-content">' + q.answerHtml + '</div></div>';
        }}
        if (q.analysisHtml) {{
          card += '<div class="q-block"><h4>【分析】</h4><div class="rich-content">' + q.analysisHtml + '</div></div>';
        }}
        if (q.detailHtml) {{
          card += '<div class="q-block"><h4>【详解】</h4><div class="rich-content">' + q.detailHtml + '</div></div>';
        }}
        if (paper) {{
          card += '<div class="q-block vs-row no-print">';
          if (q.question_id) {{
            card += '<button type="button" class="vs-open" data-study="' +
              esc(q.question_id) + '">看懂这一题</button>';
            card += '<button type="button" class="vs-open" data-variant="' +
              esc(q.question_id) + '">题型变式</button>';
          }}
          card += '<button type="button" class="vs-open" data-vs-index="' + qi +
            '">可视化解题</button>';
          if (q.question_id) {{
            card += '<button type="button" class="vs-open" data-plane-edit="' +
              esc(q.question_id) + '">简易解题动画</button>';
          }}
          if (q.question_id && window.QuestionPlane && window.QuestionPlane.lessons[q.question_id]) {{
            card += '<button type="button" class="vs-open" data-plane-q="' +
              esc(q.question_id) + '">cursor解题动画</button>';
          }}
          if (q.question_id && deepseekLessons[q.question_id]) {{
            card += '<button type="button" class="vs-open" data-ds-play="' +
              esc(q.question_id) + '" data-ds-no="' + esc(q.index) +
              '">演示deepseek解题动画</button>';
          }}
          if (q.question_id) {{
            card += '<button type="button" class="vs-open" data-ds-anim="' +
              esc(q.question_id) + '" data-ds-no="' + esc(q.index) +
              '">生成deepseek动画</button>';
          }}
          card += '<span class="muted">动画演示审题、建模与求解思路</span>';
          card += '</div>';
        }}
        card += '</article>';
        return card;
      }}
      html += groupPaperQuestions(data).map(function(group) {{
        let block = '<section class="paper-section">';
        if (group.titleHtml) {{
          block += '<div class="paper-section-title">' + eagerImages(group.titleHtml) + '</div>';
        }} else if (group.title) {{
          block += '<div class="paper-section-title">' + esc(group.title) + '</div>';
        }}
        block += group.items.map(function(hit) {{
          return renderQuestionCard(hit.q, hit.i);
        }}).join('');
        block += '</section>';
        return block;
      }}).join('');
      questions.innerHTML = html;
      questions.hidden = false;
      refreshKpSummary();
    }}
    async function runParseMarkdown(file) {{
      btnParseMd.disabled = true;
      analysis.innerHTML = '';
      analysis.hidden = true;
      questions.hidden = false;
      questions.innerHTML = '';
      result.textContent = '正在解析 Markdown 并渲染题目…';
      const fd = new FormData();
      fd.append('file', file);
      try {{
        const res = await fetch('/api/parse-markdown', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        result.textContent = '已解析 ' + esc(data.file_name) + '，识别到 ' +
          (data.questions || []).length + ' 题。';
        renderQuestions(data);
      }} catch (err) {{
        result.textContent = '解析失败: ' + err.message;
        questions.innerHTML = '';
      }} finally {{
        btnParseMd.disabled = false;
      }}
    }}
    btnParseMd.addEventListener('click', () => {{
      mdFile.value = '';
      mdFile.click();
    }});
    mdFile.addEventListener('change', async () => {{
      if (mdFile.files && mdFile.files[0]) {{
        await runParseMarkdown(mdFile.files[0]);
      }}
    }});
    function duplicateImportMessage(filename, papers) {{
      const lines = (papers || []).map(p =>
        '编号 ' + (p.paper_code || '') + ' · ' + (p.title || p.source_filename || '')
      );
      return '文件「' + (filename || '') + '」已经导入过题库。\\n' +
        (lines.length ? lines.join('\\n') + '\\n' : '') +
        '\\n是否继续导入？';
    }}
    async function runImportMarkdown(file) {{
      btnImportMd.disabled = true;
      questions.hidden = true;
      result.textContent = '正在检查是否已导入过同名文件…';
      try {{
        const checkRes = await fetch(
          '/api/exam-bank/import-markdown/duplicate?filename=' + encodeURIComponent(file.name || '')
        );
        const check = await readJson(checkRes);
        if (!checkRes.ok) throw new Error(check.detail || JSON.stringify(check));
        let confirmDuplicate = false;
        if (check.duplicate) {{
          const ok = window.confirm(duplicateImportMessage(file.name || '', check.papers || []));
          if (!ok) {{
            result.textContent = '已取消导入：文件名与已入库试卷重复。';
            return;
          }}
          confirmDuplicate = true;
        }}
        result.textContent = '正在解析并写入 Supabase 题库…';
        const fd = new FormData();
        fd.append('file', file);
        const code = document.getElementById('paperCode').value.trim();
        const title = document.getElementById('paperTitle').value.trim();
        if (code) fd.append('paper_code', code);
        if (title) fd.append('paper_title', title);
        fd.append('province', document.getElementById('paperProvince').value.trim());
        fd.append('gaokao_paper', document.getElementById('paperGaokao').value.trim());
        if (confirmDuplicate) fd.append('confirm_duplicate', '1');
        const res = await fetch('/api/exam-bank/import-markdown', {{ method: 'POST', body: fd }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const qs = data.questions || [];
        result.textContent =
          (data.replaced ? '已覆盖同编号试卷。\\n' : '已新建试卷。\\n') +
          '编号: ' + esc(data.paper_code) + '\\n名称: ' + esc(data.title) +
          '\\n题目: ' + data.question_count + ' · 图片: ' + data.asset_count +
          mathCheckLine(data.math_check);
        let html = qs.map(q => {{
          return '<article class="q-card"><div class="q-meta">' +
            '<span class="chip">第 ' + esc(q.question_no) + ' 题</span>' +
            '<span class="chip">' + esc(q.type_code) + '</span>' +
            (q.score != null ? '<span class="chip">' + esc(q.score) + ' 分</span>' : '') +
            '<span class="chip">选项 ' + esc(q.option_count) + '</span>' +
            ((q.knowledge_codes || []).map(code =>
              '<span class="chip">' + esc(code) + '</span>'
            ).join('')) +
            '</div></article>';
        }}).join('');
        questions.innerHTML = html || '';
        questions.hidden = !html;
      }} catch (err) {{
        result.textContent = '入库失败: ' + err.message;
      }} finally {{
        btnImportMd.disabled = false;
      }}
    }}
    btnImportMd.addEventListener('click', () => {{
      importMdFile.value = '';
      importMdFile.click();
    }});
    importMdFile.addEventListener('change', async () => {{
      if (importMdFile.files && importMdFile.files[0]) {{
        await runImportMarkdown(importMdFile.files[0]);
      }}
    }});
    function isParsedEditionDocx(name) {{
      const base = String(name || '').replace(/\\\\/g, '/').split('/').pop() || '';
      if (!/\\.docx$/i.test(base) || base.startsWith('~$')) return false;
      if (base.indexOf('解析版') < 0) return false;
      if (/\\.ole-latex/i.test(base) || /\\.preprocessed/i.test(base)) return false;
      return true;
    }}
    function setBatchBusy(busy) {{
      [btnBatchImport, btnImportMd, btnListPapers, btn, btnOle, btnPreprocess, btnParseMd].forEach(el => {{
        if (el) el.disabled = busy;
      }});
    }}
    async function runBatchImport(fileList) {{
      const files = Array.from(fileList || []).filter(f =>
        isParsedEditionDocx(f.webkitRelativePath || f.name)
      );
      files.sort((a, b) => String(a.webkitRelativePath || a.name)
        .localeCompare(String(b.webkitRelativePath || b.name), 'zh'));
      questions.hidden = true;
      questions.innerHTML = '';
      analysis.hidden = true;
      if (!files.length) {{
        result.textContent = '该文件夹里没有带「解析版」的 .docx（已跳过 ole-latex / preprocessed 中间文件）。';
        return;
      }}
      setBatchBusy(true);
      const province = document.getElementById('paperProvince').value.trim();
      const gaokao = document.getElementById('paperGaokao').value.trim();
      const lines = ['准备导入 ' + files.length + ' 份解析版试卷（OLE转LaTeX → 格式预处理 → 转Markdown → 入库 → 按分析和详解关联知识点 → 核对公式渲染）。文件名重复的试卷会跳过。'];
      result.innerHTML = '<pre>' + esc(lines.join('\\n')) + '</pre>';
      let ok = 0;
      let fail = 0;
      const skipped = [];
      for (let i = 0; i < files.length; i++) {{
        const file = files[i];
        const label = (file.webkitRelativePath || file.name).replace(/\\\\/g, '/');
        lines.push('');
        lines.push('(' + (i + 1) + '/' + files.length + ') ' + label);
        lines.push('  正在检查文件名是否重复，导入后按分析和详解关联知识点…');
        result.innerHTML = '<pre>' + esc(lines.join('\\n')) + '</pre>';
        const fd = new FormData();
        fd.append('file', file, file.name);
        if (province) fd.append('province', province);
        if (gaokao) fd.append('gaokao_paper', gaokao);
        try {{
          const res = await fetch('/api/exam-bank/import-docx', {{ method: 'POST', body: fd }});
          const data = await readJson(res);
          if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
          if (data.duplicate || data.skipped) {{
            skipped.push(label);
            lines[lines.length - 1] = '  跳过：文件名与已入库试卷重复，未导入。';
          }} else {{
            ok += 1;
            const linked = data.auto_link || {{}};
            lines[lines.length - 1] =
              '  完成：' + (data.replaced ? '覆盖' : '新建') +
              ' ' + (data.paper_code || '') +
              ' · ' + (data.question_count || 0) + ' 题' +
              ' · OLE公式 ' + (data.ole_formulas || 0) +
              ' · 公式转换 ' + (data.math_converted || 0) +
              ' · 自动关联知识点 ' + (linked.linked || 0) + ' 题' +
              (linked.error ? '（关联未完成：' + linked.error + '）' : '') +
              mathCheckLine(data.math_check);
          }}
        }} catch (err) {{
          fail += 1;
          lines[lines.length - 1] = '  失败：' + err.message;
        }}
        result.innerHTML = '<pre>' + esc(lines.join('\\n')) + '</pre>';
      }}
      lines.push('');
      lines.push('全部结束：成功 ' + ok + '，失败 ' + fail + '，因重复跳过 ' + skipped.length + '。');
      if (skipped.length) {{
        lines.push('以下试卷因文件名重复，没有导入数据库：');
        skipped.forEach(function(name) {{
          lines.push('  - ' + name);
        }});
      }}
      result.innerHTML = '<pre>' + esc(lines.join('\\n')) + '</pre>';
      setBatchBusy(false);
    }}
    if (btnBatchImport && batchFolder) {{
      btnBatchImport.addEventListener('click', () => {{
        batchFolder.value = '';
        batchFolder.click();
      }});
      batchFolder.addEventListener('change', async () => {{
        if (batchFolder.files && batchFolder.files.length) {{
          await runBatchImport(batchFolder.files);
        }}
      }});
    }}
    let paperListSeq = 0;
    let paperListKeywordTimer = 0;
    function paperListFilterValue(id) {{
      return (document.getElementById(id) || {{}}).value || '';
    }}
    async function listBankPapers(statusText) {{
      document.body.classList.remove('viewing-paper', 'has-paper-masthead', 'kp-only-missing');
      result.classList.remove('paper-view');
      lastPreviewData = null;
      btnListPapers.disabled = true;
      const seq = ++paperListSeq;
      const keywordEl = document.getElementById('paperListKeyword');
      const keywordFocused = document.activeElement === keywordEl;
      const keywordPos = keywordFocused && keywordEl ? keywordEl.selectionStart : null;
      const keyword = paperListFilterValue('paperListKeyword');
      const semester = paperListFilterValue('paperListSemester');
      const examType = paperListFilterValue('paperListExamType');
      const province = paperListFilterValue('paperListProvince');
      const gaokao = paperListFilterValue('paperListGaokao');
      questions.hidden = false;
      questions.innerHTML = '<p class="summary">正在读取已入库试卷…</p>';
      result.textContent = statusText || '正在返回试卷列表…';
      const qs = [];
      if (keyword) qs.push('q=' + encodeURIComponent(keyword));
      if (semester) qs.push('semester=' + encodeURIComponent(semester));
      if (examType) qs.push('exam_type=' + encodeURIComponent(examType));
      if (province) qs.push('province=' + encodeURIComponent(province));
      if (gaokao) qs.push('gaokao_paper=' + encodeURIComponent(gaokao));
      const filtered = Boolean(keyword || semester || examType || province || gaokao);
      try {{
        const res = await fetch('/api/exam-bank/papers' + (qs.length ? '?' + qs.join('&') : ''));
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        if (seq !== paperListSeq) return;
        const rows = data.papers || [];
        result.textContent = statusText || (
          filtered
            ? ('符合条件的试卷 ' + rows.length + ' 套。')
            : ('题库中共 ' + rows.length + ' 套试卷。')
        );
        const filterBar = '<div class="paper-filter-bar">' +
          '<input id="paperListKeyword" type="search" placeholder="标题关键字" value="' + esc(keyword) + '">' +
          '<select id="paperListSemester"></select>' +
          '<select id="paperListExamType"></select>' +
          '<select id="paperListProvince"></select>' +
          '<select id="paperListGaokao"></select>' +
          '<button type="button" class="secondary" id="btnAutoLinkKp">根据分析和详解自动关联知识点</button>' +
          '</div>';
        questions.innerHTML = filterBar + (rows.map(p =>
          '<article class="q-card paper-card">' +
          '<div class="q-meta">' +
          '<span class="chip">' + esc(p.paper_code) + '</span>' +
          '<span class="chip">题目 ' + esc(p.question_count) + '</span>' +
          (p.province ? '<span class="chip">' + esc(p.province) + '</span>' : '') +
          (p.gaokao_paper ? '<span class="chip">' + esc(p.gaokao_paper) + '</span>' : '') +
          '<span class="chip">点击名称查看</span></div>' +
          '<div class="paper-head">' +
          '<div class="paper-title rich-content" data-paper-id="' + esc(p.id) +
          '" role="button" tabindex="0">' + esc(p.title) + '</div>' +
          paperMetaSelect(p.id, 'semester', PAPER_SEMESTERS, p.semester || '', '选择学期') +
          paperMetaSelect(p.id, 'exam_type', PAPER_EXAM_TYPES, p.exam_type || '', '选择考试类型') +
          paperMetaSelect(p.id, 'province', PAPER_PROVINCES, p.province || '', '选择省份') +
          paperMetaSelect(p.id, 'gaokao_paper', PAPER_GAOKAO_PAPERS, p.gaokao_paper || '', '全国A/B卷') +
          '<button type="button" class="paper-action-btn" data-upload-sheet data-paper-id="' +
          esc(p.id) + '" data-paper-title="' + esc(p.title || p.paper_code || '') +
          '">上传答卷</button>' +
          '<button type="button" class="paper-action-btn" data-upload-sheet-v2 data-paper-id="' +
          esc(p.id) + '" data-paper-title="' + esc(p.title || p.paper_code || '') +
          '">上传答卷评分2</button>' +
          '<button type="button" class="paper-action-btn paper-delete-btn" data-delete-paper data-paper-id="' +
          esc(p.id) + '" data-paper-title="' + esc(p.title || p.paper_code || '') +
          '">删除</button>' +
          '</div></article>'
        ).join('') || ('<p>' + (filtered ? '没有符合条件的试卷。' : '题库还是空的。') + '</p>'));
        fillNamedSelect(document.getElementById('paperListSemester'), PAPER_SEMESTERS, '全部学期', semester);
        fillNamedSelect(document.getElementById('paperListExamType'), PAPER_EXAM_TYPES, '全部类型', examType);
        fillNamedSelect(document.getElementById('paperListProvince'), PAPER_PROVINCES, '全部省份', province);
        fillNamedSelect(document.getElementById('paperListGaokao'), PAPER_GAOKAO_PAPERS, '全部全国卷', gaokao);
        questions.hidden = false;
        if (keywordFocused) {{
          const nextKeyword = document.getElementById('paperListKeyword');
          if (nextKeyword) {{
            nextKeyword.focus();
            if (keywordPos != null) nextKeyword.setSelectionRange(keywordPos, keywordPos);
          }}
        }}
      }} catch (err) {{
        if (seq !== paperListSeq) return;
        result.textContent = '读取题库失败: ' + err.message;
      }} finally {{
        if (seq === paperListSeq) btnListPapers.disabled = false;
      }}
    }}
    btnListPapers.addEventListener('click', () => listBankPapers());
    questions.addEventListener('click', async (ev) => {{
      const btn = ev.target.closest('#btnAutoLinkKp');
      if (!btn || !questions.contains(btn)) return;
      ev.preventDefault();
      btn.disabled = true;
      result.textContent = '正在根据分析和详解为未标注题目关联知识点…';
      try {{
        const res = await fetch('/api/exam-bank/papers/auto-link-knowledge', {{ method: 'POST' }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        await listBankPapers(
          '已根据分析和详解关联 ' + (data.linked || 0) + ' 道题，跳过已关联 ' +
          (data.skipped || 0) + ' 道，仍未匹配 ' + (data.unmatched || 0) +
          ' 道。打开试卷后仍可手动修改知识点。'
        );
      }} catch (err) {{
        result.textContent = '自动关联知识点失败: ' + err.message;
        btn.disabled = false;
      }}
    }});
    const btnCompareVariants = document.getElementById('btnCompareVariants');
    let compareState = null;
    function appendCompareMath(parent, title, text) {{
      const heading = document.createElement('h4');
      heading.textContent = title;
      parent.appendChild(heading);
      parent.appendChild(renderDollarMath(text || ''));
    }}
    function fillCompareColumn(col, heading, item, variantSide) {{
      const title = document.createElement('h3');
      title.textContent = heading;
      col.appendChild(title);
      if (!item) {{
        const empty = document.createElement('p');
        empty.textContent = '这道题还没有保存变式。';
        col.appendChild(empty);
        return;
      }}
      if (variantSide && item.supported === false) {{
        const note = document.createElement('p');
        note.textContent = item.message || '这道题没有生成成功。';
        col.appendChild(note);
      }}
      if (variantSide && item.point) {{
        const point = document.createElement('p');
        point.appendChild(document.createTextNode('考点：'));
        const math = renderDollarMath(item.point);
        while (math.firstChild) point.appendChild(math.firstChild);
        col.appendChild(point);
      }}
      appendCompareMath(col, '题干', item.stem_md || '');
      const options = item.options || [];
      if (options.length) {{
        const optionsHeading = document.createElement('h4');
        optionsHeading.textContent = '选项';
        col.appendChild(optionsHeading);
        options.forEach(function(opt) {{
          const row = document.createElement('div');
          row.appendChild(document.createTextNode((opt.label || '') + '. '));
          const math = renderDollarMath(opt.content_md || '');
          while (math.firstChild) row.appendChild(math.firstChild);
          col.appendChild(row);
        }});
      }}
      appendCompareMath(col, '【答案】', item.answer_md || '');
      appendCompareMath(col, '【分析】', item.analysis_md || '');
      appendCompareMath(col, '【详解】', item.solution_md || '');
    }}
    function renderComparePair() {{
      if (!compareState) return;
      const pairs = compareState.pairs || [];
      const index = Math.max(0, Math.min(compareState.index, pairs.length - 1));
      compareState.index = index;
      const pair = pairs[index] || {{}};
      questions.innerHTML = '';
      const bar = document.createElement('div');
      bar.className = 'compare-bar no-print';
      const back = document.createElement('button');
      back.type = 'button';
      back.className = 'secondary';
      back.textContent = '返回变式列表';
      back.setAttribute('data-compare-nav', 'back');
      const prev = document.createElement('button');
      prev.type = 'button';
      prev.className = 'secondary';
      prev.textContent = '上一题';
      prev.disabled = index <= 0;
      prev.setAttribute('data-compare-nav', 'prev');
      const next = document.createElement('button');
      next.type = 'button';
      next.className = 'secondary';
      next.textContent = '下一题';
      next.disabled = index >= pairs.length - 1;
      next.setAttribute('data-compare-nav', 'next');
      const label = document.createElement('span');
      label.textContent = '第 ' + (pair.question_no || index + 1) + ' 题 · ' + (index + 1) + '/' + pairs.length;
      bar.appendChild(back);
      bar.appendChild(prev);
      bar.appendChild(next);
      bar.appendChild(label);
      const grid = document.createElement('div');
      grid.className = 'compare-grid';
      const left = document.createElement('div');
      left.className = 'compare-col';
      const right = document.createElement('div');
      right.className = 'compare-col';
      fillCompareColumn(left, '原题', pair.original, false);
      fillCompareColumn(right, '变式', pair.variant, true);
      grid.appendChild(left);
      grid.appendChild(right);
      questions.appendChild(bar);
      questions.appendChild(grid);
      questions.hidden = false;
    }}
    async function openVariantCompare(paperId) {{
      result.textContent = '正在读取变式对照…';
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(paperId) + '/variant-comparison');
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        compareState = {{ pairs: data.pairs || [], index: 0, paperId: paperId }};
        const title = (data.variant_paper && data.variant_paper.title) || (data.paper && data.paper.title) || '变式试卷';
        result.textContent = title + ' · 左右对照原题和变式。';
        renderComparePair();
      }} catch (err) {{
        result.textContent = '读取变式对照失败: ' + err.message;
      }}
    }}
    async function listVariantPapers() {{
      document.body.classList.remove('viewing-paper', 'has-paper-masthead', 'kp-only-missing');
      result.classList.remove('paper-view');
      compareState = null;
      btnCompareVariants.disabled = true;
      result.textContent = '正在读取变式试卷…';
      try {{
        const res = await fetch('/api/exam-bank/variant-papers');
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const rows = data.papers || [];
        result.textContent = rows.length ? ('已保存 ' + rows.length + ' 套变式试卷。点击名称逐题对照。') : '还没有整卷变式。请先打开一套试卷，使用「整卷题型变式」。';
        questions.innerHTML = rows.map(function(p) {{
          const done = (p.ready_count || 0) + '/' + (p.question_count || 0);
          return '<article class="q-card paper-card">' +
            '<div class="q-meta"><span class="chip">' + esc(p.paper_code || '') + '</span>' +
            '<span class="chip">已生成 ' + esc(done) + '</span>' +
            '<span class="chip">' + (p.status === 'complete' ? '已完成' : '未完成') + '</span></div>' +
            '<div class="paper-title rich-content" data-compare-paper="' + esc(p.source_paper_id) +
            '" role="button" tabindex="0">' + esc(p.title || '') + '</div></article>';
        }}).join('') || '<p>还没有整卷变式。</p>';
        questions.hidden = false;
      }} catch (err) {{
        result.textContent = '读取变式试卷失败: ' + err.message;
      }} finally {{
        btnCompareVariants.disabled = false;
      }}
    }}
    btnCompareVariants.addEventListener('click', () => listVariantPapers());
    async function deleteBankPaper(paperId, title, btn) {{
      const label = title || '该试卷';
      if (!paperId) return;
      if (!confirm('确定删除试卷「' + label + '」及其全部题目、配图和答卷记录？此操作不可恢复。')) return;
      if (btn) btn.disabled = true;
      result.textContent = '正在删除试卷…';
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(paperId), {{
          method: 'DELETE',
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const n = data.question_count != null ? data.question_count : 0;
        await listBankPapers('已删除试卷「' + (data.title || label) + '」及 ' + n + ' 道题目。');
      }} catch (err) {{
        result.textContent = '删除试卷失败: ' + err.message;
        if (btn) btn.disabled = false;
      }}
    }}
    async function openBankPaper(paperId) {{
      paperListSeq += 1;
      btnListPapers.disabled = true;
      analysis.innerHTML = '';
      analysis.hidden = true;
      result.textContent = '正在读取试卷并渲染题目…';
      try {{
        const catalogReady = window.QuestionPlane && window.QuestionPlane.refresh
          ? window.QuestionPlane.refresh()
          : Promise.resolve();
        const deepseekReady = refreshDeepseekLessons();
        loadKpCatalog().catch(() => {{}});
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(paperId) + '/preview');
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const paper = data.paper || {{}};
        document.body.classList.remove('kp-only-missing');
        document.body.classList.add('viewing-paper');
        result.classList.remove('paper-view');
        result.textContent = '已打开试卷，可在题目上方使用「打印试卷」。';
        renderQuestions(data, paper);
        const bar = document.getElementById('paperPreviewBar');
        if (bar) bar.scrollIntoView({{ behavior: 'smooth', block: 'start' }});
        Promise.all([catalogReady, deepseekReady]).then(function() {{
          if (!document.body.classList.contains('viewing-paper')) return;
          if (!lastPreviewData || lastPreviewData !== data) return;
          renderQuestions(data, paper);
        }}).catch(function() {{}});
      }} catch (err) {{
        document.body.classList.remove('viewing-paper', 'has-paper-masthead', 'kp-only-missing');
        result.classList.remove('paper-view');
        result.textContent = '读取试卷失败: ' + err.message;
        questions.innerHTML = '';
      }} finally {{
        btnListPapers.disabled = false;
      }}
    }}
    function nextVariantMath(source, from) {{
      let best = -1;
      let kind = '';
      function consider(index, name) {{
        if (index >= 0 && (best < 0 || index < best)) {{
          best = index;
          kind = name;
        }}
      }}
      consider(source.indexOf('$$', from), 'display');
      consider(source.indexOf('\\\\[', from), 'bracket');
      consider(source.indexOf('\\\\(', from), 'paren');
      consider(source.indexOf('\\\\begin{{', from), 'begin');
      const dollar = source.indexOf('$', from);
      if (dollar >= 0 && !source.startsWith('$$', dollar)) consider(dollar, 'dollar');
      if (best < 0) return null;
      if (kind === 'display') {{
        const end = source.indexOf('$$', best + 2);
        if (end < 0) return null;
        return {{ start: best, end: end + 2, tex: source.slice(best + 2, end), display: true }};
      }}
      if (kind === 'bracket') {{
        const end = source.indexOf('\\\\]', best + 2);
        if (end < 0) return null;
        return {{ start: best, end: end + 2, tex: source.slice(best + 2, end), display: true }};
      }}
      if (kind === 'paren') {{
        const end = source.indexOf('\\\\)', best + 2);
        if (end < 0) return null;
        return {{ start: best, end: end + 2, tex: source.slice(best + 2, end), display: false }};
      }}
      if (kind === 'begin') {{
        const open = source.indexOf('}}', best + 7);
        if (open < 0) return null;
        const name = source.slice(best + 7, open);
        const close = '\\\\end{{' + name + '}}';
        const end = source.indexOf(close, open);
        if (end < 0) return null;
        return {{ start: best, end: end + close.length, tex: source.slice(best, end + close.length), display: false }};
      }}
      let end = best + 1;
      while (end < source.length) {{
        if (source[end] === '\\\\') {{ end += 2; continue; }}
        if (source[end] === '$') break;
        if (source[end] === '\\n') return null;
        end += 1;
      }}
      if (end >= source.length || source[end] !== '$') return null;
      return {{ start: best, end: end + 1, tex: source.slice(best + 1, end), display: false }};
    }}
    function normalizeVariantMath(text) {{
      let value = String(text || '');
      value = value.replace(/\\\\n(?![a-zA-Z])/g, '\\n');
      value = value.replace(/\\$([^$]+)\\$/g, function(match, body) {{
        if (body.indexOf('\\\\begin') >= 0) return match;
        const cleaned = body.replace(/\\\\\\\\/g, ' ').replace(/\\n+/g, ' ');
        return '$' + cleaned + '$';
      }});
      return value;
    }}
    function renderDollarMath(text) {{
      const root = document.createElement('div');
      const source = normalizeVariantMath(String(text || ''));
      let cursor = 0;
      while (cursor < source.length) {{
        const found = nextVariantMath(source, cursor);
        if (!found || found.end <= cursor) {{
          root.appendChild(document.createTextNode(source.slice(cursor)));
          break;
        }}
        if (found.start > cursor) {{
          root.appendChild(document.createTextNode(source.slice(cursor, found.start)));
        }}
        const node = document.createElement(found.display ? 'div' : 'span');
        if (window.katex) {{
          window.katex.render(found.tex.trim(), node, {{ throwOnError: false, displayMode: found.display, output: 'html' }});
        }} else {{
          node.textContent = source.slice(found.start, found.end);
        }}
        root.appendChild(node);
        cursor = found.end;
      }}
      return root;
    }}
    function appendRewriteMath(parent, title, text) {{
      const heading = document.createElement('h4');
      heading.textContent = title;
      parent.appendChild(heading);
      parent.appendChild(renderDollarMath(text));
    }}
    function showVariant(card, data) {{
      let panel = card.querySelector('.variant-panel');
      if (!panel) {{
        panel = document.createElement('div');
        panel.className = 'rewrite-panel variant-panel q-block no-print';
        card.appendChild(panel);
      }}
      panel.hidden = false;
      panel.replaceChildren();
      if (!data.supported) {{
        const heading = document.createElement('h4');
        heading.textContent = '题型变式';
        const message = document.createElement('p');
        message.textContent = data.message || '这道题暂时不能生成变式。';
        panel.appendChild(heading);
        panel.appendChild(message);
        return;
      }}
      const title = document.createElement('h4');
      title.textContent = '变式模拟题';
      panel.appendChild(title);
      const point = document.createElement('p');
      point.appendChild(document.createTextNode('考点：'));
      const pointMath = renderDollarMath(data.point || '');
      while (pointMath.firstChild) point.appendChild(pointMath.firstChild);
      panel.appendChild(point);
      const essence = document.createElement('p');
      const essenceMath = renderDollarMath(data.essence || '');
      while (essenceMath.firstChild) essence.appendChild(essenceMath.firstChild);
      panel.appendChild(essence);
      const axis = document.createElement('p');
      axis.textContent = '变式方式：' + (data.axis || '数据');
      panel.appendChild(axis);
      if ((data.changes || []).length) {{
        const list = document.createElement('ul');
        data.changes.forEach(function(line) {{
          const item = document.createElement('li');
          const math = renderDollarMath(line);
          while (math.firstChild) item.appendChild(math.firstChild);
          list.appendChild(item);
        }});
        panel.appendChild(list);
      }}
      appendRewriteMath(panel, '题干', data.stem_md || '');
      if ((data.options || []).length) {{
        const optionsHeading = document.createElement('h4');
        optionsHeading.textContent = '选项';
        panel.appendChild(optionsHeading);
        data.options.forEach(function(opt) {{
          const row = document.createElement('div');
          row.className = 'rewrite-opt';
          row.appendChild(document.createTextNode((opt.label || '') + '. '));
          const math = renderDollarMath(opt.content_md || '');
          while (math.firstChild) row.appendChild(math.firstChild);
          panel.appendChild(row);
        }});
      }}
      const answerHeading = document.createElement('h4');
      answerHeading.textContent = '【答案】';
      panel.appendChild(answerHeading);
      panel.appendChild(renderDollarMath(String(data.answer || '')));
      appendRewriteMath(panel, '【分析】', data.analysis_md || '');
      appendRewriteMath(panel, '【详解】', data.solution_md || '');
    }}
    const deepseekLessons = {{}};
    async function refreshDeepseekLessons() {{
      try {{
        const res = await fetch('/api/exam-bank/deepseek-animations', {{ cache: 'no-store' }});
        const data = await readJson(res);
        if (!res.ok) return deepseekLessons;
        const incoming = data.lessons || {{}};
        Object.keys(incoming).forEach(function(id) {{
          if (incoming[id] && incoming[id].href) deepseekLessons[id] = incoming[id];
        }});
      }} catch (err) {{
        return deepseekLessons;
      }}
      return deepseekLessons;
    }}
    function openDeepseekLesson(lesson) {{
      if (!lesson || !lesson.href) return;
      if (window.QuestionPlane && window.QuestionPlane.openHref) {{
        window.QuestionPlane.openHref(lesson.title || 'DeepSeek 解题动画', lesson.href);
      }} else {{
        window.open(lesson.href, '_blank');
      }}
    }}
    function ensureDeepseekPlayButton(generateBtn, questionId, questionNo) {{
      const row = generateBtn.parentElement;
      if (!row || row.querySelector('[data-ds-play="' + questionId + '"]')) return;
      const play = document.createElement('button');
      play.type = 'button';
      play.className = 'vs-open';
      play.setAttribute('data-ds-play', questionId);
      play.setAttribute('data-ds-no', questionNo);
      play.textContent = '演示deepseek解题动画';
      row.insertBefore(play, generateBtn);
    }}
    function playDeepseekAnimation(btn) {{
      const questionId = btn.getAttribute('data-ds-play') || '';
      const questionNo = btn.getAttribute('data-ds-no') || '';
      const lesson = deepseekLessons[questionId];
      if (!lesson || !lesson.href) {{
        result.textContent = '第 ' + questionNo + ' 题还没有保存的 DeepSeek 解题动画。请先生成。';
        return;
      }}
      openDeepseekLesson(lesson);
      result.textContent = '正在演示第 ' + questionNo + ' 题已保存的 DeepSeek 解题动画。';
    }}
    async function deepseekAnimation(btn) {{
      const questionId = btn.getAttribute('data-ds-anim') || '';
      const questionNo = btn.getAttribute('data-ds-no') || '';
      if (!questionId || btn.disabled) return;
      btn.disabled = true;
      btn.textContent = '正在调用 DeepSeek…';
      result.textContent = '正在调用 DeepSeek 生成第 ' + questionNo + ' 题的解题动画…';
      try {{
        const res = await fetch('/api/exam-bank/questions/' + encodeURIComponent(questionId) + '/deepseek-animation', {{
          method: 'POST',
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || data.message || '生成失败');
        if (!data.supported || !data.href) throw new Error(data.message || '生成失败');
        deepseekLessons[questionId] = {{
          title: data.title || 'DeepSeek 解题动画',
          href: data.href,
        }};
        ensureDeepseekPlayButton(btn, questionId, questionNo);
        openDeepseekLesson(deepseekLessons[questionId]);
        result.textContent = '第 ' + questionNo + ' 题的 DeepSeek 解题动画已保存。之后点「演示deepseek解题动画」即可重复观看。';
      }} catch (err) {{
        result.textContent = 'DeepSeek 解题动画失败: ' + err.message;
        alert('DeepSeek 解题动画失败: ' + err.message);
      }} finally {{
        btn.disabled = false;
        btn.textContent = '生成deepseek动画';
      }}
    }}
    async function generateVariant(btn) {{
      const card = btn.closest('article');
      const questionId = btn.getAttribute('data-variant') || '';
      if (!card || !questionId) return null;
      btn.disabled = true;
      btn.textContent = '正在生成变式…';
      try {{
        const res = await fetch('/api/exam-bank/questions/' + encodeURIComponent(questionId) + '/variant', {{
          method: 'POST',
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        showVariant(card, data);
        btn.dataset.loaded = '1';
        btn.dataset.variantOk = data.supported ? '1' : '0';
        variantCache.set(questionId, data);
        btn.textContent = '收起变式';
        return data;
      }} catch (err) {{
        showVariant(card, {{ supported: false, message: '变式失败: ' + err.message }});
        btn.dataset.variantOk = '0';
        btn.textContent = '题型变式';
        return null;
      }} finally {{
        btn.disabled = false;
      }}
    }}
    async function variantQuestion(btn) {{
      const card = btn.closest('article');
      const questionId = btn.getAttribute('data-variant') || '';
      if (!card || !questionId) return;
      const panel = card.querySelector('.variant-panel');
      if (panel && !panel.hidden && btn.dataset.loaded === '1') {{
        panel.hidden = true;
        btn.textContent = '题型变式';
        return;
      }}
      await generateVariant(btn);
    }}
    let paperVariantRunning = false;
    const variantCache = new Map();
    async function persistVariant(paperId, questionId, data) {{
      if (!paperId || !questionId || !data) return;
      const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(paperId) + '/variant-questions', {{
        method: 'POST',
        headers: {{ 'Content-Type': 'application/json' }},
        body: JSON.stringify({{ question_id: questionId, variant: data }}),
      }});
      const saved = await readJson(res);
      if (!res.ok) throw new Error(saved.detail || '保存变式失败');
    }}
    async function variantWholePaper(btn) {{
      const buttons = Array.from(questions.querySelectorAll('article [data-variant]'));
      if (!buttons.length || paperVariantRunning) return;
      const openCount = buttons.filter(function(item) {{
        const panel = item.closest('article').querySelector('.variant-panel');
        return panel && !panel.hidden;
      }}).length;
      if (openCount === buttons.length) {{
        buttons.forEach(function(item) {{
          const panel = item.closest('article').querySelector('.variant-panel');
          if (panel) panel.hidden = true;
          item.textContent = '题型变式';
        }});
        btn.textContent = '整卷题型变式';
        return;
      }}
      paperVariantRunning = true;
      btn.disabled = true;
      const paperId = btn.getAttribute('data-paper-id') || '';
      let saveErrors = 0;
      try {{
        for (let i = 0; i < buttons.length; i += 1) {{
          const item = buttons[i];
          const questionId = item.getAttribute('data-variant') || '';
          btn.textContent = '正在生成整卷变式 ' + (i + 1) + '/' + buttons.length + '…';
          const card = item.closest('article');
          const panel = card.querySelector('.variant-panel');
          let data = null;
          if (item.dataset.loaded === '1' && panel && variantCache.has(questionId)) {{
            panel.hidden = false;
            item.textContent = '收起变式';
            data = variantCache.get(questionId);
          }} else {{
            card.scrollIntoView({{ block: 'nearest' }});
            data = await generateVariant(item);
          }}
          if (!data) continue;
          try {{
            await persistVariant(paperId, questionId, data);
          }} catch (err) {{
            saveErrors += 1;
          }}
        }}
      }} finally {{
        paperVariantRunning = false;
        btn.disabled = false;
      }}
      const missed = buttons.filter(function(item) {{ return item.dataset.variantOk !== '1'; }}).length;
      btn.textContent = missed ? ('收起整卷变式（' + missed + ' 题未生成）') : '收起整卷变式';
      if (saveErrors) {{
        result.textContent = '整卷变式已显示，有 ' + saveErrors + ' 题未能写入变式试卷。';
      }} else if (paperId) {{
        result.textContent = '整卷变式已保存。可点「对比变式试卷」逐题对照。';
      }}
    }}
    questions.addEventListener('click', (ev) => {{
      const paperVariants = ev.target.closest('#btnPaperVariants');
      if (paperVariants && questions.contains(paperVariants)) {{
        ev.preventDefault();
        ev.stopPropagation();
        variantWholePaper(paperVariants);
        return;
      }}
      const studyBtn = ev.target.closest('[data-study]');
      if (studyBtn && questions.contains(studyBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        const questionId = studyBtn.getAttribute('data-study') || '';
        if (questionId) location.href = '/paper-study?question_id=' + encodeURIComponent(questionId);
        return;
      }}
      const variantBtn = ev.target.closest('[data-variant]');
      if (variantBtn && questions.contains(variantBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        variantQuestion(variantBtn);
        return;
      }}
      const dsPlay = ev.target.closest('[data-ds-play]');
      if (dsPlay && questions.contains(dsPlay)) {{
        ev.preventDefault();
        ev.stopPropagation();
        playDeepseekAnimation(dsPlay);
        return;
      }}
      const dsAnim = ev.target.closest('[data-ds-anim]');
      if (dsAnim && questions.contains(dsAnim)) {{
        ev.preventDefault();
        ev.stopPropagation();
        deepseekAnimation(dsAnim);
        return;
      }}
      const planeEdit = ev.target.closest('[data-plane-edit]');
      if (planeEdit && questions.contains(planeEdit)) {{
        ev.preventDefault();
        ev.stopPropagation();
        window.open('/plane-editor?question=' + encodeURIComponent(planeEdit.getAttribute('data-plane-edit') || ''), '_blank');
        return;
      }}
      const printBtn = ev.target.closest('#btnPrintPaper');
      if (printBtn && questions.contains(printBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        printBtn.disabled = true;
        waitForPrintImages().finally(function() {{
          printBtn.disabled = false;
          window.print();
        }});
        return;
      }}
      const backBtn = ev.target.closest('#btnBackPapers');
      if (backBtn && questions.contains(backBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        listBankPapers();
        return;
      }}
      const deleteBtn = ev.target.closest('[data-delete-paper]');
      if (deleteBtn && questions.contains(deleteBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        deleteBankPaper(
          deleteBtn.getAttribute('data-paper-id'),
          deleteBtn.getAttribute('data-paper-title') || '',
          deleteBtn
        );
        return;
      }}
      const uploadBtn = ev.target.closest('[data-upload-sheet]');
      if (uploadBtn && questions.contains(uploadBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        openSheetDialog(
          uploadBtn.getAttribute('data-paper-id'),
          uploadBtn.getAttribute('data-paper-title') || ''
        );
        return;
      }}
      const uploadBtn2 = ev.target.closest('[data-upload-sheet-v2]');
      if (uploadBtn2 && questions.contains(uploadBtn2)) {{
        ev.preventDefault();
        ev.stopPropagation();
        openSheetDialog2(
          uploadBtn2.getAttribute('data-paper-id'),
          uploadBtn2.getAttribute('data-paper-title') || ''
        );
        return;
      }}
      const vsBtn = ev.target.closest('[data-vs-index]');
      if (vsBtn && questions.contains(vsBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        const idx = Number(vsBtn.getAttribute('data-vs-index'));
        const q = ((lastPreviewData && lastPreviewData.questions) || [])[idx];
        if (q && window.VisualSolve) window.VisualSolve.open(q);
        return;
      }}
      const autoLinkBtn = ev.target.closest('[data-kp-autolink]');
      if (autoLinkBtn && questions.contains(autoLinkBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        const paperId = autoLinkBtn.getAttribute('data-paper-id') || '';
        autoLinkBtn.disabled = true;
        result.textContent = '正在根据分析和详解为本卷未标注题目关联知识点…';
        fetch('/api/exam-bank/papers/auto-link-knowledge?paper_id=' + encodeURIComponent(paperId), {{
          method: 'POST'
        }}).then(async res => {{
          const data = await readJson(res);
          if (!res.ok) throw new Error((data && data.detail) || JSON.stringify(data));
          result.textContent = '本卷已关联 ' + (data.linked || 0) + ' 道题，跳过已关联 ' +
            (data.skipped || 0) + ' 道。仍可手动修改知识点。';
          if (paperId) await openBankPaper(paperId);
        }}).catch(err => {{
          result.textContent = '自动关联知识点失败: ' + err.message;
          autoLinkBtn.disabled = false;
        }});
        return;
      }}
      const kpFilterBtn = ev.target.closest('[data-kp-filter]');
      if (kpFilterBtn && questions.contains(kpFilterBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        const onlyMissing = document.body.classList.toggle('kp-only-missing');
        kpFilterBtn.textContent = onlyMissing ? '显示全部题目' : '只看未标注';
        return;
      }}
      const kpBtn = ev.target.closest('[data-kp-btn]');
      if (kpBtn && questions.contains(kpBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        openKpDialog(kpBtn.getAttribute('data-question-id'));
        return;
      }}
      const cwBtn = ev.target.closest('[data-cw-btn]');
      if (cwBtn && questions.contains(cwBtn)) {{
        ev.preventDefault();
        ev.stopPropagation();
        const codes = (cwBtn.getAttribute('data-cw-codes') || '').split(',').filter(Boolean);
        if (window.KnowledgeCourseware) {{
          window.KnowledgeCourseware.openForCodes(codes, '本题相关知识点课件').catch(function(err) {{
            alert('加载课件失败: ' + err.message);
          }});
        }}
        return;
      }}
      const compareNav = ev.target.closest('[data-compare-nav]');
      if (compareNav && questions.contains(compareNav) && compareState) {{
        ev.preventDefault();
        ev.stopPropagation();
        const action = compareNav.getAttribute('data-compare-nav');
        if (action === 'back') listVariantPapers();
        else if (action === 'prev') {{ compareState.index -= 1; renderComparePair(); }}
        else if (action === 'next') {{ compareState.index += 1; renderComparePair(); }}
        return;
      }}
      const compareTitle = ev.target.closest('[data-compare-paper]');
      if (compareTitle && questions.contains(compareTitle)) {{
        ev.preventDefault();
        ev.stopPropagation();
        openVariantCompare(compareTitle.getAttribute('data-compare-paper'));
        return;
      }}
      if (ev.target.closest('[data-paper-meta]')) return;
      const title = ev.target.closest('.paper-title[data-paper-id]');
      if (!title || !questions.contains(title)) return;
      openBankPaper(title.getAttribute('data-paper-id'));
    }});
    questions.addEventListener('keydown', (ev) => {{
      if (ev.target.closest('[data-paper-meta]')) return;
      if (ev.key !== 'Enter' && ev.key !== ' ') return;
      const title = ev.target.closest('.paper-title[data-paper-id]');
      if (!title || !questions.contains(title)) return;
      ev.preventDefault();
      openBankPaper(title.getAttribute('data-paper-id'));
    }});
    questions.addEventListener('input', (ev) => {{
      if (!ev.target || ev.target.id !== 'paperListKeyword' || !questions.contains(ev.target)) return;
      clearTimeout(paperListKeywordTimer);
      paperListKeywordTimer = setTimeout(() => listBankPapers(), 250);
    }});
    questions.addEventListener('change', async (ev) => {{
      const listFilter = ev.target.closest('#paperListProvince, #paperListGaokao, #paperListSemester, #paperListExamType');
      if (listFilter && questions.contains(listFilter)) {{
        listBankPapers();
        return;
      }}
      const sel = ev.target.closest('select[data-paper-meta]');
      if (!sel || !questions.contains(sel)) return;
      const paperId = sel.getAttribute('data-paper-id');
      const field = sel.getAttribute('data-field');
      const value = sel.value;
      const body = {{}};
      body[field] = value;
      sel.disabled = true;
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(paperId), {{
          method: 'PATCH',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify(body),
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const label = PAPER_META_LABELS[field] || '试卷属性';
        result.textContent = '已保存' + label + '：' + (value || '未选');
      }} catch (err) {{
        result.textContent = '保存试卷属性失败: ' + err.message;
      }} finally {{
        sel.disabled = false;
      }}
    }});
    const kpDialog = document.getElementById('kpDialog');
    const kpList = document.getElementById('kpList');
    const kpFilter = document.getElementById('kpFilter');
    const kpSemester = document.getElementById('kpSemester');
    let kpQuestionId = '';
    let kpCatalog = [];
    let kpCatalogPromise = null;
    let kpSelected = new Set();
    async function loadKpCatalog() {{
      if (kpCatalog.length) return kpCatalog;
      if (!kpCatalogPromise) {{
        kpCatalogPromise = fetch('/api/exam-bank/knowledge-points')
          .then(async res => {{
            const data = await readJson(res);
            if (!res.ok) throw new Error((data && data.detail) || JSON.stringify(data));
            kpCatalog = data.knowledge_points || [];
            return kpCatalog;
          }})
          .catch(err => {{
            kpCatalogPromise = null;
            throw err;
          }});
      }}
      return kpCatalogPromise;
    }}
    function updateKpHint() {{
      document.getElementById('kpHint').textContent =
        '已选 ' + kpSelected.size + ' 个。从课标知识点中勾选，可多选。';
    }}
    function fillSemesterOptions() {{
      const current = kpSemester.value;
      const sems = [...new Set(kpCatalog.map(item => item.semester).filter(Boolean))];
      kpSemester.innerHTML = '<option value="">全部学期</option>' +
        sems.map(s => '<option value="' + esc(s) + '">' + esc(s) + '</option>').join('');
      if ([...kpSemester.options].some(opt => opt.value === current)) kpSemester.value = current;
    }}
    function visibleCatalog() {{
      const q = (kpFilter.value || '').trim().toLowerCase();
      const sem = kpSemester.value;
      return kpCatalog.filter(item => {{
        if (sem && item.semester !== sem) return false;
        if (!q) return true;
        const blob = [item.code, item.semester, item.major_category, item.minor_category, item.description]
          .join(' ').toLowerCase();
        return blob.includes(q);
      }});
    }}
    function renderKpList() {{
      updateKpHint();
      if (!kpCatalog.length) {{
        kpList.innerHTML = '<p class="summary">知识点字典为空，请先到 <a href="/knowledge">维护页</a> 导入课标。</p>';
        return;
      }}
      const shown = visibleCatalog();
      if (!shown.length) {{
        kpList.innerHTML = '<p class="summary">没有匹配的知识点。</p>';
        return;
      }}
      let html = '';
      let lastSem = null;
      shown.forEach(item => {{
        if (item.semester !== lastSem) {{
          lastSem = item.semester;
          html += '<div class="kp-group">' + esc(item.semester || '未分学期') + '</div>';
        }}
        const id = 'kp-' + esc(item.code);
        html += '<div class="kp-item"><input type="checkbox" id="' + id + '" value="' +
          esc(item.code) + '"' + (kpSelected.has(item.code) ? ' checked' : '') +
          ' /><label for="' + id + '"><strong>' + esc(item.code) + '</strong>' +
          '<div class="muted">' +
          esc([item.major_category, item.minor_category || item.description].filter(Boolean).join(' · ')) +
          '</div></label></div>';
      }});
      kpList.innerHTML = html;
    }}
    function closeKpDialog() {{
      kpDialog.hidden = true;
      kpQuestionId = '';
    }}
    async function openKpDialog(questionId) {{
      kpQuestionId = questionId;
      kpDialog.hidden = false;
      kpFilter.value = '';
      kpSemester.value = '';
      kpList.innerHTML = '<p class="summary">正在从 knowledge_points 加载…</p>';
      const current = ((lastPreviewData && lastPreviewData.questions) || [])
        .find(q => q.question_id === questionId);
      kpSelected = new Set((current && current.knowledge_points || []).map(k => k.code));
      try {{
        if (kpCatalog.length) {{
          fillSemesterOptions();
          renderKpList();
          return;
        }}
        kpList.innerHTML = '<p class="summary">正在从 knowledge_points 加载…</p>';
        await loadKpCatalog();
        fillSemesterOptions();
        renderKpList();
      }} catch (err) {{
        kpList.innerHTML = '<p class="summary">加载失败: ' + esc(err.message) + '</p>';
      }}
    }}
    document.getElementById('kpBackdrop').addEventListener('click', closeKpDialog);
    document.getElementById('kpCancel').addEventListener('click', closeKpDialog);
    kpFilter.addEventListener('input', renderKpList);
    kpSemester.addEventListener('change', renderKpList);
    kpList.addEventListener('change', (ev) => {{
      const el = ev.target;
      if (!el || el.type !== 'checkbox') return;
      if (el.checked) kpSelected.add(el.value);
      else kpSelected.delete(el.value);
      updateKpHint();
    }});
    document.getElementById('kpSave').addEventListener('click', async () => {{
      if (!kpQuestionId) return;
      const codes = [...kpSelected];
      const btn = document.getElementById('kpSave');
      btn.disabled = true;
      try {{
        const res = await fetch('/api/exam-bank/questions/' + encodeURIComponent(kpQuestionId) + '/knowledge-points', {{
          method: 'PUT',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{ codes }}),
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const saved = data.knowledge_points || [];
        if (lastPreviewData && lastPreviewData.questions) {{
          lastPreviewData.questions.forEach(q => {{
            if (q.question_id === kpQuestionId) {{
              q.knowledge_points = saved;
              q.knowledge_codes = saved.map(k => k.code);
            }}
          }});
        }}
        applyKpVisual(kpQuestionId, saved);
        closeKpDialog();
      }} catch (err) {{
        document.getElementById('kpHint').textContent = '保存失败: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
    const sheetDialog = document.getElementById('sheetDialog');
    const sheetFiles = document.getElementById('sheetFiles');
    const sheetThumbs = document.getElementById('sheetThumbs');
    const sheetResult = document.getElementById('sheetResult');
    const sheetHistory = document.getElementById('sheetHistory');
    let sheetPaperId = '';
    let sheetPaperTitle = '';
    let sheetObjectUrls = [];
    function statusLabel(st) {{
      if (st === 'missing') return '未识别';
      if (st === 'needs_review') return '待复核';
      return '已评分';
    }}
    function closeSheetDialog() {{
      sheetDialog.hidden = true;
      sheetPaperId = '';
      sheetFiles.value = '';
      sheetObjectUrls.forEach(u => URL.revokeObjectURL(u));
      sheetObjectUrls = [];
      sheetThumbs.innerHTML = '';
    }}
    function renderSheetThumbs() {{
      sheetObjectUrls.forEach(u => URL.revokeObjectURL(u));
      sheetObjectUrls = [];
      const files = Array.from(sheetFiles.files || []);
      sheetThumbs.innerHTML = files.map(file => {{
        const url = URL.createObjectURL(file);
        sheetObjectUrls.push(url);
        return '<img src="' + url + '" alt="' + esc(file.name) + '" />';
      }}).join('');
    }}
    function renderSheetReport(data) {{
      const items = data.items || [];
      const engine = data.ocr_engine ? '识别引擎 ' + data.ocr_engine + '。' : '';
      let html = '<p class="sheet-score">得分 ' + esc(data.total_score) +
        ' / ' + esc(data.max_score) +
        ' · 对 ' + esc(data.correct_count) +
        ' / ' + esc(data.question_count) +
        ' 题</p>';
      html += '<p class="summary">' + engine +
        '已识别 ' + esc(data.recognized_count) +
        ' 题。未识别 ' + esc(data.missing_count) +
        ' 题，待复核 ' + esc(data.needs_review_count) +
        ' 题。可改识别结果后点「按修改重评」。</p>';
      html += '<table class="sheet-table"><thead><tr>' +
        '<th>题</th><th>题型</th><th>识别答案</th><th>标准答案</th><th>结果</th><th>分</th>' +
        '</tr></thead><tbody>';
      html += items.map(item => {{
        const cls = item.status === 'missing'
          ? 'sheet-warn'
          : (item.is_correct ? 'sheet-ok' : (item.status === 'needs_review' ? 'sheet-warn' : 'sheet-bad'));
        const resultText = item.status === 'missing'
          ? '未识别'
          : ((item.is_correct ? '正确' : '错误') + ' · ' + statusLabel(item.status));
        return '<tr><td>' + esc(item.question_no) + '</td><td>' + esc(item.type_label || item.type_code) +
          '</td><td><input data-sheet-no="' + esc(item.question_no) + '" value="' +
          esc(item.student_answer || '') + '" /></td><td class="sheet-answer">' +
          (item.expected_answer_html || esc(item.expected_answer || '')) +
          '</td><td class="' + cls + '">' + resultText + '</td><td>' +
          esc(item.score) + '/' + esc(item.max_score) + '</td></tr>';
      }}).join('');
      html += '</tbody></table>';
      const remediation = data.remediation || [];
      if (remediation.length) {{
        html += '<div class="sheet-remediation"><p><strong>补救路径</strong>：分数只是起点。先按错题知识点补公式，再练同类题。</p>';
        html += remediation.map(item => {{
          const formulas = (item.formulas || []).map(row => row.title || row.formula_code).filter(Boolean).join('、');
          const questions = (item.questions || []).length;
          return '<p>' + esc(item.text || ('第 ' + item.question_no + ' 题错在' + (item.knowledge_label || '未标注知识点'))) +
            (formulas ? ' 公式：' + esc(formulas) + '。' : '') +
            (questions ? ' 可练 ' + esc(questions) + ' 道同类题。' : '') +
            (item.knowledge_code ? ' <a href="/formula-daily?today=1&type=dictation&count=3&codes=' + encodeURIComponent(item.knowledge_code) + '">先默写公式</a> · <a href="/practice?today=1&code=' + encodeURIComponent(item.knowledge_code) + '">再练同类题</a>' : '') +
            '</p>';
        }}).join('');
        html += '</div>';
      }}
      if (data.ocr_text) {{
        html += '<details><summary>OCR 原文</summary><pre>' + esc(data.ocr_text).slice(0, 4000) + '</pre></details>';
      }}
      sheetResult.innerHTML = html;
      document.getElementById('sheetRegrade').hidden = !items.length;
    }}
    async function loadSheetHistory() {{
      if (!sheetPaperId) return;
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId) + '/answer-sheets');
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const rows = data.sheets || [];
        if (!rows.length) {{
          sheetHistory.textContent = '本题还没有评分记录。';
          return;
        }}
        sheetHistory.innerHTML = '最近评分：' + rows.slice(0, 5).map(row => {{
          const who = row.student_name || '未署名';
          const when = String(row.created_at || '').replace('T', ' ').slice(0, 16);
          return esc(who) + ' ' + esc(row.total_score) + '/' + esc(row.max_score) +
            (when ? ' · ' + esc(when) : '');
        }}).join('；');
      }} catch (err) {{
        sheetHistory.textContent = '暂无法读取评分记录。';
      }}
    }}
    async function openSheetDialog(paperId, title) {{
      sheetPaperId = paperId || '';
      sheetPaperTitle = title || '';
      if (!sheetPaperId) return;
      document.getElementById('sheetTitle').textContent = '上传答卷评分 · ' + (sheetPaperTitle || '试卷');
      document.getElementById('sheetStudent').value = '';
      sheetFiles.value = '';
      sheetResult.innerHTML = '';
      document.getElementById('sheetRegrade').hidden = true;
      renderSheetThumbs();
      sheetDialog.hidden = false;
      try {{
        const res = await fetch('/api/exam-bank/ocr-status');
        const data = await readJson(res);
        const engines = (data.engines || []).join('、') || '未安装';
        const extra = [
          data.page_model ? '整页 ' + data.page_model : '',
          data.formula_model ? '填空 ' + data.formula_model : '',
          data.choice_vision ? '括号字母 ' + data.choice_vision : '括号字母需配置视觉模型密钥',
        ].filter(Boolean).join('；');
        document.getElementById('sheetHint').textContent =
          data.configured
            ? ('拍摄做完的试卷照片（可多张）。OCR：' + engines + '。' + extra + '。识别后与题库标准答案比对打分。')
            : '尚未安装 OCR。请安装 rapidocr-onnxruntime，或在 .env 配置 DASHSCOPE_API_KEY / OPENAI_API_KEY。';
      }} catch (err) {{
        document.getElementById('sheetHint').textContent = '无法检查 OCR 状态。';
      }}
      await loadSheetHistory();
    }}
    document.getElementById('sheetBackdrop').addEventListener('click', closeSheetDialog);
    document.getElementById('sheetClose').addEventListener('click', closeSheetDialog);
    document.getElementById('sheetPick').addEventListener('click', () => sheetFiles.click());
    sheetFiles.addEventListener('change', renderSheetThumbs);
    document.getElementById('sheetGrade').addEventListener('click', async () => {{
      if (!sheetPaperId) return;
      const files = Array.from(sheetFiles.files || []);
      if (!files.length) {{
        document.getElementById('sheetHint').textContent = '请先选择一张或多张答卷照片。';
        return;
      }}
      const btn = document.getElementById('sheetGrade');
      btn.disabled = true;
      document.getElementById('sheetHint').textContent = '正在识别照片并评分…';
      const fd = new FormData();
      const name = document.getElementById('sheetStudent').value.trim();
      if (name) fd.append('student_name', name);
      files.forEach(file => fd.append('files', file));
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId) + '/grade-sheet', {{
          method: 'POST',
          body: fd,
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        document.getElementById('sheetHint').textContent = data.persist_error
          ? ('已评分，但保存记录失败：' + data.persist_error)
          : '评分完成。';
        renderSheetReport(data);
        await loadSheetHistory();
      }} catch (err) {{
        document.getElementById('sheetHint').textContent = '评分失败: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
    document.getElementById('sheetRegrade').addEventListener('click', async () => {{
      if (!sheetPaperId) return;
      const answers = Array.from(document.querySelectorAll('[data-sheet-no]')).map(el => ({{
        no: Number(el.getAttribute('data-sheet-no')),
        answer: el.value,
      }}));
      const btn = document.getElementById('sheetRegrade');
      btn.disabled = true;
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId) + '/regrade-sheet', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{
            student_name: document.getElementById('sheetStudent').value.trim(),
            answers,
          }}),
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        document.getElementById('sheetHint').textContent = '已按修改后的答案重新评分。';
        renderSheetReport(data);
        await loadSheetHistory();
      }} catch (err) {{
        document.getElementById('sheetHint').textContent = '重评失败: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
    const sheetDialog2 = document.getElementById('sheetDialog2');
    const sheetFiles2 = document.getElementById('sheetFiles2');
    const sheetThumbs2 = document.getElementById('sheetThumbs2');
    const sheetResult2 = document.getElementById('sheetResult2');
    const sheetHistory2 = document.getElementById('sheetHistory2');
    let sheetPaperId2 = '';
    let sheetObjectUrls2 = [];
    function closeSheetDialog2() {{
      sheetDialog2.hidden = true;
      sheetPaperId2 = '';
      sheetFiles2.value = '';
      sheetObjectUrls2.forEach(u => URL.revokeObjectURL(u));
      sheetObjectUrls2 = [];
      sheetThumbs2.innerHTML = '';
    }}
    function renderSheetThumbs2() {{
      sheetObjectUrls2.forEach(u => URL.revokeObjectURL(u));
      sheetObjectUrls2 = [];
      const files = Array.from(sheetFiles2.files || []);
      sheetThumbs2.innerHTML = files.map(file => {{
        const url = URL.createObjectURL(file);
        sheetObjectUrls2.push(url);
        return '<img src="' + url + '" alt="' + esc(file.name) + '" />';
      }}).join('');
    }}
    function renderSheetReport2(data) {{
      const items = data.items || [];
      let html = '<p class="sheet-score">得分 ' + esc(data.total_score) +
        ' / ' + esc(data.max_score) +
        ' · 对 ' + esc(data.correct_count) +
        ' / ' + esc(data.question_count) +
        ' 题</p>';
      html += '<p class="summary">识别引擎 ' + esc(data.ocr_engine || 'paddleocr+pix2tex') +
        '。已识别 ' + esc(data.recognized_count) +
        ' 题。未识别 ' + esc(data.missing_count) +
        ' 题，待复核 ' + esc(data.needs_review_count) +
        ' 题。可改识别结果后点「按修改重评」。</p>';
      html += '<table class="sheet-table"><thead><tr>' +
        '<th>题</th><th>题型</th><th>识别答案</th><th>标准答案</th><th>结果</th><th>分</th>' +
        '</tr></thead><tbody>';
      html += items.map(item => {{
        const cls = item.status === 'missing'
          ? 'sheet-warn'
          : (item.is_correct ? 'sheet-ok' : (item.status === 'needs_review' ? 'sheet-warn' : 'sheet-bad'));
        const resultText = item.status === 'missing'
          ? '未识别'
          : ((item.is_correct ? '正确' : '错误') + ' · ' + statusLabel(item.status));
        return '<tr><td>' + esc(item.question_no) + '</td><td>' + esc(item.type_label || item.type_code) +
          '</td><td><input data-sheet2-no="' + esc(item.question_no) + '" value="' +
          esc(item.student_answer || '') + '" /></td><td class="sheet-answer">' +
          (item.expected_answer_html || esc(item.expected_answer || '')) +
          '</td><td class="' + cls + '">' + resultText + '</td><td>' +
          esc(item.score) + '/' + esc(item.max_score) + '</td></tr>';
      }}).join('');
      html += '</tbody></table>';
      const remediation2 = data.remediation || [];
      if (remediation2.length) {{
        html += '<div class="sheet-remediation"><p><strong>补救路径</strong>：分数只是起点。先按错题知识点补公式，再练同类题。</p>';
        html += remediation2.map(item => {{
          const formulas = (item.formulas || []).map(row => row.title || row.formula_code).filter(Boolean).join('、');
          const questions = (item.questions || []).length;
          return '<p>' + esc(item.text || ('第 ' + item.question_no + ' 题错在' + (item.knowledge_label || '未标注知识点'))) +
            (formulas ? ' 公式：' + esc(formulas) + '。' : '') +
            (questions ? ' 可练 ' + esc(questions) + ' 道同类题。' : '') +
            (item.knowledge_code ? ' <a href="/formula-daily?today=1&type=dictation&count=3&codes=' + encodeURIComponent(item.knowledge_code) + '">先默写公式</a> · <a href="/practice?today=1&code=' + encodeURIComponent(item.knowledge_code) + '">再练同类题</a>' : '') +
            '</p>';
        }}).join('');
        html += '</div>';
      }}
      if (data.ocr_text) {{
        html += '<details><summary>OCR 原文</summary><pre>' + esc(data.ocr_text).slice(0, 4000) + '</pre></details>';
      }}
      sheetResult2.innerHTML = html;
      document.getElementById('sheetRegrade2').hidden = !items.length;
    }}
    async function loadSheetHistory2() {{
      if (!sheetPaperId2) return;
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId2) + '/answer-sheets');
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        const rows = data.sheets || [];
        sheetHistory2.textContent = rows.length
          ? ('最近评分：' + rows.slice(0, 5).map(row => {{
            const who = row.student_name || '未署名';
            const when = String(row.created_at || '').replace('T', ' ').slice(0, 16);
            return esc(who) + ' ' + esc(row.total_score) + '/' + esc(row.max_score) +
              (when ? ' · ' + esc(when) : '');
          }}).join('；'))
          : '本题还没有评分记录。';
      }} catch (err) {{
        sheetHistory2.textContent = '暂无法读取评分记录。';
      }}
    }}
    async function openSheetDialog2(paperId, title) {{
      sheetPaperId2 = paperId || '';
      if (!sheetPaperId2) return;
      document.getElementById('sheetTitle2').textContent = '上传答卷评分2 · ' + (title || '试卷');
      document.getElementById('sheetStudent2').value = '';
      sheetFiles2.value = '';
      sheetResult2.innerHTML = '';
      document.getElementById('sheetRegrade2').hidden = true;
      renderSheetThumbs2();
      sheetDialog2.hidden = false;
      try {{
        const res = await fetch('/api/exam-bank/ocr-status-v2');
        const data = await readJson(res);
        document.getElementById('sheetHint2').textContent = data.ready
          ? ('PaddleOCR 做版面检测、中文和题号；pix2tex 识别公式区域。首次识别会下载模型，请稍候。')
          : '评分2尚未就绪。请安装 paddleocr 和 pix2tex。';
      }} catch (err) {{
        document.getElementById('sheetHint2').textContent = '无法检查评分2的识别组件。';
      }}
      await loadSheetHistory2();
    }}
    document.getElementById('sheetBackdrop2').addEventListener('click', closeSheetDialog2);
    document.getElementById('sheetClose2').addEventListener('click', closeSheetDialog2);
    document.getElementById('sheetPick2').addEventListener('click', () => sheetFiles2.click());
    sheetFiles2.addEventListener('change', renderSheetThumbs2);
    document.getElementById('sheetGrade2').addEventListener('click', async () => {{
      if (!sheetPaperId2) return;
      const files = Array.from(sheetFiles2.files || []);
      if (!files.length) {{
        document.getElementById('sheetHint2').textContent = '请先选择一张或多张答卷照片。';
        return;
      }}
      const btn = document.getElementById('sheetGrade2');
      btn.disabled = true;
      document.getElementById('sheetHint2').textContent = '正在做版面检测，并用 PaddleOCR / pix2tex 识别…';
      const fd = new FormData();
      const name = document.getElementById('sheetStudent2').value.trim();
      if (name) fd.append('student_name', name);
      files.forEach(file => fd.append('files', file));
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId2) + '/grade-sheet-v2', {{
          method: 'POST',
          body: fd,
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        document.getElementById('sheetHint2').textContent = data.persist_error
          ? ('已评分，但保存记录失败：' + data.persist_error)
          : '评分完成。';
        renderSheetReport2(data);
        await loadSheetHistory2();
      }} catch (err) {{
        document.getElementById('sheetHint2').textContent = '评分失败: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
    document.getElementById('sheetRegrade2').addEventListener('click', async () => {{
      if (!sheetPaperId2) return;
      const answers = Array.from(document.querySelectorAll('[data-sheet2-no]')).map(el => ({{
        no: Number(el.getAttribute('data-sheet2-no')),
        answer: el.value,
      }}));
      const btn = document.getElementById('sheetRegrade2');
      btn.disabled = true;
      try {{
        const res = await fetch('/api/exam-bank/papers/' + encodeURIComponent(sheetPaperId2) + '/regrade-sheet', {{
          method: 'POST',
          headers: {{ 'Content-Type': 'application/json' }},
          body: JSON.stringify({{
            student_name: document.getElementById('sheetStudent2').value.trim(),
            answers,
          }}),
        }});
        const data = await readJson(res);
        if (!res.ok) throw new Error(data.detail || JSON.stringify(data));
        document.getElementById('sheetHint2').textContent = '已按修改后的答案重新评分。';
        renderSheetReport2(data);
        await loadSheetHistory2();
      }} catch (err) {{
        document.getElementById('sheetHint2').textContent = '重评失败: ' + err.message;
      }} finally {{
        btn.disabled = false;
      }}
    }});
  </script>
  <script src="/static/knowledge-courseware.js?v=8"></script>
  <script src="/static/question-plane.js?v=11"></script>
  <script src="/static/visual-solve.js?v=q8c"></script>
</body>
</html>"""


@app.get("/health", response_model=Health)
def health() -> Health:
    return Health(status="ok", version=__version__, port=PORT)


@app.get("/files/{job}/{path:path}")
def preview_file(job: str, path: str):
    job = _safe_job(job)
    root = (_PREVIEW_ROOTS.get(job) or (PREVIEWS / job)).resolve()
    if not root.exists():
        raise HTTPException(404, "Preview not found")
    target = (root / path).resolve()
    if not str(target).startswith(str(root)) or not target.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(target)


class OpenLocalBody(BaseModel):
    path: str
    job_id: str | None = None


@app.post("/api/open-local")
def open_local(body: OpenLocalBody) -> JSONResponse:
    """Register a local md_out directory for web viewing."""
    try:
        job = _register_preview_dir(Path(body.path), body.job_id)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return JSONResponse({"ok": True, "job": job, "view_url": f"/view/{job}"})


@app.post("/api/preprocess")
async def api_preprocess(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(400, "Please upload a .docx file")
    job = f"prep_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(file.filename).stem)[:40]}"
    dest_dir = WORK / "preprocess" / job
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = dest_dir / "input.docx"
    src.write_bytes(await file.read())
    out_name = Path(file.filename).stem + ".preprocessed.docx"
    out = dest_dir / out_name
    try:
        stats = preprocess_docx(src, out)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(
        {
            "ok": True,
            "stats": stats,
            "download_url": f"/api/preprocessed/{job}/{quote(out_name)}",
            "file_name": out_name,
        }
    )


@app.get("/api/preprocessed/{job}/{name}")
def download_preprocessed(job: str, name: str):
    job = _safe_job(job)
    if ".." in name or "/" in name or "\\" in name:
        raise HTTPException(400, "Invalid path")
    path = WORK / "preprocess" / job / name
    if not path.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(
        path,
        filename=name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.post("/api/ole-to-latex")
async def api_ole_to_latex(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(400, "Please upload a .docx file")
    job = f"ole_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(file.filename).stem)[:40]}"
    dest_dir = WORK / "ole" / job
    if dest_dir.exists():
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.mkdir(parents=True, exist_ok=True)
    src = dest_dir / Path(file.filename).name
    src.write_bytes(await file.read())
    out_name = Path(file.filename).stem + ".ole-latex.docx"
    out_docx = dest_dir / out_name
    try:
        formulas = convert_ole_docx(src, out_docx)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    listing_name = "ole-formulas.txt"
    listing = dest_dir / listing_name
    listing.write_text(format_formula_list(formulas), encoding="utf-8")
    return JSONResponse(
        {
            "ok": True,
            "file_name": file.filename,
            "count": len(formulas),
            "formulas": formulas,
            "docx_url": f"/api/ole-to-latex/{job}/{quote(out_name)}",
            "download_url": f"/api/ole-to-latex/{job}/{quote(listing_name)}",
        }
    )


@app.get("/api/ole-to-latex/{job}/{name}")
def download_ole_list(job: str, name: str):
    job = _safe_job(job)
    if ".." in name or "/" in name or "\\" in name:
        raise HTTPException(400, "Invalid path")
    path = WORK / "ole" / job / name
    if not path.exists():
        raise HTTPException(404, "File not found")
    if name.lower().endswith(".docx"):
        return FileResponse(
            path,
            filename=name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    return FileResponse(path, filename="公式输出清单.txt", media_type="text/plain; charset=utf-8")


@app.post("/api/inspect")
async def api_inspect(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(400, "Please upload a .docx file")
    tmp = WORK / f"inspect_{os.getpid()}_{Path(file.filename).name}"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(await file.read())
    try:
        data = inspect_docx(tmp)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return JSONResponse(data)


@app.post("/api/convert")
async def api_convert(file: UploadFile = File(...)) -> JSONResponse:
    if not file.filename or not file.filename.lower().endswith(".docx"):
        raise HTTPException(400, "Please upload a .docx file")

    job = f"job_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(file.filename).stem)[:40]}"
    dest = PREVIEWS / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)

    src = dest / Path(file.filename).name
    src.write_bytes(await file.read())
    out_md = dest / (src.stem + ".md")

    try:
        meta = convert_docx_like_gaokao(src, out_md)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc

    _PREVIEW_ROOTS[job] = dest

    file_name = str(meta.get("fileName") or out_md.name)
    preview = out_md.read_text(encoding="utf-8-sig", errors="ignore")
    if len(preview) > 4000:
        preview = preview[:4000] + "\n…(truncated)"

    return JSONResponse(
        {
            "ok": True,
            "file_name": file_name,
            "math_converted": int(meta.get("mathConverted") or 0),
            "image_count": int(meta.get("imageCount") or 0),
            "warnings": list(meta.get("warnings") or []),
            "job": job,
            "view_url": f"/view/{job}",
            "download_url": f"/api/download/{quote(out_md.name)}?job={job}",
            "preview": preview,
        }
    )


@app.get("/api/download/{name}")
def download(name: str, job: str) -> FileResponse:
    job = _safe_job(job)
    root = _PREVIEW_ROOTS.get(job) or (PREVIEWS / job) or (WORK / job)
    path = Path(root) / name
    if not path.exists():
        path = WORK / job / name
    if not path.exists():
        raise HTTPException(404, "File not found")
    media = (
        "text/markdown; charset=utf-8"
        if name.lower().endswith(".md")
        else "application/zip"
    )
    return FileResponse(path, filename=name, media_type=media)


@app.post("/api/parse-markdown")
async def api_parse_markdown(file: UploadFile = File(...)) -> JSONResponse:
    name = file.filename or ""
    if not re.search(r"\.(md|markdown|mdown)$", name, re.I):
        raise HTTPException(400, "请上传 Markdown 文件（.md）")
    job = f"md_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(name).stem)[:40]}"
    dest = WORK / "parse" / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / Path(name).name
    src.write_bytes(await file.read())
    try:
        data = parse_markdown_like_gaokao(src)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    data["file_name"] = name
    return JSONResponse(data)


@app.get("/api/exam-bank/status")
def exam_bank_status() -> JSONResponse:
    return JSONResponse({"ok": True, "configured": exam_bank_configured()})


def _form_flag(value: str | None) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


@app.get("/api/exam-bank/import-markdown/duplicate")
def api_import_markdown_duplicate(filename: str = "") -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        papers = find_papers_by_source_filename(filename)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(
        {
            "ok": True,
            "duplicate": bool(papers),
            "filename": Path(filename or "").name,
            "papers": papers,
        }
    )


@app.post("/api/exam-bank/import-markdown")
async def api_import_markdown(
    file: UploadFile = File(...),
    paper_code: str | None = Form(None),
    paper_title: str | None = Form(None),
    province: str | None = Form(None),
    gaokao_paper: str | None = Form(None),
    confirm_duplicate: str | None = Form(None),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(
            503,
            "未配置 Supabase。请先运行 python scripts/setup_supabase.py，或在 .env 填写 SUPABASE_URL 与 SUPABASE_SERVICE_ROLE_KEY。",
        )
    name = file.filename or ""
    if not re.search(r"\.(md|markdown|mdown)$", name, re.I):
        raise HTTPException(400, "请上传 Markdown 文件（.md）")
    try:
        duplicates = find_papers_by_source_filename(name)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if duplicates and not _form_flag(confirm_duplicate):
        return JSONResponse(
            status_code=409,
            content={
                "ok": False,
                "duplicate": True,
                "detail": "试卷文件名重复，请确认是否继续导入。",
                "filename": Path(name).name,
                "papers": duplicates,
            },
        )
    job = f"imp_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(name).stem)[:40]}"
    dest = WORK / "import" / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / Path(name).name
    src.write_bytes(await file.read())
    try:
        data = import_markdown_file(
            src,
            paper_code=paper_code,
            title=paper_title,
            province=province,
            gaokao_paper=gaokao_paper,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    data["file_name"] = name
    data["duplicate_confirmed"] = bool(duplicates)
    return JSONResponse(data)


@app.post("/api/exam-bank/import-docx")
async def api_import_docx(
    file: UploadFile = File(...),
    paper_title: str | None = Form(None),
    province: str | None = Form(None),
    gaokao_paper: str | None = Form(None),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(
            503,
            "未配置 Supabase。请先运行 python scripts/setup_supabase.py，或在 .env 填写 SUPABASE_URL 与 SUPABASE_SERVICE_ROLE_KEY。",
        )
    name = Path(file.filename or "").name
    if not is_parsed_edition_docx(name):
        raise HTTPException(400, "请选择带「解析版」关键字的原始 .docx（不要选 ole-latex / preprocessed 中间文件）。")
    try:
        duplicates = find_papers_by_paper_filename(name)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if duplicates:
        return JSONResponse(
            {
                "ok": True,
                "skipped": True,
                "duplicate": True,
                "file_name": name,
                "detail": "试卷文件名重复，未导入。",
                "papers": duplicates,
            }
        )
    job = f"batch_{os.getpid()}_{re.sub(r'[^A-Za-z0-9_\\-]+', '_', Path(name).stem)[:40]}"
    dest = WORK / "batch" / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / name
    src.write_bytes(await file.read())
    try:
        data = import_docx_pipeline(
            src,
            work_dir=dest / "out",
            title=paper_title,
            province=province,
            gaokao_paper=gaokao_paper,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    return JSONResponse(data)


@app.post("/api/exam-bank/papers/auto-link-knowledge")
def api_auto_link_knowledge(paper_id: str | None = None) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = auto_link_untagged_knowledge(paper_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    return JSONResponse(data)


@app.get("/api/exam-bank/papers")
def api_list_papers(
    province: str | None = None,
    gaokao_paper: str | None = None,
    q: str | None = None,
    semester: str | None = None,
    exam_type: str | None = None,
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        papers = list_papers(
            province=province,
            gaokao_paper=gaokao_paper,
            q=q,
            semester=semester,
            exam_type=exam_type,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(
        {"ok": True, "papers": papers, "filters": paper_filter_options()}
    )


@app.get("/api/exam-bank/variant-papers")
def api_list_variant_papers() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        papers = list_variant_papers()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "papers": papers})


class VariantItemIn(BaseModel):
    question_id: str
    variant: dict


@app.post("/api/exam-bank/papers/{paper_id}/variant-questions")
def api_save_variant_question(paper_id: str, body: VariantItemIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        saved = save_variant_question(paper_id, body.question_id, body.variant)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, **saved})


@app.get("/api/exam-bank/papers/{paper_id}/variant-comparison")
def api_variant_comparison(paper_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        payload = get_variant_comparison(paper_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, **payload})


class PaperMetaIn(BaseModel):
    semester: str | None = None
    exam_type: str | None = None
    province: str | None = None
    gaokao_paper: str | None = None


@app.patch("/api/exam-bank/papers/{paper_id}")
def api_update_paper_meta(paper_id: str, body: PaperMetaIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    try:
        paper = update_paper_meta(
            paper_id,
            semester=body.semester,
            exam_type=body.exam_type,
            province=body.province,
            gaokao_paper=body.gaokao_paper,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "paper": paper})


@app.delete("/api/exam-bank/papers/{paper_id}")
def api_delete_paper(paper_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    try:
        deleted = delete_paper(paper_id)
    except ValueError as exc:
        msg = str(exc)
        raise HTTPException(404 if "不存在" in msg else 400, msg) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    dest = WORK / "preview-bank" / paper_id
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    _PREVIEW_ROOTS.pop(paper_id, None)
    return JSONResponse({"ok": True, **deleted})


class QuestionsByKnowledgeIn(BaseModel):
    codes: list[str] = []
    match: str = "any"
    type_code: str = ""


class PracticePreviewIn(BaseModel):
    question_ids: list[str] = []


def _parse_questions_markdown(source: str, job: str) -> dict:
    dest = WORK / "preview-bank" / job
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / "paper.md"
    src.write_text(source, encoding="utf-8")
    return parse_markdown_like_gaokao(src)


@app.post("/api/exam-bank/questions-by-knowledge")
def api_questions_by_knowledge(body: QuestionsByKnowledgeIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = list_questions_by_knowledge(
            body.codes,
            match=body.match,
            type_code=(body.type_code or "").strip(),
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    slim = []
    for q in data.get("questions") or []:
        slim.append(
            {
                "id": q.get("id"),
                "paper_id": q.get("paper_id"),
                "paper_code": q.get("paper_code"),
                "paper_title": q.get("paper_title"),
                "question_no": q.get("question_no"),
                "type_code": q.get("type_code"),
                "stem_text": (q.get("stem_text") or "")[:240],
                "score": q.get("score"),
                "knowledge_points": q.get("knowledge_points") or [],
                "knowledge_codes": q.get("knowledge_codes") or [],
                "matched_codes": q.get("matched_codes") or [],
            }
        )
    return JSONResponse(
        {
            "ok": True,
            "codes": data.get("codes") or [],
            "match": data.get("match") or "any",
            "questions": slim,
        }
    )


@app.post("/api/exam-bank/practice/preview")
def api_practice_preview(body: PracticePreviewIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = get_questions_by_ids(body.question_ids)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(400, "没有可预览的题目，请先选择题目。")
    numbered = []
    for i, row in enumerate(rows, start=1):
        item = dict(row)
        item["question_no"] = i
        numbered.append(item)
    source = questions_to_markdown(numbered)
    if not source.strip():
        raise HTTPException(404, "所选题目没有可显示的内容。")
    try:
        data = _parse_questions_markdown(source, "practice")
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    parsed = data.get("questions") or []
    for i, item in enumerate(parsed):
        dbq = numbered[i] if i < len(numbered) else None
        if not dbq:
            continue
        item["question_id"] = dbq.get("id")
        item["type_code"] = dbq.get("type_code") or ""
        item["score"] = dbq.get("score")
        item["knowledge_points"] = dbq.get("knowledge_points") or []
        item["knowledge_codes"] = dbq.get("knowledge_codes") or []
        item["paper_title"] = dbq.get("paper_title") or ""
        item["paper_code"] = dbq.get("paper_code") or ""
        item["source_question_no"] = dbq.get("source_question_no")
    kps = []
    seen_kp: set[str] = set()
    for row in numbered:
        for kp in row.get("knowledge_points") or []:
            code = kp.get("code") or ""
            if code and code not in seen_kp:
                seen_kp.add(code)
                kps.append(code)
    title = "知识点专项训练"
    if kps:
        title = "知识点专项训练（" + "、".join(kps[:8]) + ("…" if len(kps) > 8 else "") + "）"
    data["ok"] = True
    data["title"] = title
    data["questions"] = parsed
    return JSONResponse(data)


@app.get("/topics/3.2")
def topic_monotonicity_demo() -> FileResponse:
    """Plane-engine lesson for knowledge point 3.2, monotonicity."""
    page = Path(__file__).resolve().parent / "static" / "plane-monotonicity.html"
    if not page.is_file():
        raise HTTPException(404, "单调性演示页面不存在")
    return FileResponse(page)


@app.get("/topics/3.2/quadratic")
def topic_quadratic_monotonicity_demo() -> FileResponse:
    """Plane-engine lesson: monotonicity of a downward quadratic."""
    page = Path(__file__).resolve().parent / "static" / "plane-monotonicity-quadratic.html"
    if not page.is_file():
        raise HTTPException(404, "二次函数单调性演示页面不存在")
    return FileResponse(page)


@app.get("/topics/4.2")
def topic_exponential_demo() -> FileResponse:
    """Plane-engine lesson for knowledge point 4.2, exponential functions."""
    page = Path(__file__).resolve().parent / "static" / "plane-exponential.html"
    if not page.is_file():
        raise HTTPException(404, "指数函数演示页面不存在")
    return FileResponse(page)


@app.get("/knowledge", response_class=HTMLResponse)
def knowledge_admin_page() -> HTMLResponse:
    return HTMLResponse(
        knowledge_page_html(),
        headers={"Cache-Control": "no-store"},
    )


@app.get("/plane-editor", response_class=HTMLResponse)
def plane_editor_page() -> FileResponse:
    page = STATIC_DIR / "plane-editor.html"
    if not page.is_file():
        raise HTTPException(404, "解题动画编辑页不存在")
    return FileResponse(page)


class PlaneDraftIn(BaseModel):
    text: str = ""
    title: str = "解题过程"
    stem: str = ""
    analysis: str = ""


class PlaneSceneIn(BaseModel):
    title: str = "解题过程"
    scene: dict


@app.get("/api/plane-scenes")
def api_plane_scenes() -> JSONResponse:
    return JSONResponse({"ok": True, "lessons": load_lessons()})


@app.get("/api/exam-bank/deepseek-animations")
def api_deepseek_animations() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        lessons = list_deepseek_animation_lessons()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "lessons": lessons})


@app.post("/api/plane-scenes/draft")
def api_plane_scene_draft(body: PlaneDraftIn) -> JSONResponse:
    scene = draft_scene(body.text, title=body.title, stem=body.stem, analysis=body.analysis)
    return JSONResponse({"ok": True, "scene": scene})


@app.get("/api/plane-scenes/{question_id}/source")
def api_plane_scene_source(question_id: str) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = get_questions_by_ids([question_id])
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(404, "题目不存在")
    row = rows[0]

    def math_text(*keys: str) -> str:
        chosen = ""
        for key in keys:
            value = str(row.get(key) or "")
            if not chosen:
                chosen = value
            if "$" in value or "\\" in value:
                chosen = value
                break
        return plain_solution(chosen)

    stem = math_text("stem_md", "stem_text")
    analysis = math_text("analysis_md")
    solution = math_text("solution_md")
    sections = []
    if stem:
        sections.append("【题干】\n" + stem)
    if analysis:
        sections.append("【分析】\n" + analysis)
    if solution:
        sections.append("【详解】\n" + solution)
    lesson = load_lessons().get(question_id)
    scene = load_scene(question_id)
    return JSONResponse(
        {
            "ok": True,
            "question_id": question_id,
            "question_no": row.get("question_no"),
            "stem_text": stem,
            "analysis_text": analysis,
            "solution_text": solution or analysis,
            "source_text": "\n\n".join(sections),
            "lesson": lesson,
            "scene": scene,
        }
    )


@app.get("/api/exam-bank/questions/{question_id}/deepseek-animation/scene")
def api_deepseek_animation_scene(question_id: str) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        saved = get_deepseek_animation(question_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not saved:
        raise HTTPException(404, "这道题还没有保存解题动画")
    return JSONResponse(saved["scene"])


@app.post("/api/exam-bank/questions/{question_id}/deepseek-animation")
def api_deepseek_animation(question_id: str) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = get_questions_by_ids([question_id])
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(404, "题目不存在")
    try:
        payload = generate_animation(rows[0])
    except Exception as exc:
        payload = {"ok": True, "supported": False, "message": f"解题动画生成失败：{exc}"}
    return JSONResponse(payload)


@app.post("/api/exam-bank/questions/{question_id}/variant")
def api_variant_question(question_id: str) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = get_questions_by_ids([question_id])
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(404, "题目不存在")
    try:
        payload = variant_question(rows[0])
    except Exception as exc:
        payload = {"ok": True, "supported": False, "message": f"变式失败：{exc}"}
    return JSONResponse(payload)


@app.post("/api/exam-bank/questions/{question_id}/rewrite")
def api_rewrite_question(question_id: str) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = get_questions_by_ids([question_id])
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(404, "题目不存在")
    return JSONResponse(rewrite_question(rows[0]))


@app.put("/api/plane-scenes/{question_id}")
def api_save_plane_scene(question_id: str, body: PlaneSceneIn) -> JSONResponse:
    try:
        lesson = save_scene(question_id, body.scene, title=body.title)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "lesson": lesson})


class FormulaDrillIn(BaseModel):
    session_id: str = ""
    option_id: str = ""
    count: int = 5
    code: str = ""
    semester: str = ""
    knowledge_codes: list[str] = []
    question_type: str = "choice"
    student_id: str = ""
    self_correct: bool | None = None


def _formula_drill_response(payload: dict) -> JSONResponse:
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "公式练习失败"))
    return JSONResponse(payload)


@app.get("/formula-daily", response_class=HTMLResponse)
def formula_daily_page() -> str:
    return formula_daily_page_html()


@app.get("/api/formula-daily/semesters")
def api_formula_daily_semesters() -> JSONResponse:
    from word_math_md.formula_drill import recall_semesters

    return JSONResponse({"ok": True, "semesters": recall_semesters()})


@app.get("/api/formula-daily/knowledge-points")
def api_formula_daily_knowledge_points(semester: str = "") -> JSONResponse:
    from word_math_md.formula_drill import recall_knowledge_points

    return JSONResponse({"ok": True, "knowledge_points": recall_knowledge_points(semester)})


@app.get("/api/formula-daily")
def api_formula_daily(session_id: str = "") -> JSONResponse:
    payload = get_formula_session(session_id)
    if not payload:
        raise HTTPException(404, "这一轮背公式不存在")
    return JSONResponse(payload)


@app.post("/api/formula-daily/start")
def api_formula_daily_start(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(
        start_formula_recall(
            body.count,
            body.session_id,
            body.semester,
            body.code,
            body.knowledge_codes,
            body.question_type,
            body.student_id,
        )
    )


@app.post("/api/formula-daily/check")
def api_formula_daily_check(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(submit_formula_answer(body.session_id, body.option_id))


@app.post("/api/formula-daily/hint")
def api_formula_daily_hint(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(reveal_formula_hint(body.session_id))


@app.post("/api/formula-daily/next")
def api_formula_daily_next(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(next_formula_item(body.session_id))


@app.post("/api/formula-daily/show-answer")
def api_formula_daily_show_answer(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(show_formula_answer(body.session_id))


@app.post("/api/formula-daily/self-check")
def api_formula_daily_self_check(body: FormulaDrillIn) -> JSONResponse:
    if body.self_correct is None:
        raise HTTPException(400, "请勾选默写是否正确")
    return _formula_drill_response(formula_self_check(body.session_id, bool(body.self_correct)))


@app.get("/formula-match", response_class=HTMLResponse)
def formula_match_page() -> str:
    return formula_match_page_html()


@app.get("/api/formula-match/knowledge-points")
def api_formula_match_points() -> JSONResponse:
    return JSONResponse({"ok": True, "knowledge_points": knowledge_points_with_formulas()})


@app.get("/api/formula-match")
def api_formula_match(session_id: str = "") -> JSONResponse:
    payload = get_formula_session(session_id)
    if not payload:
        raise HTTPException(404, "这一轮对应练习不存在")
    return JSONResponse(payload)


@app.post("/api/formula-match/start")
def api_formula_match_start(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(start_formula_match(body.code, body.session_id, body.question_type, body.student_id))


@app.post("/api/formula-match/check")
def api_formula_match_check(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(submit_formula_answer(body.session_id, body.option_id))


@app.post("/api/formula-match/hint")
def api_formula_match_hint(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(reveal_formula_hint(body.session_id))


@app.post("/api/formula-match/next")
def api_formula_match_next(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(next_formula_item(body.session_id))


@app.post("/api/formula-match/show-answer")
def api_formula_match_show_answer(body: FormulaDrillIn) -> JSONResponse:
    return _formula_drill_response(show_formula_answer(body.session_id))


@app.post("/api/formula-match/self-check")
def api_formula_match_self_check(body: FormulaDrillIn) -> JSONResponse:
    if body.self_correct is None:
        raise HTTPException(400, "请勾选默写是否正确")
    return _formula_drill_response(formula_self_check(body.session_id, bool(body.self_correct)))


@app.get("/api/formula-memory")
def api_formula_memory(student_id: str = "") -> JSONResponse:
    return JSONResponse(formula_memory_report(student_id))


class TodayDoneIn(BaseModel):
    student_id: str = ""
    task_id: str = ""


class TodayChoiceIn(BaseModel):
    student_id: str = ""
    choice: str = ""
    goal: str = ""


class WrongReviewIn(BaseModel):
    student_id: str = ""
    item_id: str = ""
    question_id: str = ""
    session_id: str = ""


class PaperStudyIn(BaseModel):
    student_id: str = ""
    question_id: str = ""
    session_id: str = ""


@app.get("/today", response_class=HTMLResponse)
def today_page() -> str:
    from word_math_md.today_page import page_html as today_page_html

    return today_page_html()


@app.get("/wrong-book", response_class=HTMLResponse)
def wrong_book_page() -> str:
    from word_math_md.wrong_book_page import page_html as wrong_book_page_html

    return wrong_book_page_html()


@app.get("/weekly", response_class=HTMLResponse)
def weekly_page() -> str:
    from word_math_md.weekly_page import page_html as weekly_page_html

    return weekly_page_html()


@app.get("/my-week", response_class=HTMLResponse)
def student_weekly_page() -> str:
    from word_math_md.student_weekly_page import page_html as student_weekly_page_html

    return student_weekly_page_html()


@app.get("/paper-study", response_class=HTMLResponse)
def paper_study_page() -> str:
    from word_math_md.paper_study_page import page_html as paper_study_page_html

    return paper_study_page_html()


@app.get("/api/today")
def api_today(student_id: str = "") -> JSONResponse:
    from word_math_md.learning_store import today_plan

    return JSONResponse(today_plan(student_id))


@app.post("/api/today/done")
def api_today_done(body: TodayDoneIn) -> JSONResponse:
    from word_math_md.learning_store import mark_today_done

    return JSONResponse(mark_today_done(body.student_id, body.task_id))


@app.post("/api/today/choose")
def api_today_choose(body: TodayChoiceIn) -> JSONResponse:
    from word_math_md.learning_store import choose_today_task

    payload = choose_today_task(body.student_id, body.choice)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能改第三件事"))
    return JSONResponse(payload)


@app.post("/api/today/goal")
def api_today_goal(body: TodayChoiceIn) -> JSONResponse:
    from word_math_md.learning_store import set_today_goal

    payload = set_today_goal(body.student_id, body.goal)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能改今天的小目标"))
    return JSONResponse(payload)


@app.get("/api/learning-profile")
def api_learning_profile(student_id: str = "") -> JSONResponse:
    from word_math_md.learning_store import profile_payload

    return JSONResponse(profile_payload(student_id))


@app.get("/api/wrong-book")
def api_wrong_book(student_id: str = "") -> JSONResponse:
    from word_math_md.learning_store import wrong_book_payload

    return JSONResponse(wrong_book_payload(student_id))


@app.post("/api/wrong-book/review")
def api_wrong_book_review(body: WrongReviewIn) -> JSONResponse:
    from word_math_md.learning_store import pending_wrong

    question_id = (body.question_id or "").strip()
    if not question_id:
        item = next((row for row in pending_wrong(body.student_id) if row.get("id") == body.item_id), None)
        question_id = str((item or {}).get("question_id") or "")
    if not question_id:
        raise HTTPException(400, "请先选择一道待巩固的错题。")
    payload = start_daily_round(
        1,
        body.session_id,
        body.student_id,
        [question_id],
        body.item_id,
        "review",
    )
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "错题还不能重做"))
    return JSONResponse(_attach_daily_html(payload) if payload.get("question") else payload)


@app.post("/api/paper-study/start")
def api_paper_study_start(body: PaperStudyIn) -> JSONResponse:
    question_id = (body.question_id or "").strip()
    if not question_id:
        raise HTTPException(400, "请先选择一道题。")
    payload = start_daily_round(1, body.session_id, body.student_id, [question_id], "", "paper_study")
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "这道题还不能开始"))
    from word_math_md.learning_store import help_for_knowledge

    question = payload.get("question") or {}
    codes = []
    try:
        from word_math_md.exam_bank import get_questions_by_ids

        rows = get_questions_by_ids([question_id])
        codes = [str(code) for code in ((rows[0] if rows else {}).get("knowledge_codes") or []) if str(code).strip()]
    except Exception:
        codes = []
    if codes:
        payload["help"] = help_for_knowledge(codes[0])
    return JSONResponse(_attach_daily_html(payload) if payload.get("question") else payload)


@app.get("/api/weekly")
def api_weekly(student_id: str = "") -> JSONResponse:
    from word_math_md.learning_store import weekly_report

    return JSONResponse(weekly_report(student_id))


@app.get("/api/student-weekly")
def api_student_weekly(student_id: str = "") -> JSONResponse:
    from word_math_md.learning_store import student_weekly_report

    return JSONResponse(student_weekly_report(student_id))


def _app_formula_response(payload: dict) -> JSONResponse:
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "公式练习失败"))
    data = dict(payload)
    data["katex"] = app_runtime_config()["katex"]
    return JSONResponse(data)


def _app_formula_student(user: dict) -> str:
    return str(user.get("id") or "")


def _app_formula_library_response(response: JSONResponse) -> JSONResponse:
    payload = json.loads(response.body.decode("utf-8"))
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.get("/api/app/formulas/semesters")
def api_app_formula_semesters(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_library_response(api_formula_semesters())


@app.get("/api/app/formulas/categories")
def api_app_formula_categories(semester: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_library_response(api_formula_categories(semester))


@app.get("/api/app/formulas")
def api_app_formulas(semester: str = "", category: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_library_response(api_formulas(semester, category))


@app.get("/api/app/formula-daily/semesters")
def api_app_formula_daily_semesters(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return JSONResponse({"ok": True, "semesters": recall_semesters(), "katex": app_runtime_config()["katex"]})


@app.get("/api/app/formula-daily/knowledge-points")
def api_app_formula_daily_points(semester: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return JSONResponse({"ok": True, "knowledge_points": recall_knowledge_points(semester)})


@app.get("/api/app/formula-daily")
def api_app_formula_daily(session_id: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    payload = get_formula_session(session_id)
    if not payload:
        raise HTTPException(404, "这一轮背公式不存在")
    return _app_formula_response(payload)


@app.post("/api/app/formula-daily/start")
def api_app_formula_daily_start(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(
        start_formula_recall(
            body.count,
            body.session_id,
            body.semester,
            body.code,
            body.knowledge_codes,
            body.question_type,
            _app_formula_student(user),
        )
    )


@app.post("/api/app/formula-daily/check")
def api_app_formula_daily_check(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(submit_formula_answer(body.session_id, body.option_id))


@app.post("/api/app/formula-daily/hint")
def api_app_formula_daily_hint(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(reveal_formula_hint(body.session_id))


@app.post("/api/app/formula-daily/next")
def api_app_formula_daily_next(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(next_formula_item(body.session_id))


@app.post("/api/app/formula-daily/show-answer")
def api_app_formula_daily_show_answer(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(show_formula_answer(body.session_id))


@app.post("/api/app/formula-daily/self-check")
def api_app_formula_daily_self_check(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    if body.self_correct is None:
        raise HTTPException(400, "请勾选默写是否正确")
    return _app_formula_response(formula_self_check(body.session_id, bool(body.self_correct)))


@app.get("/api/app/formula-match/knowledge-points")
def api_app_formula_match_points(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return JSONResponse({"ok": True, "knowledge_points": knowledge_points_with_formulas()})


@app.get("/api/app/formula-match")
def api_app_formula_match(session_id: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    payload = get_formula_session(session_id)
    if not payload:
        raise HTTPException(404, "这一轮对应练习不存在")
    return _app_formula_response(payload)


@app.post("/api/app/formula-match/start")
def api_app_formula_match_start(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(
        start_formula_match(body.code, body.session_id, body.question_type, _app_formula_student(user))
    )


@app.post("/api/app/formula-match/check")
def api_app_formula_match_check(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(submit_formula_answer(body.session_id, body.option_id))


@app.post("/api/app/formula-match/hint")
def api_app_formula_match_hint(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(reveal_formula_hint(body.session_id))


@app.post("/api/app/formula-match/next")
def api_app_formula_match_next(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(next_formula_item(body.session_id))


@app.post("/api/app/formula-match/show-answer")
def api_app_formula_match_show_answer(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return _app_formula_response(show_formula_answer(body.session_id))


@app.post("/api/app/formula-match/self-check")
def api_app_formula_match_self_check(body: FormulaDrillIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    if body.self_correct is None:
        raise HTTPException(400, "请勾选默写是否正确")
    return _app_formula_response(formula_self_check(body.session_id, bool(body.self_correct)))


@app.get("/api/app/formula-memory")
def api_app_formula_memory(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    payload = formula_memory_report(_app_formula_student(user))
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.get("/api/app/today")
def api_app_today(user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import today_plan

    _require_member(user)
    payload = today_plan(_app_formula_student(user))
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.post("/api/app/today/done")
def api_app_today_done(body: TodayDoneIn, user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import mark_today_done

    _require_member(user)
    return JSONResponse(mark_today_done(_app_formula_student(user), body.task_id))


@app.post("/api/app/today/choose")
def api_app_today_choose(body: TodayChoiceIn, user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import choose_today_task

    _require_member(user)
    payload = choose_today_task(_app_formula_student(user), body.choice)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能改第三件事"))
    return JSONResponse(payload)


@app.post("/api/app/today/goal")
def api_app_today_goal(body: TodayChoiceIn, user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import set_today_goal

    _require_member(user)
    payload = set_today_goal(_app_formula_student(user), body.goal)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能改今天的小目标"))
    return JSONResponse(payload)


@app.get("/api/app/learning-profile")
def api_app_learning_profile(user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import profile_payload

    _require_member(user)
    return JSONResponse(profile_payload(_app_formula_student(user)))


@app.get("/api/app/wrong-book")
def api_app_wrong_book(user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import wrong_book_payload

    _require_member(user)
    payload = wrong_book_payload(_app_formula_student(user))
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.post("/api/app/wrong-book/review")
def api_app_wrong_book_review(body: WrongReviewIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    body.student_id = _app_formula_student(user)
    return api_wrong_book_review(body)


@app.post("/api/app/paper-study/start")
def api_app_paper_study_start(body: PaperStudyIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    body.student_id = _app_formula_student(user)
    return api_paper_study_start(body)


@app.get("/api/app/weekly")
def api_app_weekly(user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import weekly_report

    _require_member(user)
    return JSONResponse(weekly_report(_app_formula_student(user)))


@app.get("/api/app/student-weekly")
def api_app_student_weekly(user: dict = Depends(_app_user)) -> JSONResponse:
    from word_math_md.learning_store import student_weekly_report

    _require_member(user)
    return JSONResponse(student_weekly_report(_app_formula_student(user)))


@app.get("/formulas", response_class=HTMLResponse)
def formulas_page() -> str:
    return formulas_page_html()


@app.get("/api/formulas/semesters")
def api_formula_semesters() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = list_formula_semesters()
        if not rows:
            seed_formula_library()
            rows = list_formula_semesters()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "semesters": rows})


@app.get("/api/formulas/categories")
def api_formula_categories(semester: str = "") -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = list_formula_categories(semester)
        if not rows:
            seed_formula_library()
            rows = list_formula_categories(semester)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "semester": semester, "categories": rows})


@app.get("/api/formulas")
def api_formulas(semester: str = "", category: str = "") -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        rows = list_formulas(semester, category)
        if not rows and not (semester or "").strip() and not (category or "").strip():
            seed_formula_library()
            rows = list_formulas(semester, category)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "semester": semester, "category": category, "formulas": rows})


@app.post("/api/formulas/seed")
def api_seed_formulas() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        result = seed_formula_library()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(result)


@app.get("/practice")
def practice_page():
    return HTMLResponse(practice_page_html())


class PracticeStartIn(BaseModel):
    code: str = ""
    session_id: str = ""
    student_id: str = ""


class PracticeAnswerIn(BaseModel):
    answer: str = ""


def _practice_bank_or_503() -> None:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")


def _practice_payload(payload: dict) -> JSONResponse:
    if payload.get("ok") is False:
        raise HTTPException(400, str(payload.get("message") or "专项训练请求失败。"))
    return JSONResponse(payload)


@app.get("/api/practice/knowledge-points")
def api_practice_knowledge_points() -> JSONResponse:
    _practice_bank_or_503()
    try:
        points = list_practice_points()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_points": points})


@app.post("/api/practice/start")
def api_practice_start(body: PracticeStartIn) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_start(body.code, body.session_id, body.student_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.get("/api/practice/session/{session_id}")
def api_practice_session(session_id: str) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_session(session_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not payload:
        raise HTTPException(404, "本轮练习不存在，请重新选择知识点。")
    return JSONResponse(payload)


@app.post("/api/practice/session/{session_id}/submit")
def api_practice_submit(session_id: str, body: PracticeAnswerIn) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_submit(session_id, body.answer)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.get("/api/practice/session/{session_id}/explain")
def api_practice_explain(session_id: str) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_explain(session_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.post("/api/practice/session/{session_id}/step")
def api_practice_step(session_id: str, body: PracticeAnswerIn) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_step(session_id, body.answer)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.post("/api/practice/session/{session_id}/variant")
def api_practice_variant(session_id: str) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_start_variant(session_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.post("/api/practice/session/{session_id}/variant-check")
def api_practice_variant_check(session_id: str, body: PracticeAnswerIn) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_check_variant(session_id, body.answer)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.post("/api/practice/session/{session_id}/next")
def api_practice_next(session_id: str) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_next(session_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.post("/api/practice/session/{session_id}/finish")
def api_practice_finish(session_id: str) -> JSONResponse:
    _practice_bank_or_503()
    try:
        payload = practice_finish(session_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return _practice_payload(payload)


@app.get("/daily", response_class=HTMLResponse)
def daily_page() -> str:
    return daily_page_html()


class DailyAnswerIn(BaseModel):
    session_id: str = ""
    question_id: str = ""
    answer: str = ""


class DailyStartIn(BaseModel):
    count: int = 1
    session_id: str = ""
    student_id: str = ""
    question_ids: list[str] = []
    review_item_id: str = ""
    knowledge_code: str = ""


class DailySessionIn(BaseModel):
    session_id: str = ""


def _daily_or_503(session_id: str = "") -> dict:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        sid = (session_id or "").strip()
        if sid:
            payload = get_daily_session(sid)
            if payload:
                return payload
        return load_daily()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc


def _attach_daily_html(payload: dict) -> dict:
    if not payload.get("ok"):
        return payload
    question = dict(payload.get("question") or {})
    numbered = [
        {
            "question_no": 1,
            "stem_md": question.get("stem_md") or "",
            "options": question.get("options") or [],
        }
    ]
    dest = WORK / "preview-bank" / "daily"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / "paper.md"
    src.write_text(questions_to_markdown(numbered), encoding="utf-8")
    try:
        data = parse_markdown_like_gaokao(src)
        parsed = (data.get("questions") or [{}])[0]
        question["stem_html"] = rewrite_html_assets(str(parsed.get("stemHtml") or ""))
    except Exception:
        question["stem_html"] = ""
    out = dict(payload)
    out["question"] = question
    out["katex"] = app_runtime_config()["katex"]
    return out


@app.get("/api/daily")
def api_daily(session_id: str = "") -> JSONResponse:
    return JSONResponse(_daily_or_503(session_id))


@app.post("/api/daily/start")
def api_daily_start(body: DailyStartIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        payload = start_daily_round(
            body.count,
            body.session_id,
            body.student_id,
            body.question_ids,
            body.review_item_id,
            knowledge_code=body.knowledge_code,
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "开始失败"))
    return JSONResponse(payload)


@app.post("/api/daily/next")
def api_daily_next(body: DailySessionIn) -> JSONResponse:
    payload = next_daily_question(body.session_id)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能进入下一题"))
    return JSONResponse(payload)


@app.get("/api/daily/hint")
def api_daily_hint(session_id: str, question_id: str, level: int = 1) -> JSONResponse:
    payload = daily_hint(session_id, question_id)
    if not payload.get("ok"):
        raise HTTPException(404, str(payload.get("message") or "这不是当前这道题"))
    return JSONResponse(payload)


@app.post("/api/daily/check")
def api_daily_check(body: DailyAnswerIn) -> JSONResponse:
    payload = daily_check(body.session_id, body.question_id, body.answer)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "提交失败"))
    return JSONResponse(payload)


@app.post("/api/daily/step")
def api_daily_step(body: DailyAnswerIn) -> JSONResponse:
    payload = daily_step(body.session_id, body.question_id, body.answer)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "这一步提交失败"))
    return JSONResponse(payload)


@app.post("/api/daily/variant")
def api_daily_variant(body: DailyAnswerIn) -> JSONResponse:
    ready = daily_variant_ready(body.session_id, body.question_id)
    if not ready.get("ok"):
        raise HTTPException(400, str(ready.get("message") or "先做完原题，再做变式。"))
    existing = cached_session_variant(body.session_id, body.question_id)
    if existing and existing.get("supported"):
        return JSONResponse({"ok": True, **public_variant(existing)})
    question = load_daily_question(body.session_id, body.question_id)
    if not question:
        raise HTTPException(404, "这不是当前这道题")
    try:
        variant = variant_question(question)
    except Exception as exc:
        variant = {"supported": False, "message": f"变式失败：{exc}"}
    if variant.get("supported"):
        saved = dict(variant)
        saved["type_code"] = question.get("type_code") or ""
        remember_session_variant(body.session_id, body.question_id, saved)
        return JSONResponse({"ok": True, **public_variant(saved)})
    failed = daily_variant_failed(body.session_id, body.question_id)
    return JSONResponse(
        {
            "ok": True,
            **public_variant(variant),
            "coach": failed.get("coach"),
            "progress": failed.get("progress"),
            "session_id": failed.get("session_id"),
            "ended": failed.get("ended"),
        }
    )


@app.post("/api/daily/variant-check")
def api_daily_variant_check(body: DailyAnswerIn) -> JSONResponse:
    payload = daily_variant_check(body.session_id, body.question_id, body.answer)
    if not payload.get("ok"):
        raise HTTPException(404, str(payload.get("message") or "请先生成这道题的变式"))
    return JSONResponse(payload)


@app.get("/api/exam-bank/knowledge-points")
def api_list_knowledge_points(with_usage: bool = False) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        points = list_catalog() if with_usage else list_knowledge_points(limit=2000)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_points": points})


class KnowledgeCatalogIn(BaseModel):
    code: str
    description: str = ""
    semester: str = ""
    major_category: str = ""
    minor_category: str = ""
    sort_order: int = 0


class KnowledgeCatalogPatchIn(BaseModel):
    description: str = ""
    semester: str | None = None
    major_category: str | None = None
    minor_category: str | None = None
    sort_order: int | None = None


class KnowledgeBulkIn(BaseModel):
    text: str


@app.post("/api/exam-bank/knowledge-points")
def api_create_knowledge_point(body: KnowledgeCatalogIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        item = create_catalog_item(
            body.code,
            body.description,
            body.sort_order,
            semester=body.semester,
            major_category=body.major_category,
            minor_category=body.minor_category,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_point": item})


@app.post("/api/exam-bank/knowledge-points/bulk")
def api_bulk_knowledge_points(body: KnowledgeBulkIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        result = bulk_upsert_catalog(body.text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    result["ok"] = True
    return JSONResponse(result)


@app.post("/api/exam-bank/knowledge-points/seed-gaokao")
def api_seed_gaokao_knowledge() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        result = seed_gaokao_catalog()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    result["ok"] = True
    return JSONResponse(result)


@app.put("/api/exam-bank/knowledge-points/{code}")
def api_update_knowledge_point(code: str, body: KnowledgeCatalogPatchIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        item = update_catalog_item(
            code,
            body.description,
            body.sort_order,
            semester=body.semester,
            major_category=body.major_category,
            minor_category=body.minor_category,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_point": item})


@app.delete("/api/exam-bank/knowledge-points/{code}")
def api_delete_knowledge_point(code: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        delete_catalog_item(code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True})


@app.get("/api/exam-bank/knowledge-courseware")
async def api_list_courseware_by_codes(codes: str = "") -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    items = [c.strip() for c in (codes or "").split(",") if c.strip()]
    try:
        grouped = await asyncio.to_thread(list_courseware_for_codes, items)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    flat = [row for rows in grouped.values() for row in rows]
    return JSONResponse({"ok": True, "by_code": grouped, "items": flat})


@app.get("/api/exam-bank/knowledge-points/{code}/courseware")
async def api_list_knowledge_courseware(code: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        items = await asyncio.to_thread(list_courseware, code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_code": code, "courseware": items})


@app.post("/api/exam-bank/knowledge-points/{code}/courseware")
async def api_upload_knowledge_courseware(
    code: str,
    file: UploadFile = File(...),
    title: str = Form(""),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    raw = await file.read()
    try:
        job_id = await asyncio.to_thread(
            start_courseware_job,
            code,
            file.filename or "courseware.pptx",
            raw,
            title=title,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "job_id": job_id, "stage": "received", "percent": 32})


@app.get("/api/exam-bank/knowledge-courseware/jobs/{job_id}")
def api_courseware_job(job_id: str) -> JSONResponse:
    try:
        job = courseware_job(job_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return JSONResponse({"ok": job.get("stage") != "error", **job})


@app.get("/api/exam-bank/knowledge-courseware/{item_id}/file")
async def api_courseware_file(item_id: str, download: int = 0) -> Response:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data, filename, mime = await asyncio.to_thread(get_courseware_file, item_id)
    except ValueError as exc:
        raise HTTPException(404 if "不存在" in str(exc) else 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    disposition = "attachment" if download else "inline"
    headers = {
        "Content-Disposition": (
            f"{disposition}; filename=\"courseware.pdf\"; filename*=UTF-8''{quote(filename)}"
        ),
        "Cache-Control": "private, max-age=300",
    }
    return Response(content=data, media_type=mime, headers=headers)


@app.delete("/api/exam-bank/knowledge-courseware/{item_id}")
def api_delete_knowledge_courseware(item_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        delete_courseware(item_id)
    except ValueError as exc:
        raise HTTPException(404 if "不存在" in str(exc) else 400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True})


@app.get("/api/exam-bank/papers/{paper_id}")
def api_paper_detail(paper_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = get_paper_questions(paper_id)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    return JSONResponse(data)


@app.get("/api/exam-bank/papers/{paper_id}/preview")
def api_paper_preview(paper_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    try:
        data = build_paper_preview(paper_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(data)


class SheetAnswerIn(BaseModel):
    no: int
    answer: str = ""


class RegradeSheetIn(BaseModel):
    student_name: str = ""
    answers: list[SheetAnswerIn] = []


def _grade_report_payload(
    report: dict,
    *,
    ocr_engine: str = "",
    ocr_text: str = "",
    persist_error: str = "",
    sheet_id: str = "",
    student_id: str = "",
    questions: list | None = None,
) -> dict:
    from word_math_md.answer_display import attach_answer_html
    from word_math_md.learning_store import record_sheet

    attach_answer_html(report)
    lookup = {
        str(item.get("id") or ""): item
        for item in (questions or [])
        if isinstance(item, dict) and item.get("id")
    }
    recorded = record_sheet(student_id, list(report.get("items") or []), lookup)
    payload = {
        "ok": True,
        "ocr_engine": ocr_engine,
        "ocr_text": ocr_text,
        "persist_error": persist_error,
        "sheet_id": sheet_id,
        "remediation": recorded.get("remediation") or [],
        **report,
    }
    return payload


def _persist_sheet(paper_id: str, report: dict, student_name: str, ocr_engine: str, ocr_text: str):
    try:
        saved = save_answer_sheet(
            paper_id,
            report,
            student_name=student_name,
            ocr_engine=ocr_engine,
            ocr_text=ocr_text,
        )
        return saved.get("id") or "", ""
    except Exception as exc:
        return "", str(exc)


@app.get("/api/exam-bank/ocr-status")
def api_ocr_status() -> JSONResponse:
    data = ocr_configured()
    data["ok"] = True
    return JSONResponse(data)


@app.get("/api/exam-bank/papers/{paper_id}/answer-sheets")
def api_list_answer_sheets(paper_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        sheets = list_answer_sheets(paper_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "sheets": sheets})


@app.get("/api/exam-bank/answer-sheets/{sheet_id}")
def api_get_answer_sheet(sheet_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = get_answer_sheet(sheet_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    return JSONResponse(data)


@app.post("/api/exam-bank/papers/{paper_id}/grade-sheet")
async def api_grade_sheet(
    paper_id: str,
    files: list[UploadFile] = File(default=[]),
    student_name: str = Form(""),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    images: list[tuple[bytes, str]] = []
    for item in files:
        raw = await item.read()
        if not raw:
            continue
        images.append((raw, item.content_type or ""))
    if not images:
        raise HTTPException(400, "请至少上传一张答卷照片。")
    try:
        paper = get_paper_questions(paper_id)
        questions = paper.get("questions") or []
        ocr = ocr_images(images, questions=questions)
        report = grade_paper(questions, ocr.get("answers_by_no") or {})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    sheet_id, persist_error = _persist_sheet(
        paper_id,
        report,
        student_name,
        ocr.get("engine") or "",
        ocr.get("ocr_text") or "",
    )
    return JSONResponse(
        _grade_report_payload(
            report,
            ocr_engine=ocr.get("engine") or "",
            ocr_text=ocr.get("ocr_text") or "",
            persist_error=persist_error,
            sheet_id=sheet_id,
            student_id=student_name,
            questions=questions,
        )
    )


@app.get("/api/exam-bank/ocr-status-v2")
def api_ocr_status_v2() -> JSONResponse:
    data = ocr_v2_configured()
    data["ok"] = True
    return JSONResponse(data)


@app.post("/api/exam-bank/papers/{paper_id}/grade-sheet-v2")
async def api_grade_sheet_v2(
    paper_id: str,
    files: list[UploadFile] = File(default=[]),
    student_name: str = Form(""),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    images: list[tuple[bytes, str]] = []
    for item in files:
        raw = await item.read()
        if not raw:
            continue
        images.append((raw, item.content_type or ""))
    if not images:
        raise HTTPException(400, "请至少上传一张答卷照片。")
    try:
        paper = get_paper_questions(paper_id)
        questions = paper.get("questions") or []
        ocr = await asyncio.to_thread(ocr_images_v2, images, questions=questions)
        report = grade_paper(questions, ocr.get("answers_by_no") or {})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    sheet_id, persist_error = _persist_sheet(
        paper_id,
        report,
        student_name,
        ocr.get("engine") or "",
        ocr.get("ocr_text") or "",
    )
    return JSONResponse(
        _grade_report_payload(
            report,
            ocr_engine=ocr.get("engine") or "",
            ocr_text=ocr.get("ocr_text") or "",
            persist_error=persist_error,
            sheet_id=sheet_id,
            student_id=student_name,
            questions=questions,
        )
    )


@app.post("/api/exam-bank/papers/{paper_id}/regrade-sheet")
def api_regrade_sheet(paper_id: str, body: RegradeSheetIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    answers: dict[int, str] = {}
    for item in body.answers:
        if item.no >= 1:
            answers[item.no] = item.answer
    try:
        paper = get_paper_questions(paper_id)
        report = grade_paper(paper.get("questions") or [], answers)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    sheet_id, persist_error = _persist_sheet(
        paper_id,
        report,
        body.student_name,
        "manual",
        "",
    )
    return JSONResponse(
        _grade_report_payload(
            report,
            ocr_engine="manual",
            persist_error=persist_error,
            sheet_id=sheet_id,
            student_id=body.student_name,
            questions=paper.get("questions") or [],
        )
    )


class KnowledgeItemIn(BaseModel):
    code: str
    description: str = ""


class SetQuestionKnowledgeIn(BaseModel):
    codes: list[str] | None = None
    items: list[KnowledgeItemIn] = []


@app.get("/api/exam-bank/geogebra/animations")
def api_list_geogebra_animations(codes: str = "") -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    wanted = [part.strip() for part in (codes or "").split(",") if part.strip()]
    try:
        animations = list_animations_for_codes(wanted)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "codes": wanted, "animations": animations})


@app.get("/api/exam-bank/questions/{question_id}/animations")
def api_question_animations(question_id: str) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    try:
        animations = list_animations_for_question(question_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "question_id": question_id, "animations": animations})


@app.post("/api/exam-bank/geogebra/sync")
def api_sync_geogebra_animations() -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = sync_geogebra_pep_animations(live=True)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["ok"] = True
    return JSONResponse(data)


@app.put("/api/exam-bank/questions/{question_id}/knowledge-points")
def api_set_question_knowledge(question_id: str, body: SetQuestionKnowledgeIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id or ""):
        raise HTTPException(400, "无效的题目 id")
    try:
        payload = body.codes if body.codes is not None else [item.model_dump() for item in body.items]
        saved = set_question_knowledge_points(question_id, payload)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_points": saved})


class AppSmsIn(BaseModel):
    phone: str


class AppLoginIn(BaseModel):
    phone: str
    code: str
    age_group: str = ""
    accept_minor_terms: bool = False
    accept_ip_terms: bool = False
    guardian_consent: bool = False
    terms_version: str = ""


class AppDeviceIn(BaseModel):
    platform: str
    push_token: str
    vendor: str = ""
    brand: str = ""
    app_version: str = ""


class AppKnowledgeQueryIn(BaseModel):
    codes: list[str] = []
    match: str = "any"
    type_code: str = ""


class AppOrderIn(BaseModel):
    plan: str
    channel: str
    scene: str = "qr"


def _client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    if request.client:
        return request.client.host
    return "127.0.0.1"


@app.get("/api/app/config")
def api_app_config() -> JSONResponse:
    return JSONResponse(app_runtime_config())


@app.post("/api/app/auth/sms")
def api_app_sms(body: AppSmsIn) -> JSONResponse:
    try:
        data = send_sms_code(body.phone.strip())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return JSONResponse(data)


@app.post("/api/app/auth/login")
def api_app_login(body: AppLoginIn) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = login_with_sms(
            body.phone.strip(),
            body.code.strip(),
            age_group=body.age_group,
            accept_minor_terms=body.accept_minor_terms,
            accept_ip_terms=body.accept_ip_terms,
            guardian_consent=body.guardian_consent,
            terms_version=body.terms_version,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(data)


@app.get("/api/app/me")
def api_app_me(user: dict = Depends(_app_user)) -> JSONResponse:
    return JSONResponse({"ok": True, "user": public_user(user)})


@app.post("/api/app/orders")
def api_app_create_order(
    body: AppOrderIn,
    request: Request,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = create_order(
            user["id"],
            body.plan.strip(),
            body.channel.strip(),
            body.scene.strip() or "qr",
            client_ip=_client_ip(request),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "order": data})


@app.get("/api/app/orders/{order_id}")
def api_app_get_order(order_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", order_id or ""):
        raise HTTPException(400, "无效的订单 id")
    try:
        row = load_order(order_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if str(row.get("user_id")) != str(user.get("id")):
        raise HTTPException(404, "订单不存在")
    return JSONResponse({"ok": True, "order": public_order(row)})


@app.post("/api/app/orders/{order_id}/mock-pay")
def api_app_mock_pay(order_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", order_id or ""):
        raise HTTPException(400, "无效的订单 id")
    from word_math_md.app_pay import pay_provider

    if pay_provider() != "dev":
        raise HTTPException(403, "正式环境不能使用模拟支付")
    try:
        row = load_order(order_id)
        if str(row.get("user_id")) != str(user.get("id")):
            raise ValueError("订单不存在")
        order = fulfill_order(order_id, transaction_id="mock")
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return JSONResponse({"ok": True, "order": order, "user": public_user(user)})


@app.get("/api/app/pay/mock/{order_id}")
def api_app_mock_page(order_id: str, token: str = "") -> HTMLResponse:
    try:
        verify_mock_token(order_id, token)
        html = mock_page_html(order_id, token)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return HTMLResponse(html)


@app.post("/api/app/pay/mock/{order_id}")
def api_app_mock_page_confirm(order_id: str, token: str = "") -> HTMLResponse:
    from word_math_md.app_pay import pay_provider

    if pay_provider() != "dev":
        raise HTTPException(403, "正式环境不能使用模拟支付")
    try:
        verify_mock_token(order_id, token)
        fulfill_order(order_id, transaction_id="mock")
    except ValueError as exc:
        return HTMLResponse(mock_result_html(False, str(exc)), status_code=400)
    return HTMLResponse(mock_result_html(True, "会员已开通，请返回 App。"))


@app.post("/api/app/pay/wechat/notify")
async def api_wechat_notify(request: Request):
    try:
        body = json.loads((await request.body()).decode("utf-8") or "{}")
        data = handle_wechat_notify(body)
    except Exception as exc:
        raise HTTPException(400, str(exc)) from exc
    return JSONResponse(data)


@app.post("/api/app/pay/alipay/notify")
async def api_alipay_notify(request: Request):
    form = await request.form()
    params = {str(k): str(v) for k, v in form.items()}
    return PlainTextResponse(handle_alipay_notify(params))


@app.get("/api/app/papers")
def api_app_papers(
    user: dict = Depends(_app_user),
    province: str | None = None,
    gaokao_paper: str | None = None,
    q: str | None = None,
    semester: str | None = None,
    exam_type: str | None = None,
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    _require_member(user)
    try:
        papers = slim_papers(
            province=province,
            gaokao_paper=gaokao_paper,
            q=q,
            semester=semester,
            exam_type=exam_type,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(
        {"ok": True, "papers": papers, "filters": paper_filter_options()}
    )


@app.get("/api/app/papers/{paper_id}/preview")
def api_app_paper_preview(paper_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    _require_member(user)
    try:
        data = rewrite_preview_payload(build_paper_preview(paper_id))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    data["katex"] = app_runtime_config()["katex"]
    return JSONResponse(data)


@app.get("/api/app/papers/{paper_id}/pdf")
def api_app_paper_pdf(paper_id: str, user: dict = Depends(_app_user)) -> Response:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    _require_member(user)
    try:
        data = rewrite_preview_payload(build_paper_preview(paper_id))
        pdf = html_to_pdf_bytes(paper_stem_html(data))
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(500, f"生成 PDF 失败：{exc}") from exc
    paper = data.get("paper") or {}
    name = pdf_filename(str(paper.get("title") or paper.get("paper_code") or "试卷"))
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
        },
    )


@app.get("/api/app/ocr-status")
def api_app_ocr_status(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    data = ocr_configured()
    data["ok"] = True
    return JSONResponse(data)


@app.post("/api/app/papers/{paper_id}/grade-sheet")
async def api_app_grade_sheet(
    paper_id: str,
    user: dict = Depends(_app_user),
    files: list[UploadFile] = File(default=[]),
    student_name: str = Form(""),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", paper_id or ""):
        raise HTTPException(400, "无效的试卷 id")
    _require_member(user)
    images: list[tuple[bytes, str]] = []
    for item in files:
        raw = await item.read()
        if not raw:
            continue
        images.append((raw, item.content_type or ""))
    if not images:
        raise HTTPException(400, "请至少拍摄或选择一张答卷照片。")
    name = (student_name or "").strip() or str(user.get("nickname") or user.get("phone") or "")
    try:
        paper = get_paper_questions(paper_id)
        questions = paper.get("questions") or []
        ocr = ocr_images(images, questions=questions)
        report = grade_paper(questions, ocr.get("answers_by_no") or {})
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    sheet_id, persist_error = _persist_sheet(
        paper_id,
        report,
        name,
        ocr.get("engine") or "",
        ocr.get("ocr_text") or "",
    )
    return JSONResponse(
        _grade_report_payload(
            report,
            ocr_engine=ocr.get("engine") or "",
            ocr_text=ocr.get("ocr_text") or "",
            persist_error=persist_error,
            sheet_id=sheet_id,
            student_id=str(user.get("id") or name),
            questions=questions,
        )
    )


@app.get("/api/app/daily")
def api_app_daily(session_id: str = "", user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    payload = dict(_daily_or_503(session_id))
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.post("/api/app/daily/start")
def api_app_daily_start(body: DailyStartIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        payload = start_daily_round(
            body.count,
            body.session_id,
            str(user.get("id") or body.student_id),
            body.question_ids,
            body.review_item_id,
            knowledge_code=body.knowledge_code,
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "开始失败"))
    payload = dict(payload)
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.post("/api/app/daily/next")
def api_app_daily_next(body: DailySessionIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    payload = next_daily_question(body.session_id)
    if not payload.get("ok"):
        raise HTTPException(400, str(payload.get("message") or "还不能进入下一题"))
    payload = dict(payload)
    payload["katex"] = app_runtime_config()["katex"]
    return JSONResponse(payload)


@app.get("/api/app/daily/hint")
def api_app_daily_hint(session_id: str, question_id: str, level: int = 1, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_daily_hint(session_id, question_id, level)


@app.post("/api/app/daily/check")
def api_app_daily_check(body: DailyAnswerIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_daily_check(body)


@app.post("/api/app/daily/step")
def api_app_daily_step(body: DailyAnswerIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_daily_step(body)


@app.post("/api/app/daily/variant")
def api_app_daily_variant(body: DailyAnswerIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_daily_variant(body)


@app.post("/api/app/daily/variant-check")
def api_app_daily_variant_check(body: DailyAnswerIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_daily_variant_check(body)


@app.get("/api/app/knowledge-points")
def api_app_knowledge_points(user: dict = Depends(_app_user)) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    _require_member(user)
    try:
        points = list_catalog()
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse({"ok": True, "knowledge_points": points})


@app.get("/api/app/practice/knowledge-points")
def api_app_practice_knowledge_points(user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_knowledge_points()


@app.post("/api/app/practice/start")
def api_app_practice_start(body: PracticeStartIn, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    body.student_id = str(user.get("id") or "")
    return api_practice_start(body)


@app.get("/api/app/practice/session/{session_id}")
def api_app_practice_session(session_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_session(session_id)


@app.post("/api/app/practice/session/{session_id}/submit")
def api_app_practice_submit(
    session_id: str,
    body: PracticeAnswerIn,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    _require_member(user)
    return api_practice_submit(session_id, body)


@app.get("/api/app/practice/session/{session_id}/explain")
def api_app_practice_explain(session_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_explain(session_id)


@app.post("/api/app/practice/session/{session_id}/step")
def api_app_practice_step(
    session_id: str,
    body: PracticeAnswerIn,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    _require_member(user)
    return api_practice_step(session_id, body)


@app.post("/api/app/practice/session/{session_id}/variant")
def api_app_practice_variant(session_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_variant(session_id)


@app.post("/api/app/practice/session/{session_id}/variant-check")
def api_app_practice_variant_check(
    session_id: str,
    body: PracticeAnswerIn,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    _require_member(user)
    return api_practice_variant_check(session_id, body)


@app.post("/api/app/practice/session/{session_id}/next")
def api_app_practice_next(session_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_next(session_id)


@app.post("/api/app/practice/session/{session_id}/finish")
def api_app_practice_finish(session_id: str, user: dict = Depends(_app_user)) -> JSONResponse:
    _require_member(user)
    return api_practice_finish(session_id)


@app.post("/api/app/questions-by-knowledge")
def api_app_questions_by_knowledge(
    body: AppKnowledgeQueryIn,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    _require_member(user)
    try:
        data = list_questions_by_knowledge(
            body.codes,
            match=body.match,
            type_code=(body.type_code or "").strip(),
        )
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    slim = []
    for q in data.get("questions") or []:
        slim.append(
            {
                "id": q.get("id"),
                "paper_id": q.get("paper_id"),
                "paper_title": q.get("paper_title"),
                "question_no": q.get("question_no"),
                "type_code": q.get("type_code"),
                "stem_text": (q.get("stem_text") or "")[:240],
                "score": q.get("score"),
                "knowledge_codes": q.get("knowledge_codes") or [],
            }
        )
    return JSONResponse(
        {
            "ok": True,
            "codes": data.get("codes") or [],
            "match": data.get("match") or "any",
            "questions": slim,
        }
    )


@app.post("/api/app/practice/preview")
def api_app_practice_preview(
    body: PracticePreviewIn,
    user: dict = Depends(_app_user),
) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    _require_member(user)
    try:
        rows = get_questions_by_ids(body.question_ids)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    if not rows:
        raise HTTPException(400, "没有可预览的题目，请先选择题目。")
    numbered = []
    for i, row in enumerate(rows, start=1):
        item = dict(row)
        item["question_no"] = i
        numbered.append(item)
    source = questions_to_markdown(numbered)
    dest = WORK / "preview-bank" / "app-practice"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True, exist_ok=True)
    src = dest / "paper.md"
    src.write_text(source, encoding="utf-8")
    try:
        data = parse_markdown_like_gaokao(src)
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    parsed = data.get("questions") or []
    for i, item in enumerate(parsed):
        dbq = numbered[i] if i < len(numbered) else None
        if not dbq:
            continue
        item["question_id"] = dbq.get("id")
        item["type_code"] = dbq.get("type_code") or ""
        item["score"] = dbq.get("score")
        item["knowledge_points"] = dbq.get("knowledge_points") or []
        item["paper_title"] = dbq.get("paper_title") or ""
        item["source_question_no"] = dbq.get("source_question_no")
    data["ok"] = True
    data["questions"] = parsed
    data["katex"] = app_runtime_config()["katex"]
    return JSONResponse(rewrite_preview_payload(data))


@app.post("/api/app/devices")
def api_app_devices(body: AppDeviceIn, user: dict = Depends(_app_user)) -> JSONResponse:
    if not exam_bank_configured():
        raise HTTPException(503, "未配置 Supabase 题库。")
    try:
        data = register_device(user["id"], body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(500, str(exc)) from exc
    return JSONResponse(data)


if KATEX_DIR.is_dir():
    app.mount("/vendor/katex", StaticFiles(directory=str(KATEX_DIR)), name="katex")

STATIC_DIR = Path(__file__).resolve().parent / "static"
if STATIC_DIR.is_dir():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def run() -> None:
    import uvicorn

    uvicorn.run("word_math_md.server:app", host=HOST, port=PORT, reload=False)


if __name__ == "__main__":
    run()
