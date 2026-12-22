"""Read and seed the high-school math formula library."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from word_math_md.exam_bank import _client, list_knowledge_points
from word_math_md.formula_data import FORMULA_ROWS
from word_math_md.gaokao_knowledge_data import GAOKAO_KNOWLEDGE_POINTS

SEMESTER_ORDER = []
for _code, _semester, _major, _minor in GAOKAO_KNOWLEDGE_POINTS:
    if _semester not in SEMESTER_ORDER:
        SEMESTER_ORDER.append(_semester)

_KP_META = {
    code: {"semester": semester, "major_category": major, "minor_category": minor}
    for code, semester, major, minor in GAOKAO_KNOWLEDGE_POINTS
}


def formula_catalog() -> list[dict[str, Any]]:
    rows = []
    for index, (formula_code, knowledge_code, title, latex) in enumerate(FORMULA_ROWS, start=1):
        meta = _KP_META.get(knowledge_code) or {}
        rows.append(
            {
                "formula_code": formula_code,
                "knowledge_code": knowledge_code,
                "title": title,
                "formula_latex": latex,
                "semester": meta.get("semester") or "",
                "major_category": meta.get("major_category") or "",
                "minor_category": meta.get("minor_category") or "",
                "sort_order": index,
            }
        )
    return rows


def seed_formula_library() -> dict[str, Any]:
    catalog = formula_catalog()
    client = _client()
    existing = client.table("math_formulas").select("formula_code").execute()
    have = {str(row.get("formula_code") or "") for row in (existing.data or [])}
    now = datetime.now(timezone.utc).isoformat()
    payload = []
    for item in catalog:
        payload.append(
            {
                "formula_code": item["formula_code"],
                "formula_latex": item["formula_latex"],
                "title": item["title"],
                "knowledge_code": item["knowledge_code"],
                "semester": item["semester"],
                "sort_order": item["sort_order"],
                "updated_at": now,
            }
        )
    for start in range(0, len(payload), 40):
        client.table("math_formulas").upsert(
            payload[start : start + 40], on_conflict="formula_code"
        ).execute()
    inserted = sum(1 for item in payload if item["formula_code"] not in have)
    return {"ok": True, "total": len(payload), "inserted": inserted, "updated": len(payload) - inserted}


def list_formula_semesters() -> list[dict[str, Any]]:
    client = _client()
    res = client.table("math_formulas").select("semester").execute()
    counts: dict[str, int] = {}
    for row in res.data or []:
        semester = str(row.get("semester") or "").strip() or "未分学期"
        counts[semester] = counts.get(semester, 0) + 1
    ordered = [name for name in SEMESTER_ORDER if name in counts]
    extra = sorted(name for name in counts if name not in SEMESTER_ORDER)
    return [{"semester": name, "count": counts[name]} for name in ordered + extra]


def list_formulas(semester: str = "", category: str = "") -> list[dict[str, Any]]:
    client = _client()
    query = (
        client.table("math_formulas")
        .select("formula_code,formula_latex,title,knowledge_code,semester,sort_order")
        .order("sort_order")
        .limit(2000)
    )
    wanted = (semester or "").strip()
    if wanted:
        query = query.eq("semester", wanted)
    res = query.execute()
    points = {str(item.get("code") or ""): item for item in list_knowledge_points(limit=2000)}
    wanted_category = (category or "").strip()
    out = []
    for row in res.data or []:
        code = str(row.get("knowledge_code") or "")
        point = points.get(code) or {}
        major = str(point.get("major_category") or "")
        if wanted_category and major != wanted_category:
            continue
        out.append(
            {
                "formula_code": row.get("formula_code") or "",
                "title": row.get("title") or "",
                "formula_latex": row.get("formula_latex") or "",
                "knowledge_code": code,
                "knowledge_description": point.get("description") or point.get("minor_category") or "",
                "major_category": major,
                "minor_category": point.get("minor_category") or "",
                "semester": row.get("semester") or "",
                "sort_order": row.get("sort_order") or 0,
            }
        )
    return out


def list_formula_categories(semester: str = "") -> list[dict[str, Any]]:
    rows = list_formulas(semester)
    counts: dict[str, int] = {}
    order: list[str] = []
    for item in rows:
        name = str(item.get("major_category") or "").strip() or "未分类"
        if name not in counts:
            order.append(name)
            counts[name] = 0
        counts[name] += 1
    return [{"category": name, "count": counts[name]} for name in order]
