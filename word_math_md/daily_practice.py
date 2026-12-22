"""Pick a daily round and reveal each question in short steps."""

from __future__ import annotations

import hashlib
import html
import json
import re
import tempfile
import threading
import uuid
from datetime import date
from pathlib import Path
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
_DAILY_LOCK = threading.Lock()
_DAILY_SESSIONS: dict[str, dict[str, Any]] = {}
_DAILY_STORE = Path(tempfile.gettempdir()) / "word-math-md-daily-sessions.json"
_MAX_DAILY_COUNT = 20


_ESCAPED_BREAK = re.compile(r"\\n(?![A-Za-z])")


def unescape_markup(text: Any) -> str:
    value = str(text or "")
    for _ in range(3):
        nxt = html.unescape(value)
        if nxt == value:
            return value
        value = nxt
    return value


def reveal_markup(text: Any) -> str:
    return _ESCAPED_BREAK.sub("\n", unescape_markup(text))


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
        analysis = first_sentence(unescape_markup(question.get("analysis_md")), 120)
        if analysis:
            return analysis
        return "按题目条件往下写一步，先不要看完整详解。"
    solution = unescape_markup(question.get("solution_md") or question.get("analysis_md")).strip()
    answer = unescape_markup(question.get("answer_md")).strip()
    parts = []
    if answer:
        parts.append("答案：" + answer)
    if solution:
        parts.append(solution)
    return "\n\n".join(parts) or "这道题还没有详解。"


def formula_card(question: dict[str, Any], knowledge: dict[str, str]) -> dict[str, str]:
    description = (knowledge.get("description") or "").strip()
    formula = first_formula(
        unescape_markup(question.get("analysis_md")),
        unescape_markup(question.get("solution_md")),
        unescape_markup(question.get("stem_md")),
    )
    example = first_sentence(unescape_markup(question.get("analysis_md")), 60)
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
        options.append({"label": label, "content_md": unescape_markup(opt.get("content_md"))})
    return {
        "id": question.get("id"),
        "question_no": question.get("question_no"),
        "type_code": question.get("type_code") or "",
        "stem_md": unescape_markup(question.get("stem_md")),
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


def cached_session_variant(session_id: str, question_id: str) -> dict[str, Any] | None:
    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return None
        variants = session.get("variants") if isinstance(session.get("variants"), dict) else {}
        variant = variants.get(question_id) if isinstance(variants, dict) else None
        return variant if isinstance(variant, dict) else None


def public_variant(variant: dict[str, Any]) -> dict[str, Any]:
    options = []
    for opt in variant.get("options") or []:
        if not isinstance(opt, dict):
            continue
        label = str(opt.get("label") or "").strip()
        if label:
            options.append({"label": label, "content_md": unescape_markup(opt.get("content_md"))})
    payload = {
        "supported": bool(variant.get("supported")),
        "stem_md": unescape_markup(variant.get("stem_md")),
        "options": options,
        "message": str(variant.get("message") or ""),
    }
    if variant.get("checked"):
        payload["checked"] = True
        payload["correct"] = bool(variant.get("checked_correct"))
        payload["answer"] = reveal_markup(variant.get("answer") or variant.get("answer_md") or "")
        payload["analysis_md"] = reveal_markup(variant.get("analysis_md") or "")
        payload["solution_md"] = reveal_markup(variant.get("solution_md") or "")
    return payload


def mark_variant_checked(variant: dict[str, Any], correct: bool) -> dict[str, Any]:
    variant["checked"] = True
    variant["checked_correct"] = bool(correct)
    return variant


def variant_reviewed(variant: Any) -> bool:
    return isinstance(variant, dict) and bool(variant.get("checked"))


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
        "caption": unescape_markup(first.get("caption") or "先看审题这一步。"),
        "href": _scene_href(question_id, 1),
        "next": {
            "title": str(second.get("title") or "再看下一步"),
            "caption": unescape_markup(second.get("caption") or "看完这一步，再做一次。"),
            "href": _scene_href(question_id, 2) if second else _scene_href(question_id, 1),
        },
    }


def choose_question_ids(
    day: str,
    knowledge_code: str,
    question_ids: list[str],
    count: int,
    avoid_id: str = "",
) -> list[str]:
    ids = sorted({str(item) for item in question_ids if str(item).strip()})
    if avoid_id and len(ids) > 1:
        ids = [item for item in ids if item != avoid_id]
    ranked = sorted(
        ids,
        key=lambda item: hashlib.sha256(f"{day}|{knowledge_code}|{item}".encode("utf-8")).hexdigest(),
    )
    return ranked[: max(0, count)]


