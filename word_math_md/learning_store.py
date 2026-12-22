"""Per-student learning profile, wrong-question book, today plan, and weekly report."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from word_math_md.formula_drill import memory_report
from word_math_md.formula_library import formula_catalog
from word_math_md.gaokao_knowledge_data import GAOKAO_KNOWLEDGE_POINTS

_LOCK = threading.Lock()
_STORE = Path(__file__).resolve().parent.parent / "data" / "learning-profile.json"
_DATA: dict[str, Any] = {}

_TYPE_RANK = {
    "single_choice": 1,
    "multi_choice": 2,
    "fill_blank": 3,
    "solution": 4,
}
_KP_META = {
    code: {"semester": semester, "major": major, "minor": minor, "label": f"{code} {minor or major}".strip()}
    for code, semester, major, minor in GAOKAO_KNOWLEDGE_POINTS
}


def today_key(day: date | None = None) -> str:
    return (day or date.today()).isoformat()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def student_key(student_id: str = "") -> str:
    return (student_id or "").strip() or "local"


def knowledge_label(code: str) -> str:
    meta = _KP_META.get((code or "").strip()) or {}
    return str(meta.get("label") or code or "")


def reset_store(path: Path | None = None) -> None:
    global _STORE, _DATA
    with _LOCK:
        if path is not None:
            _STORE = path
        _DATA = {}
        if _STORE.exists():
            _STORE.unlink()


def _load() -> None:
    global _DATA
    if _DATA:
        return
    if not _STORE.exists():
        _DATA = {"students": {}}
        return
    try:
        data = json.loads(_STORE.read_text(encoding="utf-8"))
    except Exception:
        _DATA = {"students": {}}
        return
    _DATA = data if isinstance(data, dict) else {"students": {}}
    _DATA.setdefault("students", {})


def _save() -> None:
    try:
        _STORE.parent.mkdir(parents=True, exist_ok=True)
        _STORE.write_text(json.dumps(_DATA, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        return


def _student(student_id: str = "") -> dict[str, Any]:
    _load()
    key = student_key(student_id)
    bucket = _DATA.setdefault("students", {}).setdefault(
        key,
        {"knowledge": {}, "wrong_book": [], "events": [], "today": {}},
    )
    bucket.setdefault("knowledge", {})
    bucket.setdefault("wrong_book", [])
    bucket.setdefault("events", [])
    bucket.setdefault("today", {})
    return bucket


def _point(bucket: dict[str, Any], code: str) -> dict[str, Any]:
    wanted = (code or "").strip() or "unknown"
    row = bucket.setdefault("knowledge", {}).setdefault(
        wanted,
        {
            "code": wanted,
            "label": knowledge_label(wanted),
            "formula_total": 0,
            "formula_correct": 0,
            "independent_correct": 0,
            "hint_steps": 0,
            "variant_correct": 0,
            "attempts": 0,
            "needed_solution": 0,
            "last_at": "",
        },
    )
    return row


def _event(bucket: dict[str, Any], kind: str, **payload: Any) -> None:
    events = bucket.setdefault("events", [])
    events.append({"at": _now(), "kind": kind, **payload})
    if len(events) > 800:
        del events[:-800]


def record_formula(student_id: str, knowledge_code: str, correct: bool, title: str = "") -> None:
    with _LOCK:
        bucket = _student(student_id)
        row = _point(bucket, knowledge_code)
        row["formula_total"] = int(row.get("formula_total") or 0) + 1
        if correct:
            row["formula_correct"] = int(row.get("formula_correct") or 0) + 1
        row["last_at"] = _now()
        _event(
            bucket,
            "formula",
            knowledge_code=knowledge_code,
            correct=bool(correct),
            title=title,
        )
        _save()


def record_question(
    student_id: str,
    *,
    question_id: str,
    knowledge_code: str,
    source: str,
    student_answer: str = "",
    original_correct: bool = False,
    independent: bool = False,
    hint_steps: int = 0,
    variant_correct: bool | None = None,
    stuck_step: int = 0,
    review_item_id: str = "",
) -> dict[str, Any]:
    with _LOCK:
        bucket = _student(student_id)
        row = _point(bucket, knowledge_code)
        row["attempts"] = int(row.get("attempts") or 0) + 1
        row["hint_steps"] = int(row.get("hint_steps") or 0) + max(0, int(hint_steps or 0))
        if independent:
            row["independent_correct"] = int(row.get("independent_correct") or 0) + 1
        if original_correct and not independent:
            row["needed_solution"] = int(row.get("needed_solution") or 0) + 1
        if not original_correct:
            row["needed_solution"] = int(row.get("needed_solution") or 0) + 1
        if variant_correct:
            row["variant_correct"] = int(row.get("variant_correct") or 0) + 1
        row["last_at"] = _now()
        _event(
            bucket,
            "question",
            question_id=question_id,
            knowledge_code=knowledge_code,
            source=source,
            original_correct=bool(original_correct),
            independent=bool(independent),
            hint_steps=int(hint_steps or 0),
            variant_correct=variant_correct,
        )
        item = None
        if not original_correct or not independent:
            item = _upsert_wrong(
                bucket,
                question_id=question_id,
                knowledge_code=knowledge_code,
                source=source,
                student_answer=student_answer,
                stuck_step=stuck_step or hint_steps or 1,
            )
        if review_item_id:
            _apply_review(bucket, review_item_id, independent=bool(independent and variant_correct))
        elif item and independent and variant_correct:
            _apply_review(bucket, str(item.get("id") or ""), independent=True)
        _save()
    return profile_payload(student_id)


def record_sheet(
    student_id: str,
    items: list[dict[str, Any]],
    questions_by_id: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    lookup = questions_by_id or {}
    missed: list[tuple[dict[str, Any], dict[str, Any]]] = []
    with _LOCK:
        bucket = _student(student_id)
        for item in items:
            if item.get("is_correct"):
                continue
            qid = str(item.get("question_id") or "")
            question = lookup.get(qid) or {}
            codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
            code = codes[0] if codes else ""
            _upsert_wrong(
                bucket,
                question_id=qid,
                knowledge_code=code,
                source="sheet",
                student_answer=str(item.get("student_answer") or ""),
                stuck_step=1,
                question_no=item.get("question_no"),
            )
            row = _point(bucket, code)
            row["attempts"] = int(row.get("attempts") or 0) + 1
            row["needed_solution"] = int(row.get("needed_solution") or 0) + 1
            row["last_at"] = _now()
            missed.append((dict(item), dict(question)))
        _event(bucket, "sheet", wrong=len(missed), total=len(items))
        _save()
    remediation = [remediation_for_item(item, question) for item, question in missed]
    return {"ok": True, "remediation": remediation}


def _upsert_wrong(
    bucket: dict[str, Any],
    *,
    question_id: str,
    knowledge_code: str,
    source: str,
    student_answer: str,
    stuck_step: int,
    question_no: Any = None,
) -> dict[str, Any]:
    book = bucket.setdefault("wrong_book", [])
    for item in book:
        if str(item.get("question_id") or "") == question_id and item.get("status") != "cleared":
            item["student_answer"] = student_answer
            item["stuck_step"] = stuck_step
            item["source"] = source
            item["updated_at"] = _now()
            item["status"] = "pending"
            if question_no is not None:
                item["question_no"] = question_no
            return item
    item = {
        "id": str(uuid.uuid4()),
        "question_id": question_id,
        "knowledge_code": knowledge_code,
        "knowledge_label": knowledge_label(knowledge_code),
        "source": source,
        "student_answer": student_answer,
        "stuck_step": stuck_step,
        "question_no": question_no,
        "status": "pending",
        "independent_streak": 0,
        "created_at": _now(),
        "updated_at": _now(),
        "cleared_at": "",
    }
    book.append(item)
    return item


def _apply_review(bucket: dict[str, Any], item_id: str, *, independent: bool) -> None:
    for item in bucket.get("wrong_book") or []:
        if str(item.get("id") or "") != item_id:
            continue
        if independent:
            item["independent_streak"] = int(item.get("independent_streak") or 0) + 1
        else:
            item["independent_streak"] = 0
        item["updated_at"] = _now()
        if int(item.get("independent_streak") or 0) >= 2:
            item["status"] = "cleared"
            item["cleared_at"] = _now()
            _event(bucket, "wrong_cleared", item_id=item_id, question_id=item.get("question_id"))
        else:
            item["status"] = "pending"
        return


def formulas_for_knowledge(code: str, limit: int = 3) -> list[dict[str, Any]]:
    wanted = (code or "").strip()
    rows = []
    for item in formula_catalog():
        if str(item.get("knowledge_code") or "") != wanted:
            continue
        rows.append(
            {
                "formula_code": item.get("formula_code") or "",
                "title": item.get("title") or "",
                "formula_latex": item.get("formula_latex") or "",
                "knowledge_code": wanted,
            }
        )
        if len(rows) >= limit:
            break
    return rows


def questions_for_knowledge(code: str, limit: int = 3, *, easy_first: bool = True) -> list[dict[str, Any]]:
    wanted = (code or "").strip()
    if not wanted:
        return []
    try:
        from word_math_md.exam_bank import exam_bank_configured, list_questions_by_knowledge

        if not exam_bank_configured():
            return []
        found = list_questions_by_knowledge([wanted], limit=80)
        rows = [item for item in (found.get("questions") or []) if isinstance(item, dict)]
    except Exception:
        return []
    rows.sort(key=difficulty_key, reverse=not easy_first)
    out = []
    for item in rows[:limit]:
        out.append(
            {
                "id": item.get("id") or "",
                "question_no": item.get("question_no"),
                "type_code": item.get("type_code") or "",
                "score": item.get("score"),
                "paper_title": item.get("paper_title") or "",
            }
        )
    return out


def difficulty_key(question: dict[str, Any]) -> tuple:
    kind = str(question.get("type_code") or "")
    try:
        score = float(question.get("score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    try:
        number = int(question.get("question_no") or 0)
    except (TypeError, ValueError):
        number = 0
    return (_TYPE_RANK.get(kind, 9), score, number)


def courseware_for_knowledge(code: str) -> list[dict[str, Any]]:
    wanted = (code or "").strip()
    if not wanted:
        return []
    try:
        from word_math_md.knowledge_courseware import list_courseware

        return list_courseware(wanted)
    except Exception:
        return []


def animations_for_knowledge(code: str) -> list[dict[str, Any]]:
    wanted = (code or "").strip()
    if not wanted:
        return []
    path = Path(__file__).resolve().parent / "static" / "scenes" / "plane-lessons.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = data.get(wanted) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return []
    out = []
    for item in rows:
        if isinstance(item, dict) and item.get("href"):
            out.append({"title": item.get("title") or "动画演示", "href": item.get("href")})
    return out


def help_for_knowledge(code: str) -> dict[str, Any]:
    return {
        "knowledge_code": code,
        "knowledge_label": knowledge_label(code),
        "formulas": formulas_for_knowledge(code, 3),
        "courseware": courseware_for_knowledge(code),
        "animations": animations_for_knowledge(code),
        "formula_match": True,
        "warmup": True,
        "reason": "先看懂这个知识点，再开始做题。",
    }


def remediation_for_item(item: dict[str, Any], question: dict[str, Any] | None = None) -> dict[str, Any]:
    question = question or {}
    codes = [str(code) for code in (question.get("knowledge_codes") or []) if str(code).strip()]
    code = codes[0] if codes else ""
    label = knowledge_label(code) if code else "未标注知识点"
    formulas = formulas_for_knowledge(code, 3)
    questions = questions_for_knowledge(code, 3, easy_first=True)
    formula_text = "、".join(row["title"] for row in formulas if row.get("title")) or "该知识点公式"
    no = item.get("question_no")
    return {
        "question_no": no,
        "question_id": item.get("question_id") or question.get("id") or "",
        "knowledge_code": code,
        "knowledge_label": label,
        "formulas": formulas,
        "questions": questions,
        "text": f"第 {no} 题错在{label}，先默写{formula_text}，再练 {max(1, len(questions))} 道同类题。",
    }


def hint_policy(student_id: str, knowledge_code: str) -> str:
    with _LOCK:
        row = _point(_student(student_id), knowledge_code)
        independent = int(row.get("independent_correct") or 0)
        needed = int(row.get("needed_solution") or 0)
        formula_total = int(row.get("formula_total") or 0)
        formula_correct = int(row.get("formula_correct") or 0)
    if formula_total and formula_correct / formula_total < 0.6:
        return "strong"
    if needed > independent:
        return "strong"
    if independent >= 2 and needed == 0:
        return "light"
    return "normal"


def weakest_knowledge(student_id: str) -> str:
    report = memory_report(student_id)
    weak = report.get("weak_points") or []
    if weak:
        return str(weak[0].get("code") or "")
    with _LOCK:
        rows = list((_student(student_id).get("knowledge") or {}).values())
    ranked = sorted(
        rows,
        key=lambda row: (
            int(row.get("independent_correct") or 0) - int(row.get("needed_solution") or 0),
            -int(row.get("attempts") or 0),
        ),
    )
    for row in ranked:
        code = str(row.get("code") or "")
        if code and code != "unknown" and int(row.get("needed_solution") or 0) > 0:
            return code
    return ""


def pending_wrong(student_id: str) -> list[dict[str, Any]]:
    with _LOCK:
        rows = [
            dict(item)
            for item in (_student(student_id).get("wrong_book") or [])
            if item.get("status") != "cleared"
        ]
    rows.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
    return rows


def wrong_knowledge_points(pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for item in pending:
        code = str(item.get("knowledge_code") or "").strip()
        label = str(item.get("knowledge_label") or "").strip() or knowledge_label(code) or "未标注知识点"
        key = code or "__none__"
        row = groups.get(key)
        if row is None:
            row = {"code": code, "label": label, "count": 0}
            groups[key] = row
        row["count"] = int(row["count"]) + 1
        if label and row["label"] in {"", code}:
            row["label"] = label
    rows = list(groups.values())
    rows.sort(key=lambda row: (-int(row["count"]), str(row["label"]), str(row["code"])))
    return rows


def wrong_book_payload(student_id: str) -> dict[str, Any]:
    pending = pending_wrong(student_id)
    cleared = []
    with _LOCK:
        cleared = [
            dict(item)
            for item in (_student(student_id).get("wrong_book") or [])
            if item.get("status") == "cleared"
        ]
    return {
        "ok": True,
        "pending": pending,
        "knowledge_points": wrong_knowledge_points(pending),
        "cleared": cleared[-20:],
        "pending_count": len(pending),
    }


def profile_payload(student_id: str) -> dict[str, Any]:
    with _LOCK:
        bucket = _student(student_id)
        knowledge = [dict(row) for row in (bucket.get("knowledge") or {}).values()]
    knowledge.sort(key=lambda row: str(row.get("code") or ""))
    formula = memory_report(student_id)
    return {
        "ok": True,
        "student_id": student_key(student_id),
        "knowledge": knowledge,
        "weak_formulas": formula.get("weak_points") or [],
        "wrong_pending": len(pending_wrong(student_id)),
    }


def _yesterday_wrong(student_id: str) -> dict[str, Any] | None:
    pending = pending_wrong(student_id)
    if not pending:
        return None
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    for item in pending:
        stamp = str(item.get("updated_at") or item.get("created_at") or "")
        if stamp.startswith(yesterday) or stamp[:10] <= yesterday:
            return item
    return pending[0]


def practice_code_for_today(preferred: str) -> str:
    if preferred and questions_for_knowledge(preferred, 1):
        return preferred
    try:
        from word_math_md.knowledge_practice import list_practice_points

        points = list_practice_points()
    except Exception:
        points = []
    formula_codes = {str(item.get("knowledge_code") or "") for item in formula_catalog()}
    ranked = [item for item in points if int(item.get("question_count") or 0) > 0]
    for item in ranked:
        code = str(item.get("code") or "")
        if code and code in formula_codes:
            return code
    if ranked:
        return str(ranked[0].get("code") or "")
    return ""


def _event_day(stamp: str) -> str:
    try:
        when = datetime.fromisoformat(str(stamp or "").replace("Z", "+00:00"))
    except Exception:
        return str(stamp or "")[:10]
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone().date().isoformat()


def _ratio(part: int, total: int) -> float | None:
    if total <= 0:
        return None
    return round(part / total, 3)


def _knowledge_status(row: dict[str, Any]) -> str:
    attempts = int(row.get("attempts") or 0)
    independent = int(row.get("independent_correct") or 0)
    needed = int(row.get("needed_solution") or 0)
    formula_total = int(row.get("formula_total") or 0)
    formula_correct = int(row.get("formula_correct") or 0)
    if attempts <= 0 and formula_total <= 0:
        return "未练"
    rates = []
    if attempts:
        rates.append(independent / attempts)
    if formula_total:
        rates.append(formula_correct / formula_total)
    average = sum(rates) / len(rates) if rates else 0
    if needed > independent or (formula_total and formula_correct / formula_total < 0.6) or average < 0.5:
        return "需加强"
    if average >= 0.8 and (attempts >= 2 or formula_total >= 2):
        return "较稳"
    return "进行中"


def learning_dashboard(student_id: str) -> dict[str, Any]:
    key = student_key(student_id)
    today = date.today()
    day_keys = [(today - timedelta(days=offset)).isoformat() for offset in range(13, -1, -1)]
    days = {
        day: {"day": day, "label": day[5:], "questions": 0, "formulas": 0, "independent": 0, "total": 0}
        for day in day_keys
    }
    with _LOCK:
        bucket = _student(key)
        events = [dict(item) for item in (bucket.get("events") or [])]
        knowledge_rows = [dict(row) for row in (bucket.get("knowledge") or {}).values()]
        wrong_rows = [dict(item) for item in (bucket.get("wrong_book") or [])]
    question_count = 0
    independent_count = 0
    formula_count = 0
    formula_correct = 0
    study_days: set[str] = set()
    for item in events:
        day = _event_day(str(item.get("at") or ""))
        kind = str(item.get("kind") or "")
        if day:
            study_days.add(day)
        bucket_day = days.get(day)
        if kind == "question":
            question_count += 1
            if item.get("independent"):
                independent_count += 1
            if bucket_day is not None:
                bucket_day["questions"] += 1
                bucket_day["total"] += 1
                if item.get("independent"):
                    bucket_day["independent"] += 1
        elif kind == "formula":
            formula_count += 1
            if item.get("correct"):
                formula_correct += 1
            if bucket_day is not None:
                bucket_day["formulas"] += 1
                bucket_day["total"] += 1
    knowledge = []
    for row in knowledge_rows:
        code = str(row.get("code") or "")
        if not code or code == "unknown":
            continue
        attempts = int(row.get("attempts") or 0)
        independent = int(row.get("independent_correct") or 0)
        formula_total = int(row.get("formula_total") or 0)
        formula_ok = int(row.get("formula_correct") or 0)
        knowledge.append(
            {
                "code": code,
                "label": row.get("label") or knowledge_label(code),
                "attempts": attempts,
                "independent_correct": independent,
                "needed_solution": int(row.get("needed_solution") or 0),
                "formula_total": formula_total,
                "formula_correct": formula_ok,
                "question_rate": _ratio(independent, attempts),
                "formula_rate": _ratio(formula_ok, formula_total),
                "status": _knowledge_status(row),
            }
        )
    knowledge.sort(key=lambda row: (-int(row["attempts"]) - int(row["formula_total"]), str(row["code"])))
    practiced = [row for row in knowledge if int(row["attempts"]) + int(row["formula_total"]) > 0]
    idle = [row for row in knowledge if int(row["attempts"]) + int(row["formula_total"]) == 0]
    weak = [row for row in practiced if row["status"] == "需加强"]
    steady = [row for row in practiced if row["status"] == "较稳"]
    total_practice = sum(int(row["attempts"]) + int(row["formula_total"]) for row in practiced)
    focus = practiced[0] if practiced else None
    concentrated = bool(
        focus and total_practice >= 4 and (int(focus["attempts"]) + int(focus["formula_total"])) / total_practice >= 0.6
    )
    others = [row for row in practiced if not focus or row["code"] != focus["code"]]
    suggest = None
    if concentrated and idle:
        suggest = idle[0]
    elif concentrated and others:
        weak_others = [row for row in others if row["status"] == "需加强"]
        pool = weak_others or others
        suggest = min(pool, key=lambda row: (int(row["attempts"]) + int(row["formula_total"]), str(row["code"])))
    elif weak:
        suggest = min(weak, key=lambda row: (int(row["attempts"]) + int(row["formula_total"]), str(row["code"])))
    elif idle:
        suggest = idle[0]
    elif practiced:
        suggest = min(practiced, key=lambda row: (int(row["attempts"]) + int(row["formula_total"]), str(row["code"])))
    if not practiced:
        message = "还没有积累练习记录。先完成今天的 3 件事，这里会慢慢看出各知识点是否均衡。"
    elif concentrated and focus:
        extra = f"可以先补{suggest['label']}。" if suggest else "可以再补一补其他知识点。"
        message = f"最近练习比较集中在{focus['label']}。{extra}避免只练熟的一块。"
    elif weak:
        message = f"有 {len(weak)} 个知识点还需要加强。今天可以先从{weak[0]['label']}开始。"
    else:
        message = "各知识点练习比较均衡。继续按今天的 3 件事推进即可。"
    pending_wrong = [item for item in wrong_rows if item.get("status") != "cleared"]
    cleared_wrong = [item for item in wrong_rows if item.get("status") == "cleared"]
    return {
        "overview": {
            "study_days": len(study_days),
            "question_count": question_count,
            "independent_count": independent_count,
            "independent_rate": _ratio(independent_count, question_count),
            "formula_count": formula_count,
            "formula_correct": formula_correct,
            "formula_rate": _ratio(formula_correct, formula_count),
            "knowledge_count": len(practiced),
            "weak_count": len(weak),
            "steady_count": len(steady),
            "wrong_pending": len(pending_wrong),
            "wrong_cleared": len(cleared_wrong),
        },
        "days": [days[day] for day in day_keys],
        "knowledge": knowledge[:8],
        "balance": {
            "message": message,
            "concentrated": concentrated,
            "suggest_code": (suggest or {}).get("code") or "",
            "suggest_label": (suggest or {}).get("label") or "",
            "focus_label": (focus or {}).get("label") or "",
        },
    }


def _today_saved(bucket: dict[str, Any], day: str) -> dict[str, Any]:
    saved = bucket.get("today") if isinstance(bucket.get("today"), dict) else {}
    if saved.get("day") != day:
        return {"day": day, "done": [], "choice": "review", "goal": ""}
    return {
        "day": day,
        "done": list(saved.get("done") or []),
        "choice": str(saved.get("choice") or "review"),
        "goal": str(saved.get("goal") or ""),
        "tasks": saved.get("tasks") or [],
    }


def _today_events(bucket: dict[str, Any], day: str) -> list[dict[str, Any]]:
    rows = []
    for item in bucket.get("events") or []:
        if _event_day(str(item.get("at") or "")) == day:
            rows.append(item)
    return rows


def _default_goal(pending_wrong: int) -> str:
    return "clear1" if pending_wrong else "independent3"


def today_goal_payload(student_id: str, goal_id: str = "") -> dict[str, Any]:
    key = student_key(student_id)
    day = today_key()
    with _LOCK:
        bucket = _student(key)
        saved = _today_saved(bucket, day)
        pending = [item for item in (bucket.get("wrong_book") or []) if item.get("status") != "cleared"]
        events = _today_events(bucket, day)
        cleared_today = [
            item
            for item in (bucket.get("wrong_book") or [])
            if item.get("status") == "cleared" and _event_day(str(item.get("cleared_at") or "")) == day
        ]
    wanted = (goal_id or saved.get("goal") or _default_goal(len(pending))).strip()
    if wanted not in {"independent3", "clear1"}:
        wanted = _default_goal(len(pending))
    independent = sum(1 for item in events if item.get("kind") == "question" and item.get("independent"))
    if wanted == "clear1":
        progress = len(cleared_today)
        target = 1
        title = "今天拿掉 1 道错题"
        detail = "独立重做通过 1 道错题，就算完成今天的小目标。"
    else:
        progress = independent
        target = 3
        title = "今天独立做对 3 道"
        detail = "不看提示、不看详解，自己做对 3 道题。"
    done = progress >= target
    return {
        "id": wanted,
        "title": title,
        "detail": detail,
        "progress": min(progress, target),
        "target": target,
        "done": done,
        "message": "今天的小目标完成了。" if done else f"已完成 {min(progress, target)} / {target}。",
        "options": [
            {"id": "independent3", "title": "今天独立做对 3 道"},
            {"id": "clear1", "title": "今天拿掉 1 道错题"},
        ],
    }


def _third_task(choice: str, wrong: dict[str, Any] | None, practice_code: str, weak_code: str) -> dict[str, Any]:
    wanted = choice if choice in {"review", "practice", "formula"} else "review"
    if wanted == "practice":
        code = practice_code or weak_code
        return {
            "id": "review",
            "order": 3,
            "title": "补一个还没练熟的知识点",
            "detail": knowledge_label(code) if code else "先做 3 道每日一题。",
            "kind": "practice" if code else "daily",
            "knowledge_code": code,
            "count": 3,
            "href": f"/practice?today=1&task=review&code={code}" if code else "/daily?today=1&task=review&count=3",
            "choice": "practice",
        }
    if wanted == "formula":
        code = weak_code or practice_code
        return {
            "id": "review",
            "order": 3,
            "title": "再默写 3 条公式",
            "detail": knowledge_label(code) if code else "再完成本学期公式默写",
            "kind": "formula_dictation",
            "knowledge_code": code,
            "knowledge_codes": [code] if code else [],
            "count": 3,
            "href": "/formula-daily?today=1&task=review&type=dictation&count=3" + (f"&codes={code}" if code else ""),
            "choice": "formula",
        }
    return {
        "id": "review",
        "order": 3,
        "title": "最后回看 1 道错题",
        "detail": (
            f"{wrong.get('knowledge_label') or '错题'} · 当时作答 {wrong.get('student_answer') or '（空）'}"
            if wrong
            else "今天还没有待巩固的错题，可先做 1 道每日一题。"
        ),
        "kind": "wrong_review" if wrong else "daily",
        "item_id": (wrong or {}).get("id") or "",
        "question_id": (wrong or {}).get("question_id") or "",
        "href": (
            f"/wrong-book?today=1&task=review&item={wrong.get('id')}"
            if wrong
            else "/daily?today=1&task=review&count=1"
        ),
        "choice": "review",
    }


def today_choices(wrong: dict[str, Any] | None, practice_code: str) -> list[dict[str, Any]]:
    return [
        {
            "id": "review",
            "title": "回看 1 道错题",
            "detail": "把一道错题拿回来。" if wrong else "今天没有待巩固错题，可先做 1 道题。",
        },
        {
            "id": "practice",
            "title": "补一个知识点",
            "detail": knowledge_label(practice_code) if practice_code else "选一个还没练熟的知识点。",
        },
        {
            "id": "formula",
            "title": "再默写 3 条公式",
            "detail": "用默写把公式再确认一遍。",
        },
    ]


def today_plan(student_id: str) -> dict[str, Any]:
    key = student_key(student_id)
    day = today_key()
    weak_code = weakest_knowledge(key)
    formulas = formulas_for_knowledge(weak_code, 3) if weak_code else []
    if not formulas:
        formulas = [
            {
                "formula_code": item.get("formula_code") or "",
                "title": item.get("title") or "",
                "knowledge_code": item.get("knowledge_code") or "",
            }
            for item in formula_catalog()[:3]
        ]
        if not weak_code and formulas:
            weak_code = str(formulas[0].get("knowledge_code") or "")
    practice_code = practice_code_for_today(weak_code)
    questions = questions_for_knowledge(practice_code, 3, easy_first=True) if practice_code else []
    wrong = _yesterday_wrong(key)
    dashboard = learning_dashboard(key)
    suggest_code = str((dashboard.get("balance") or {}).get("suggest_code") or practice_code or "")
    with _LOCK:
        bucket = _student(key)
        saved = _today_saved(bucket, day)
        done = list(saved.get("done") or [])
        choice = str(saved.get("choice") or "review")
        goal_id = str(saved.get("goal") or "")
    tasks = [
        {
            "id": "formula",
            "order": 1,
            "title": "先默写 3 条薄弱公式",
            "detail": "、".join(item.get("title") or "" for item in formulas) or "先完成本学期公式默写",
            "kind": "formula_dictation",
            "knowledge_code": weak_code,
            "knowledge_codes": [weak_code] if weak_code else [],
            "count": 3,
            "href": "/formula-daily?today=1&task=formula&type=dictation&count=3"
            + (f"&codes={weak_code}" if weak_code else ""),
        },
        {
            "id": "practice",
            "order": 2,
            "title": "再练 3 道对应知识点的题",
            "detail": (
                knowledge_label(practice_code)
                if practice_code
                else "这个知识点暂时没有对应题目，先做 3 道每日一题。"
            ),
            "kind": "practice" if practice_code else "daily",
            "knowledge_code": practice_code,
            "count": 3,
            "question_ids": [item.get("id") for item in questions if item.get("id")],
            "href": f"/practice?today=1&task=practice&code={practice_code}" if practice_code else "/daily?today=1&task=practice&count=3",
        },
        _third_task(choice, wrong, suggest_code or practice_code, weak_code),
    ]
    with _LOCK:
        bucket = _student(key)
        saved = _today_saved(bucket, day)
        done = list(saved.get("done") or [])
        choice = str(saved.get("choice") or "review")
        goal_id = str(saved.get("goal") or "")
        bucket["today"] = {"day": day, "done": done, "tasks": tasks, "choice": choice, "goal": goal_id}
        _save()
        events = _today_events(bucket, day)
        independent_today = sum(1 for item in events if item.get("kind") == "question" and item.get("independent"))
        cleared_today = sum(1 for item in events if item.get("kind") == "wrong_cleared")
    for task in tasks:
        task["done"] = task["id"] in done
    current = next((task for task in tasks if not task["done"]), None)
    goal = today_goal_payload(key, goal_id)
    done_count = sum(1 for task in tasks if task["done"])
    completion = None
    if done_count >= 3:
        completion = {
            "done": True,
            "message": "今天的 3 件事做完了。",
            "independent_today": independent_today,
            "cleared_today": cleared_today,
            "goal_done": bool(goal.get("done")),
            "tomorrow": (dashboard.get("balance") or {}).get("suggest_label") or "",
        }
    return {
        "ok": True,
        "day": day,
        "student_id": key,
        "tasks": tasks,
        "current": current,
        "done_count": done_count,
        "message": "前两件按顺序完成，第三件可以自己选。",
        "dashboard": dashboard,
        "goal": goal,
        "choices": today_choices(wrong, suggest_code or practice_code),
        "choice": choice,
        "completion": completion,
        "quick_starts": [
            {"id": "formula", "title": "默写 3 条公式", "href": "/formula-daily?type=dictation&count=3"},
            {"id": "daily", "title": "只做 1 道题", "href": "/daily?count=1"},
        ],
    }


def choose_today_task(student_id: str, choice: str) -> dict[str, Any]:
    wanted = (choice or "").strip()
    if wanted not in {"review", "practice", "formula"}:
        return {"ok": False, "message": "请选择今天的第三件事。"}
    day = today_key()
    with _LOCK:
        bucket = _student(student_id)
        saved = _today_saved(bucket, day)
        if "review" in (saved.get("done") or []):
            return {"ok": False, "message": "第三件事已经完成，不能再改。"}
        bucket["today"] = {
            "day": day,
            "done": list(saved.get("done") or []),
            "choice": wanted,
            "goal": str(saved.get("goal") or ""),
        }
        _save()
    return today_plan(student_id)


def set_today_goal(student_id: str, goal_id: str) -> dict[str, Any]:
    wanted = (goal_id or "").strip()
    if wanted not in {"independent3", "clear1"}:
        return {"ok": False, "message": "请选择今天的小目标。"}
    day = today_key()
    with _LOCK:
        bucket = _student(student_id)
        saved = _today_saved(bucket, day)
        bucket["today"] = {
            "day": day,
            "done": list(saved.get("done") or []),
            "choice": str(saved.get("choice") or "review"),
            "goal": wanted,
        }
        _save()
    return today_plan(student_id)


def mark_today_done(student_id: str, task_id: str) -> dict[str, Any]:
    wanted = (task_id or "").strip()
    day = today_key()
    with _LOCK:
        bucket = _student(student_id)
        saved = _today_saved(bucket, day)
        done = list(saved.get("done") or [])
        if wanted and wanted not in done:
            done.append(wanted)
        bucket["today"] = {
            "day": day,
            "done": done,
            "choice": str(saved.get("choice") or "review"),
            "goal": str(saved.get("goal") or ""),
        }
        _save()
    return today_plan(student_id)


def weekly_report(student_id: str) -> dict[str, Any]:
    since = datetime.now(timezone.utc) - timedelta(days=7)
    with _LOCK:
        bucket = _student(student_id)
        events = []
        for item in bucket.get("events") or []:
            stamp = str(item.get("at") or "")
            try:
                when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            except Exception:
                continue
            if when >= since:
                events.append(item)
        knowledge_rows = dict(bucket.get("knowledge") or {})
        cleared = [
            dict(item)
            for item in (bucket.get("wrong_book") or [])
            if item.get("status") == "cleared" and str(item.get("cleared_at") or "") >= since.isoformat()
        ]
    weak_formulas = []
    for code, row in knowledge_rows.items():
        total = int(row.get("formula_total") or 0)
        correct = int(row.get("formula_correct") or 0)
        if total and correct < total:
            weak_formulas.append(
                {
                    "code": code,
                    "label": row.get("label") or knowledge_label(code),
                    "total": total,
                    "correct": correct,
                    "incorrect": total - correct,
                }
            )
    memory = memory_report(student_id)
    for item in memory.get("weak_points") or []:
        if not any(row["code"] == item.get("code") for row in weak_formulas):
            weak_formulas.append(item)
    needed_solution = []
    seen = set()
    for item in events:
        if item.get("kind") != "question":
            continue
        if item.get("independent"):
            continue
        qid = str(item.get("question_id") or "")
        if not qid or qid in seen:
            continue
        seen.add(qid)
        code = str(item.get("knowledge_code") or "")
        needed_solution.append(
            {
                "question_id": qid,
                "knowledge_code": code,
                "knowledge_label": knowledge_label(code),
                "hint_steps": item.get("hint_steps") or 0,
            }
        )
    return {
        "ok": True,
        "student_id": student_key(student_id),
        "from": since.date().isoformat(),
        "to": today_key(),
        "weak_formulas": weak_formulas,
        "needed_solution": needed_solution,
        "cleared_wrong": cleared,
        "summary": [
            f"公式还不稳的知识点 {len(weak_formulas)} 个",
            f"看完详解才会的题 {len(needed_solution)} 道",
            f"错题已重做通过 {len(cleared)} 道",
        ],
    }


def student_weekly_report(student_id: str) -> dict[str, Any]:
    parent = weekly_report(student_id)
    since = datetime.now(timezone.utc) - timedelta(days=7)
    with _LOCK:
        bucket = _student(student_id)
        events = []
        for item in bucket.get("events") or []:
            stamp = str(item.get("at") or "")
            try:
                when = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            except Exception:
                continue
            if when >= since:
                events.append(item)
        knowledge_rows = [dict(row) for row in (bucket.get("knowledge") or {}).values()]
    independent = sum(1 for item in events if item.get("kind") == "question" and item.get("independent"))
    improved = []
    for row in knowledge_rows:
        code = str(row.get("code") or "")
        if not code or code == "unknown":
            continue
        if _knowledge_status(row) == "较稳":
            improved.append({"code": code, "label": row.get("label") or knowledge_label(code), "status": "较稳"})
    dashboard = learning_dashboard(student_id)
    nxt = dashboard.get("balance") or {}
    cleared = parent.get("cleared_wrong") or []
    return {
        "ok": True,
        "student_id": student_key(student_id),
        "from": parent.get("from"),
        "to": parent.get("to"),
        "independent_count": independent,
        "improved": improved[:5],
        "cleared_count": len(cleared),
        "cleared_wrong": cleared,
        "next_code": nxt.get("suggest_code") or "",
        "next_label": nxt.get("suggest_label") or "",
        "summary": [
            f"这周独立做对 {independent} 道",
            f"有 {len(improved)} 个知识点已经较稳",
            f"拿掉了 {len(cleared)} 道错题",
        ],
    }
