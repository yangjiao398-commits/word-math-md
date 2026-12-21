"""Pick one daily question and reveal it in short steps."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Any

from word_math_md.exam_bank import (
    _client,
    get_deepseek_animation,
    get_questions_by_ids,
    list_questions_by_knowledge,
)
from word_math_md.sheet_grade import answers_match, normalize_blank

_FORMULA = re.compile(r"\$\$([\s\S]+?)\$\$|\$([^$]+)\$")
_SENTENCE = re.compile(r"[^。！？\n]+[。！？]?")
_VARIANT_CACHE: dict[str, dict[str, Any]] = {}
_DAY_CACHE: dict[str, Any] = {}


def today_key(day: date | None = None) -> str:
    return (day or date.today()).isoformat()


def choose_question_id(
    day: str,
    knowledge_code: str,
    question_ids: list[str],
    avoid_id: str = "",
) -> str:
    ids = sorted({str(item) for item in question_ids if str(item).strip()})
    if avoid_id and len(ids) > 1:
        ids = [item for item in ids if item != avoid_id]
    if not ids:
        return ""
    digest = hashlib.sha256(f"{day}|{knowledge_code}|{','.join(ids)}".encode("utf-8")).hexdigest()
    return ids[int(digest[:8], 16) % len(ids)]


def first_formula(*texts: str) -> str:
    for text in texts:
        match = _FORMULA.search(text or "")
        if not match:
            continue
        body = (match.group(1) or match.group(2) or "").strip()
        if body:
            return body
    return ""


def first_sentence(text: str, limit: int = 80) -> str:
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if not cleaned:
        return ""
    match = _SENTENCE.search(cleaned)
    sentence = (match.group(0) if match else cleaned).strip()
    return sentence[:limit]


def hint_text(question: dict[str, Any], level: int, knowledge: dict[str, str], watch_caption: str = "") -> str:
    code = knowledge.get("code") or ""
    description = knowledge.get("description") or ""
    if level <= 1:
        if code and description:
            return f"这题用到：{code} {description}"
        if code:
            return f"这题用到知识点 {code}"
        return "先看题目在问什么，再决定用哪条知识。"
    if level == 2:
        caption = first_sentence(watch_caption, 120)
        if caption:
            return caption
        analysis = first_sentence(str(question.get("analysis_md") or ""), 120)
        if analysis:
            return analysis
        return "按题目条件往下写一步，先不要看完整详解。"
    solution = str(question.get("solution_md") or question.get("analysis_md") or "").strip()
    answer = str(question.get("answer_md") or "").strip()
    parts = []
    if answer:
        parts.append("答案：" + answer)
    if solution:
        parts.append(solution)
    return "\n\n".join(parts) or "这道题还没有详解。"


def formula_card(question: dict[str, Any], knowledge: dict[str, str]) -> dict[str, str]:
    description = (knowledge.get("description") or "").strip()
    formula = first_formula(
        str(question.get("analysis_md") or ""),
        str(question.get("solution_md") or ""),
        str(question.get("stem_md") or ""),
    )
    example = first_sentence(str(question.get("analysis_md") or ""), 60)
    return {
        "when": description or "做到这一步时再用这条知识",
        "formula": formula,
        "example": example,
    }


def public_question(question: dict[str, Any]) -> dict[str, Any]:
    options = []
    for opt in question.get("options") or []:
        if not isinstance(opt, dict):
            continue
        label = str(opt.get("label") or "").strip()
        if not label:
            continue
        options.append({"label": label, "content_md": str(opt.get("content_md") or "")})
    return {
        "id": question.get("id"),
        "question_no": question.get("question_no"),
        "type_code": question.get("type_code") or "",
        "stem_md": question.get("stem_md") or "",
        "paper_title": question.get("paper_title") or "",
        "options": options,
    }


def check_answer(question: dict[str, Any], student: str) -> dict[str, Any]:
    expected = str(question.get("answer_md") or "")
    kind = str(question.get("type_code") or "")
    ok, status = answers_match(kind, expected, student)
    if not ok and kind not in {"single_choice", "multi_choice", "fill_blank"}:
        got = normalize_blank(student)
        want = normalize_blank(expected)
        if got and want and len(got) >= 1 and got in want:
            ok, status = True, "graded"
    return {"correct": bool(ok), "status": status}


def remember_variant(question_id: str, variant: dict[str, Any]) -> None:
    _VARIANT_CACHE[question_id] = variant


def cached_variant(question_id: str) -> dict[str, Any] | None:
    return _VARIANT_CACHE.get(question_id)


def public_variant(variant: dict[str, Any]) -> dict[str, Any]:
    options = []
    for opt in variant.get("options") or []:
        if not isinstance(opt, dict):
            continue
        label = str(opt.get("label") or "").strip()
        if label:
            options.append({"label": label, "content_md": str(opt.get("content_md") or "")})
    return {
        "supported": bool(variant.get("supported")),
        "stem_md": str(variant.get("stem_md") or ""),
        "options": options,
        "message": str(variant.get("message") or ""),
    }


def _recent_miss() -> dict[str, str]:
    try:
        return _recent_miss_query()
    except Exception:
        return {}


def _recent_miss_query() -> dict[str, str]:
    client = _client()
    sheets = (
        client.table("answer_sheets")
        .select("id,created_at")
        .order("created_at", desc=True)
        .limit(20)
        .execute()
    )
    sheet_ids = [row["id"] for row in (sheets.data or []) if row.get("id")]
    if not sheet_ids:
        return {}
    items = (
        client.table("answer_sheet_items")
        .select("sheet_id,question_id,is_correct")
        .in_("sheet_id", sheet_ids)
        .eq("is_correct", False)
        .execute()
    )
    order = {sheet_id: index for index, sheet_id in enumerate(sheet_ids)}
    wrong = [
        row
        for row in (items.data or [])
        if row.get("question_id") and row.get("sheet_id") in order
    ]
    wrong.sort(key=lambda row: order.get(row.get("sheet_id"), 999))
    ordered_ids: list[str] = []
    for row in wrong:
        question_id = str(row.get("question_id") or "")
        if question_id and question_id not in ordered_ids:
            ordered_ids.append(question_id)
    if not ordered_ids:
        return {}
    res = (
        client.table("questions")
        .select("id,knowledge_codes")
        .in_("id", ordered_ids[:20])
        .execute()
    )
    codes_by_id = {
        str(row.get("id")): [str(code) for code in (row.get("knowledge_codes") or []) if str(code).strip()]
        for row in (res.data or [])
    }
    for question_id in ordered_ids:
        codes = codes_by_id.get(question_id) or []
        if codes:
            return {"question_id": question_id, "knowledge_code": codes[0]}
    return {"question_id": ordered_ids[0], "knowledge_code": ""}


def _tagged_question_ids() -> list[str]:
    client = _client()
    res = client.table("questions").select("id,knowledge_codes").limit(400).execute()
    ids = []
    for row in res.data or []:
        codes = row.get("knowledge_codes") or []
        if row.get("id") and codes:
            ids.append(str(row["id"]))
    return ids


def _knowledge_meta(code: str, question: dict[str, Any]) -> dict[str, str]:
    for item in question.get("knowledge_points") or []:
        if str(item.get("code") or "") == code:
            return {"code": code, "description": str(item.get("description") or "")}
    if not code:
        return {"code": "", "description": ""}
    client = _client()
    res = (
        client.table("knowledge_points")
        .select("code,description")
        .eq("code", code)
        .limit(1)
        .execute()
    )
    if res.data:
        return {"code": code, "description": str(res.data[0].get("description") or "")}
    return {"code": code, "description": ""}


def _scene_href(question_id: str, until: int) -> str:
    return (
        "/static/plane-player.html?scene="
        f"/api/exam-bank/questions/{question_id}/deepseek-animation/scene"
        f"&embed=1&auto=1&until={until}"
    )


def _watch(question_id: str) -> dict[str, Any]:
    try:
        saved = get_deepseek_animation(question_id)
    except Exception:
        saved = None
    if not saved:
        return {
            "kind": "read",
            "title": "先读题",
            "caption": "先看题目在问什么，标出已知条件。看完再动手。",
            "href": "",
            "next": {
                "title": "再看下一步",
                "caption": "按题目条件往下想一步，然后再试。",
                "href": "",
            },
        }
    scene = saved.get("scene") or {}
    steps = scene.get("steps") if isinstance(scene, dict) else None
    first = steps[0] if isinstance(steps, list) and steps and isinstance(steps[0], dict) else {}
    second = steps[1] if isinstance(steps, list) and len(steps) > 1 and isinstance(steps[1], dict) else {}
    return {
        "kind": "animation",
        "title": str(first.get("title") or "审题"),
        "caption": str(first.get("caption") or "先看审题这一步。"),
        "href": _scene_href(question_id, 1),
        "next": {
            "title": str(second.get("title") or "再看下一步"),
            "caption": str(second.get("caption") or "看完这一步，再做一次。"),
            "href": _scene_href(question_id, 2) if second else _scene_href(question_id, 1),
        },
    }


def load_daily(day: str | None = None) -> dict[str, Any]:
    day_key = day or today_key()
    if day is None and _DAY_CACHE.get("day") == day_key and _DAY_CACHE.get("payload"):
        return _DAY_CACHE["payload"]
    miss = _recent_miss()
    knowledge_code = miss.get("knowledge_code") or ""
    avoid_id = miss.get("question_id") or ""
    reason = "recent_miss" if knowledge_code else "daily_pick"
    if knowledge_code:
        found = list_questions_by_knowledge([knowledge_code], limit=200)
        candidates = [str(item.get("id")) for item in (found.get("questions") or []) if item.get("id")]
    else:
        candidates = _tagged_question_ids()
        reason = "daily_pick"
    question_id = choose_question_id(day_key, knowledge_code or "all", candidates, avoid_id)
    if not question_id and candidates:
        question_id = choose_question_id(day_key, "all", candidates)
    if not question_id:
        return {"ok": False, "message": "题库里还没有已关联知识点的题目。请先给题目勾选知识点。"}
    rows = get_questions_by_ids([question_id])
    if not rows:
        return {"ok": False, "message": "今日题目读取失败。"}
    question = rows[0]
    codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
    code = knowledge_code or (codes[0] if codes else "")
    knowledge = _knowledge_meta(code, question)
    watch = _watch(question_id)
    payload = {
        "ok": True,
        "day": day_key,
        "reason": reason,
        "knowledge": knowledge,
        "question": public_question(question),
        "watch": watch,
        "formula": formula_card(question, knowledge),
        "hint_levels": 3,
    }
    if day is None:
        _DAY_CACHE.clear()
        _DAY_CACHE.update({"day": day_key, "payload": payload, "question": question})
    return payload


def load_daily_question(question_id: str) -> dict[str, Any] | None:
    daily = load_daily()
    if not daily.get("ok"):
        return None
    current = (daily.get("question") or {}).get("id")
    if current != question_id:
        return None
    cached = _DAY_CACHE.get("question")
    if isinstance(cached, dict) and cached.get("id") == question_id:
        return cached
    rows = get_questions_by_ids([question_id])
    return rows[0] if rows else None