def _load_daily_store() -> None:
    if _DAILY_SESSIONS or not _DAILY_STORE.exists():
        return
    try:
        data = json.loads(_DAILY_STORE.read_text(encoding="utf-8"))
    except Exception:
        return
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict):
                _DAILY_SESSIONS[str(key)] = value


def _save_daily_store() -> None:
    try:
        _DAILY_STORE.write_text(json.dumps(_DAILY_SESSIONS, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception:
        return


def _daily_pool(student_id: str = "") -> tuple[list[str], str, str, str]:
    from word_math_md.learning_store import weakest_knowledge

    miss = _recent_miss()
    knowledge_code = miss.get("knowledge_code") or weakest_knowledge(student_id)
    avoid_id = miss.get("question_id") or ""
    reason = "recent_miss" if miss.get("knowledge_code") else ("profile_weak" if knowledge_code else "daily_pick")
    if knowledge_code:
        found = list_questions_by_knowledge([knowledge_code], limit=200)
        candidates = [str(item.get("id")) for item in (found.get("questions") or []) if item.get("id")]
    else:
        candidates = _tagged_question_ids()
    if len(candidates) < _MAX_DAILY_COUNT:
        extra = [qid for qid in _tagged_question_ids() if qid not in candidates]
        candidates.extend(extra)
    return candidates, reason, knowledge_code, avoid_id


def _session_question(session: dict[str, Any]) -> dict[str, Any] | None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    if index >= len(queue):
        return None
    qid = str(queue[index] or "")
    rows = session.get("questions") if isinstance(session.get("questions"), dict) else {}
    row = rows.get(qid) if isinstance(rows, dict) else None
    return row if isinstance(row, dict) else None


def _session_coach(session: dict[str, Any], question: dict[str, Any]) -> dict[str, Any]:
    from word_math_md.step_coach import new_coach

    qid = str(question.get("id") or "")
    coaches = session.setdefault("coaches", {})
    coach = coaches.get(qid)
    if not isinstance(coach, dict):
        coach = new_coach(_daily_steps(question))
        coaches[qid] = coach
    return coach


def _daily_payload(session: dict[str, Any]) -> dict[str, Any]:
    from word_math_md.step_coach import public_coach

    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    total = len(queue)
    question = None if session.get("ended") else _session_question(session)
    if question is None:
        session["ended"] = True
        return {
            "ok": True,
            "need_count": False,
            "session_id": session.get("id"),
            "ended": True,
            "day": session.get("day") or today_key(),
            "progress": {"current_no": total, "total": total, "mastered": True},
            "summary": {"total": total, "answered": total},
            "question": None,
            "coach": None,
        }
    coach = _session_coach(session, question)
    codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
    knowledge = _knowledge_meta(str(session.get("knowledge_code") or (codes[0] if codes else "")), question)
    variants = session.get("variants") if isinstance(session.get("variants"), dict) else {}
    saved_variant = variants.get(str(question.get("id") or "")) if isinstance(variants, dict) else None
    payload = {
        "ok": True,
        "need_count": False,
        "session_id": session.get("id"),
        "ended": False,
        "day": session.get("day") or today_key(),
        "reason": session.get("reason") or "daily_pick",
        "knowledge": knowledge,
        "question": public_question(question),
        "has_steps": bool(_daily_steps(question)),
        "coach": public_coach(coach, _daily_steps(question)),
        "progress": {
            "current_no": index + 1,
            "total": total,
            "mastered": bool(coach.get("mastered")),
        },
        "hint_levels": 0,
        "max_count": _MAX_DAILY_COUNT,
        "student_id": session.get("student_id") or "",
        "review_item_id": session.get("review_item_id") or "",
        "help": _session_help(session, question, coach),
        "hint_policy": session.get("hint_policy") or "normal",
        "formula_first": bool(session.get("formula_first")),
    }
    if isinstance(saved_variant, dict) and saved_variant.get("supported"):
        payload["variant"] = public_variant(saved_variant)
    return payload


def start_daily_round(
    count: int,
    session_id: str = "",
    student_id: str = "",
    question_ids: list[str] | None = None,
    review_item_id: str = "",
    reason: str = "",
    knowledge_code: str = "",
) -> dict[str, Any]:
    with _DAILY_LOCK:
        _load_daily_store()
        resume_id = (session_id or "").strip()
        if resume_id and resume_id in _DAILY_SESSIONS and not _DAILY_SESSIONS[resume_id].get("ended"):
            payload = _daily_payload(_DAILY_SESSIONS[resume_id])
            _save_daily_store()
            return payload
        fixed = [str(item).strip() for item in (question_ids or []) if str(item).strip()]
        try:
            wanted = int(count)
        except (TypeError, ValueError):
            wanted = 0
        if fixed:
            wanted = min(len(fixed), _MAX_DAILY_COUNT)
        if wanted < 1 or wanted > _MAX_DAILY_COUNT:
            return {"ok": False, "message": f"请选择 1 到 {_MAX_DAILY_COUNT} 道题。"}
        day_key = today_key()
        wanted_code = (knowledge_code or "").strip()
        if fixed:
            picked = fixed[:wanted]
            knowledge_code = wanted_code
            pick_reason = reason or "fixed"
        elif wanted_code:
            from word_math_md.learning_store import questions_for_knowledge

            picked = [str(item.get("id") or "") for item in questions_for_knowledge(wanted_code, wanted, easy_first=True) if item.get("id")]
            knowledge_code = wanted_code
            pick_reason = reason or "knowledge"
            if not picked:
                candidates, pick_reason, knowledge_code, avoid_id = _daily_pool(student_id)
                picked = choose_question_ids(day_key, knowledge_code or "all", candidates, wanted, avoid_id)
                pick_reason = reason or "knowledge_fallback"
        else:
            candidates, pick_reason, knowledge_code, avoid_id = _daily_pool(student_id)
            picked = choose_question_ids(day_key, knowledge_code or "all", candidates, wanted, avoid_id)
        if not picked:
            return {"ok": False, "message": "题库里还没有已关联知识点的题目。请先给题目勾选知识点。"}
        rows = get_questions_by_ids(picked)
        by_id = {str(row.get("id") or ""): row for row in rows}
        queue = [qid for qid in picked if qid in by_id]
        if not queue:
            return {"ok": False, "message": "今日题目读取失败。"}
        first = by_id.get(queue[0]) or {}
        first_codes = [str(code) for code in (first.get("knowledge_codes") or []) if str(code).strip()]
        if not knowledge_code and first_codes:
            knowledge_code = first_codes[0]
        session = {
            "id": str(uuid.uuid4()),
            "day": day_key,
            "reason": pick_reason,
            "knowledge_code": knowledge_code,
            "student_id": student_id,
            "review_item_id": review_item_id,
            "queue": queue,
            "index": 0,
            "questions": {qid: by_id[qid] for qid in queue},
            "coaches": {},
            "variants": {},
            "ended": False,
        }
        try:
            from word_math_md.learning_store import help_for_knowledge, hint_policy

            policy = hint_policy(student_id, knowledge_code)
            session["hint_policy"] = policy
            if policy == "strong" and knowledge_code:
                session["formula_first"] = True
                session["help"] = help_for_knowledge(knowledge_code)
                session["help"]["reason"] = "这个知识点的公式还需要先确认。先看公式，再开始做题。"
        except Exception:
            session["hint_policy"] = "normal"
        _DAILY_SESSIONS[session["id"]] = session
        payload = _daily_payload(session)
        if len(queue) < wanted:
            payload["message"] = f"题库里目前只有 {len(queue)} 道可用题，已按这个数量开始。"
        _save_daily_store()
        return payload


def get_daily_session(session_id: str) -> dict[str, Any] | None:
    with _DAILY_LOCK:
        _load_daily_store()
        session = _DAILY_SESSIONS.get((session_id or "").strip())
        if not session:
            return None
        payload = _daily_payload(session)
        _save_daily_store()
        return payload


def next_daily_question(session_id: str) -> dict[str, Any]:
    with _DAILY_LOCK:
        _load_daily_store()
        session = _DAILY_SESSIONS.get((session_id or "").strip())
        if not session:
            return {"ok": False, "message": "这一轮每日练习不存在，请重新选择题目数量。"}
        if session.get("ended"):
            return _daily_payload(session)
        question = _session_question(session)
        if not question:
            session["ended"] = True
            payload = _daily_payload(session)
            _save_daily_store()
            return payload
        coach = _session_coach(session, question)
        variants = session.get("variants") if isinstance(session.get("variants"), dict) else {}
        variant = variants.get(str(question.get("id") or "")) if isinstance(variants, dict) else None
        if not coach.get("mastered") and not variant_reviewed(variant):
            return {"ok": False, "message": "请先提交变式。提交后会给出正确答案和详解，然后可以进入下一题。"}
        session["index"] = int(session.get("index") or 0) + 1
        if _session_question(session) is None:
            session["ended"] = True
        payload = _daily_payload(session)
        _save_daily_store()
        return payload


def load_daily(day: str | None = None) -> dict[str, Any]:
    return {
        "ok": True,
        "need_count": True,
        "day": day or today_key(),
        "max_count": _MAX_DAILY_COUNT,
        "message": "先选择这次要做几道题。",
    }


def _daily_steps(question: dict[str, Any]) -> list[dict[str, Any]]:
    from word_math_md.solution_steps import ensure_question_steps

    return ensure_question_steps(question, persist=True)


def _session_for(session_id: str, question_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    _load_daily_store()
    session = _DAILY_SESSIONS.get((session_id or "").strip())
    if not session or session.get("ended"):
        return None, None
    question = _session_question(session)
    if not question or str(question.get("id") or "") != question_id:
        return session, None
    return session, question


def daily_hint(session_id: str, question_id: str) -> dict[str, Any]:
    from word_math_md.step_coach import next_solution_hint

    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        from word_math_md.learning_store import hint_policy

        coach = _session_coach(session, question)
        codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
        policy = hint_policy(str(session.get("student_id") or ""), str(session.get("knowledge_code") or (codes[0] if codes else "")))
        session["hint_policy"] = policy
        if policy == "light" and not coach.get("light_hint_used"):
            steps = _daily_steps(question)
            coach["light_hint_used"] = True
            payload = {
                "ok": True,
                "has_steps": bool(steps),
                "hint": str((steps[0] or {}).get("ask") or "先看题目在问什么，再自己写出第一步。") if steps else "先自己做完再提交。",
                "hints": [str((steps[0] or {}).get("ask") or "先看题目在问什么。")] if steps else [],
                "hint_level": 0,
                "hint_total": len(steps),
                "done": False,
            }
            _save_daily_store()
            return payload
        payload = next_solution_hint(coach, _daily_steps(question))
        _save_daily_store()
        return payload


def daily_check(session_id: str, question_id: str, answer: str) -> dict[str, Any]:
    from word_math_md.step_coach import after_original, public_coach

    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        coach = _session_coach(session, question)
        if coach.get("phase") not in {"answering", None}:
            return {"ok": False, "message": "原题已经提交过了。"}
        result = check_answer(question, answer)
        after_original(coach, _daily_steps(question), bool(result.get("correct")))
        independent = bool(result.get("correct")) and int(coach.get("hint_level") or 0) == 0 and not coach.get("light_hint_used")
        if result.get("correct") and independent:
            coach["message"] = "这题没有看提示，也没有看详解。你是自己做对的。下面做一道变式。"
        elif result.get("correct"):
            coach["message"] = "这题做对了。下次可以试着先不看提示。下面做一道变式。"
        session["last_original_correct"] = bool(result.get("correct"))
        session["last_independent"] = independent
        session["last_answer"] = answer
        _record_daily_attempt(
            session,
            question,
            answer,
            coach,
            bool(result.get("correct")),
            independent=independent,
            variant_correct=None,
        )
        payload = _daily_payload(session)
        payload.update(result)
        payload["coach"] = public_coach(coach, _daily_steps(question))
        _save_daily_store()
        return payload


def daily_step(session_id: str, question_id: str, answer: str) -> dict[str, Any]:
    from word_math_md.step_coach import continue_to_variant

    del answer
    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        result = continue_to_variant(_session_coach(session, question))
        if not result.get("ok"):
            return result
        payload = _daily_payload(session)
        _save_daily_store()
        return payload


def daily_variant_ready(session_id: str, question_id: str) -> dict[str, Any]:
    from word_math_md.step_coach import continue_to_variant

    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        coach = _session_coach(session, question)
        if coach.get("phase") == "stepping":
            continue_to_variant(coach)
        if coach.get("phase") != "variant":
            return {"ok": False, "message": "先做完原题，再做变式。"}
        _save_daily_store()
        return {"ok": True}


def daily_variant_failed(session_id: str, question_id: str) -> dict[str, Any]:
    from word_math_md.step_coach import mark_mastered

    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        mark_mastered(_session_coach(session, question), "这道题暂时没有变式。原题已经做完。")
        payload = _daily_payload(session)
        _save_daily_store()
        return payload


def remember_session_variant(session_id: str, question_id: str, variant: dict[str, Any]) -> None:
    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return
        variants = session.setdefault("variants", {})
        variants[question_id] = variant
        _save_daily_store()


def daily_variant_check(session_id: str, question_id: str, answer: str) -> dict[str, Any]:
    from word_math_md.step_coach import mark_mastered, public_coach

    with _DAILY_LOCK:
        session, question = _session_for(session_id, question_id)
        if not question or session is None:
            return {"ok": False, "message": "这不是当前这道题"}
        variants = session.get("variants") if isinstance(session.get("variants"), dict) else {}
        variant = variants.get(question_id) if isinstance(variants, dict) else None
        if not isinstance(variant, dict):
            return {"ok": False, "message": "请先生成这道题的变式"}
        result = check_answer(
            {
                "type_code": variant.get("type_code") or "solution",
                "answer_md": variant.get("answer") or variant.get("answer_md") or "",
            },
            answer,
        )
        coach = _session_coach(session, question)
        mark_variant_checked(variant, bool(result.get("correct")))
        if result.get("correct"):
            mark_mastered(coach, "变式也对了。这道题会了。")
        else:
            coach["message"] = "变式还不对。下面是正确答案和详解，看完可以进入下一题。"
        _record_daily_attempt(
            session,
            question,
            str(session.get("last_answer") or answer),
            coach,
            bool(session.get("last_original_correct")),
            independent=bool(session.get("last_independent")),
            variant_correct=bool(result.get("correct")),
        )
        payload = _daily_payload(session)
        payload.update(result)
        payload["coach"] = public_coach(coach, _daily_steps(question))
        _save_daily_store()
        return payload


def _session_help(session: dict[str, Any], question: dict[str, Any], coach: dict[str, Any]) -> dict[str, Any] | None:
    existing = session.get("help") if isinstance(session.get("help"), dict) else None
    codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
    code = str(session.get("knowledge_code") or (codes[0] if codes else ""))
    try:
        from word_math_md.learning_store import help_for_knowledge, hint_policy

        policy = hint_policy(str(session.get("student_id") or ""), code)
        session["hint_policy"] = policy
        if existing and coach.get("phase") != "answering":
            return existing
        help_payload = help_for_knowledge(code) if code else existing
        if not help_payload:
            return existing
        if coach.get("phase") == "stepping":
            help_payload["reason"] = "这道题用到的公式如果还不熟，先回到知识点对应公式确认一遍。"
        elif policy == "strong":
            help_payload["reason"] = "这个知识点的公式还需要先确认。先看公式，再开始做题。"
        else:
            help_payload["reason"] = "先看懂这个知识点，再开始做题。"
        session["help"] = help_payload
        session["formula_first"] = True
        return help_payload
    except Exception:
        return existing
    return existing


def _review_item_for_record(
    session: dict[str, Any],
    original_correct: bool,
    independent: bool,
    variant_correct: bool | None,
) -> str:
    review_id = str(session.get("review_item_id") or "")
    if not review_id:
        return ""
    if variant_correct:
        return review_id
    if variant_correct is False:
        return review_id
    if not original_correct or not independent:
        return review_id
    return ""


def _record_daily_attempt(
    session: dict[str, Any],
    question: dict[str, Any],
    answer: str,
    coach: dict[str, Any],
    original_correct: bool,
    *,
    independent: bool,
    variant_correct: bool | None,
) -> None:
    from word_math_md.learning_store import help_for_knowledge, record_question

    codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
    code = str(session.get("knowledge_code") or (codes[0] if codes else ""))
    hint_steps = int(coach.get("hint_level") or 0)
    if coach.get("phase") == "stepping":
        hint_steps = max(hint_steps, 1)
        session["help"] = help_for_knowledge(code)
        session["help"]["reason"] = "这道题用到的公式如果还不熟，先回到知识点对应公式确认一遍。"
    elif original_correct:
        session["help"] = None
    try:
        record_question(
            str(session.get("student_id") or ""),
            question_id=str(question.get("id") or ""),
            knowledge_code=code,
            source="review" if session.get("review_item_id") else str(session.get("reason") or "daily"),
            student_answer=answer,
            original_correct=original_correct,
            independent=independent,
            hint_steps=hint_steps,
            variant_correct=variant_correct,
            stuck_step=hint_steps or (0 if original_correct else 1),
            review_item_id=_review_item_for_record(session, original_correct, independent, variant_correct),
        )
    except Exception:
        return


def load_daily_question(session_id: str, question_id: str) -> dict[str, Any] | None:
    with _DAILY_LOCK:
        _session, question = _session_for(session_id, question_id)
        return question
