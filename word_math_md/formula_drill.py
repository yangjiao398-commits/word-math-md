"""Daily formula recall and knowledge-point matching drills."""

from __future__ import annotations

import hashlib
import json
import random
import tempfile
import threading
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from word_math_md.formula_library import SEMESTER_ORDER, formula_catalog
from word_math_md.gaokao_knowledge_data import GAOKAO_KNOWLEDGE_POINTS

_LOCK = threading.RLock()
_SESSIONS: dict[str, dict[str, Any]] = {}
_STORE = Path(tempfile.gettempdir()) / "word-math-md-formula-drills.json"
_RECORDS_STORE = Path(__file__).resolve().parent.parent / "data" / "formula-memory.json"
_MAX_DAILY = 20
_OPTION_COUNT = 4
_RECORDS: dict[str, Any] = {}


def today_key(day: date | None = None) -> str:
    return (day or date.today()).isoformat()


def _catalog() -> list[dict[str, Any]]:
    return formula_catalog()


def _by_code() -> dict[str, dict[str, Any]]:
    return {str(item["formula_code"]): item for item in _catalog()}


def knowledge_points_with_formulas() -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for item in _catalog():
        code = str(item.get("knowledge_code") or "")
        counts[code] = counts.get(code, 0) + 1
    rows = []
    for index, (code, semester, major, minor) in enumerate(GAOKAO_KNOWLEDGE_POINTS, start=1):
        if code not in counts:
            continue
        rows.append(
            {
                "code": code,
                "semester": semester,
                "major_category": major,
                "minor_category": minor,
                "description": minor or major,
                "formula_count": counts[code],
                "sort_order": index,
            }
        )
    return rows


def _point_label(item: dict[str, Any]) -> str:
    minor = str(item.get("minor_category") or item.get("description") or "").strip()
    code = str(item.get("knowledge_code") or item.get("code") or "")
    return f"{code} {minor}".strip()


def _load() -> None:
    if _SESSIONS or not _STORE.exists():
        return
    try:
        data = json.loads(_STORE.read_text(encoding="utf-8"))
    except Exception:
        return
    if isinstance(data, dict):
        for key, value in data.items():
            if isinstance(value, dict):
                _SESSIONS[str(key)] = value


def _save() -> None:
    try:
        _STORE.write_text(json.dumps(_SESSIONS, ensure_ascii=False), encoding="utf-8")
    except Exception:
        return


def recall_semesters() -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for item in _catalog():
        semester = str(item.get("semester") or "").strip() or "未分学期"
        counts[semester] = counts.get(semester, 0) + 1
    ordered = [name for name in SEMESTER_ORDER if name in counts]
    extra = sorted(name for name in counts if name not in SEMESTER_ORDER)
    return [{"semester": name, "count": counts[name]} for name in ordered + extra]


def recall_knowledge_points(semester: str = "") -> list[dict[str, Any]]:
    wanted = (semester or "").strip()
    return [item for item in knowledge_points_with_formulas() if not wanted or item.get("semester") == wanted]


def _question_type(value: str = "") -> str:
    wanted = (value or "").strip().lower()
    return "dictation" if wanted in {"dictation", "默写", "默写公式"} else "choice"


def _student_key(student_id: str = "") -> str:
    return (student_id or "").strip() or "local"


def _load_records() -> None:
    global _RECORDS
    if _RECORDS:
        return
    if not _RECORDS_STORE.exists():
        _RECORDS = {"students": {}}
        return
    try:
        data = json.loads(_RECORDS_STORE.read_text(encoding="utf-8"))
    except Exception:
        _RECORDS = {"students": {}}
        return
    _RECORDS = data if isinstance(data, dict) else {"students": {}}
    _RECORDS.setdefault("students", {})


def _save_records() -> None:
    try:
        _RECORDS_STORE.parent.mkdir(parents=True, exist_ok=True)
        _RECORDS_STORE.write_text(json.dumps(_RECORDS, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        return


def _record_dictation(session: dict[str, Any], formula: dict[str, Any], correct: bool) -> None:
    _load_records()
    student = _student_key(str(session.get("student_id") or ""))
    bucket = _RECORDS.setdefault("students", {}).setdefault(student, {"attempts": []})
    attempts = bucket.setdefault("attempts", [])
    attempts.append(
        {
            "at": datetime.now(timezone.utc).isoformat(),
            "mode": session.get("mode") or "",
            "question_type": "dictation",
            "formula_code": formula.get("formula_code") or "",
            "title": formula.get("title") or "",
            "knowledge_code": formula.get("knowledge_code") or "",
            "knowledge_label": _point_label(formula),
            "semester": formula.get("semester") or "",
            "correct": bool(correct),
        }
    )
    _save_records()


def memory_report(student_id: str = "") -> dict[str, Any]:
    with _LOCK:
        _load_records()
        student = _student_key(student_id)
        attempts = list(((_RECORDS.get("students") or {}).get(student) or {}).get("attempts") or [])
        grouped: dict[str, dict[str, Any]] = {}
        for item in attempts:
            if item.get("question_type") != "dictation":
                continue
            code = str(item.get("knowledge_code") or "")
            if not code:
                continue
            row = grouped.setdefault(
                code,
                {
                    "code": code,
                    "label": item.get("knowledge_label") or code,
                    "semester": item.get("semester") or "",
                    "total": 0,
                    "correct": 0,
                    "incorrect": 0,
                },
            )
            row["total"] += 1
            if item.get("correct"):
                row["correct"] += 1
            else:
                row["incorrect"] += 1
        weak = []
        for row in grouped.values():
            if row["incorrect"] <= 0:
                continue
            row["accuracy"] = round(row["correct"] / row["total"], 3) if row["total"] else 0
            weak.append(row)
        weak.sort(key=lambda item: (item["accuracy"], -item["incorrect"], item["code"]))
        return {"ok": True, "student_id": student, "attempt_count": len(attempts), "weak_points": weak}


def _normalize_codes(knowledge_code: str = "", knowledge_codes: list[str] | None = None) -> list[str]:
    codes: list[str] = []
    for item in list(knowledge_codes or []) + ([knowledge_code] if knowledge_code else []):
        code = str(item or "").strip()
        if code and code not in codes:
            codes.append(code)
    return codes


def _pick_codes(pool: list[str], count: int, seed: str) -> list[str]:
    ranked = sorted(pool, key=lambda item: hashlib.sha256(f"{seed}|{item}".encode("utf-8")).hexdigest())
    return ranked[: max(0, count)]


def _distractors(items: list[dict[str, Any]], current: dict[str, Any], key: str) -> list[dict[str, Any]]:
    wanted = str(current.get(key) or "")
    semester = str(current.get("semester") or "")
    same = [
        item
        for item in items
        if str(item.get(key) or "") != wanted
        and item.get("major_category") == current.get("major_category")
        and (not semester or item.get("semester") == semester)
    ]
    same_semester = [
        item
        for item in items
        if str(item.get(key) or "") != wanted and item not in same and (not semester or item.get("semester") == semester)
    ]
    others = [item for item in items if str(item.get(key) or "") != wanted and item not in same and item not in same_semester]
    same = same + same_semester
    ordered = same + others
    seen: set[str] = set()
    out = []
    for item in ordered:
        marker = str(item.get(key) or "")
        if not marker or marker in seen or marker == wanted:
            continue
        seen.add(marker)
        out.append(item)
        if len(out) >= _OPTION_COUNT - 1:
            break
    return out


def _build_question(
    mode: str,
    formula: dict[str, Any],
    rng: random.Random,
    semester: str = "",
    question_type: str = "choice",
) -> dict[str, Any]:
    if _question_type(question_type) == "dictation":
        return {
            "formula_code": formula["formula_code"],
            "options": [],
            "correct_id": "",
            "answered": False,
            "correct": False,
            "revealed": False,
            "self_correct": None,
            "hint_level": 0,
        }
    catalog = _catalog()
    if semester:
        scoped = [item for item in catalog if item.get("semester") == semester]
        if len(scoped) >= _OPTION_COUNT:
            catalog = scoped
    fakes = _distractors(catalog, formula, "formula_code")
    choices = [formula, *fakes]
    rng.shuffle(choices)
    options = [
        {"id": chr(ord("A") + index), "formula_code": item["formula_code"], "formula_latex": item["formula_latex"]}
        for index, item in enumerate(choices)
    ]
    correct = next(opt["id"] for opt in options if opt["formula_code"] == formula["formula_code"])
    return {
        "formula_code": formula["formula_code"],
        "options": options,
        "correct_id": correct,
        "answered": False,
        "correct": False,
        "hint_level": 0,
    }


def _current_formula(session: dict[str, Any]) -> dict[str, Any] | None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    if index >= len(queue):
        return None
    return _by_code().get(str(queue[index]))


def _follow_up(session: dict[str, Any]) -> dict[str, Any] | None:
    try:
        from word_math_md.learning_store import knowledge_label, questions_for_knowledge, weakest_knowledge

        codes = list(session.get("knowledge_codes") or [])
        code = weakest_knowledge(str(session.get("student_id") or "")) or str(
            (codes[0] if codes else session.get("knowledge_code") or "")
        )
        follow = questions_for_knowledge(code, 3, easy_first=True) if code else []
        if not code:
            return None
        return {
            "knowledge_code": code,
            "knowledge_label": knowledge_label(code),
            "questions": follow,
            "text": "公式这一轮完成后，接着练这个知识点的 2 到 3 道基础题。",
        }
    except Exception:
        return None


def _public(session: dict[str, Any]) -> dict[str, Any]:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    total = len(queue)
    formula = None if session.get("ended") else _current_formula(session)
    if formula is None:
        session["ended"] = True
        return {
            "ok": True,
            "mode": session.get("mode"),
            "session_id": session.get("id"),
            "ended": True,
            "progress": {"current_no": total, "total": total, "mastered": True},
            "summary": {"total": total},
            "prompt": None,
            "options": [],
            "semester": session.get("semester") or "",
            "knowledge_codes": list(session.get("knowledge_codes") or []),
            "knowledge_scope": session.get("knowledge_scope") or "",
            "question_type": session.get("question_type") or "choice",
            "follow_up": _follow_up(session),
        }
    mode = str(session.get("mode") or "recall")
    question_type = _question_type(str(session.get("question_type") or "choice"))
    state = session.setdefault("states", {}).get(formula["formula_code"])
    stale_match = (
        question_type == "choice"
        and mode == "match"
        and isinstance(state, dict)
        and not any(opt.get("formula_latex") for opt in (state.get("options") or []))
    )
    stale_type = isinstance(state, dict) and (
        (question_type == "dictation" and bool(state.get("options")))
        or (question_type == "choice" and not state.get("options") and "revealed" in state)
    )
    if not isinstance(state, dict) or stale_match or stale_type:
        rng = random.Random(f"{session.get('id')}|{formula['formula_code']}")
        state = _build_question(
            mode,
            formula,
            rng,
            str(session.get("semester") or formula.get("semester") or ""),
            question_type,
        )
        session.setdefault("states", {})[formula["formula_code"]] = state
    prompt: dict[str, Any] = {
        "title": formula["title"],
        "major_category": formula["major_category"],
        "semester": formula["semester"],
        "knowledge_code": formula["knowledge_code"],
        "knowledge_label": _point_label(formula),
        "ask": (
            "请先在纸上默写这条公式。写完后点击显示答案，再对照并勾选是否正确。"
            if question_type == "dictation"
            else "先回忆这条公式，再从下面选出它的写法。"
        ),
    }
    public_options = []
    for opt in state.get("options") or []:
        public_options.append({"id": opt.get("id"), "formula_latex": opt.get("formula_latex") or ""})
    checked = bool(state.get("answered")) if question_type == "dictation" else bool(state.get("correct"))
    payload: dict[str, Any] = {
        "ok": True,
        "mode": mode,
        "question_type": question_type,
        "session_id": session.get("id"),
        "ended": False,
        "knowledge": {
            "code": session.get("knowledge_code") or formula["knowledge_code"],
            "label": session.get("knowledge_label") or _point_label(formula),
            "semester": formula["semester"],
            "major_category": formula["major_category"],
        },
        "prompt": prompt,
        "options": public_options,
        "progress": {
            "current_no": index + 1,
            "total": total,
            "mastered": checked,
            "revealed": bool(state.get("revealed") or state.get("answered")),
            "checked": bool(state.get("answered")) if question_type == "dictation" else bool(state.get("correct")),
            "self_correct": state.get("self_correct"),
        },
        "hint_level": int(state.get("hint_level") or 0),
        "semester": session.get("semester") or "",
        "knowledge_codes": list(session.get("knowledge_codes") or []),
        "knowledge_scope": session.get("knowledge_scope") or "",
    }
    show_reveal = (
        bool(state.get("revealed") or state.get("answered"))
        if question_type == "dictation"
        else int(state.get("hint_level") or 0) >= 1 or state.get("answered")
    )
    if show_reveal:
        payload["reveal"] = {
            "formula_latex": formula["formula_latex"],
            "knowledge_label": _point_label(formula),
            "title": formula["title"],
            "correct_id": state.get("correct_id") if state.get("answered") or int(state.get("hint_level") or 0) >= 2 else "",
        }
    if state.get("message"):
        payload["message"] = state.get("message")
    return payload


def start_recall(
    count: int,
    session_id: str = "",
    semester: str = "",
    knowledge_code: str = "",
    knowledge_codes: list[str] | None = None,
    question_type: str = "choice",
    student_id: str = "",
) -> dict[str, Any]:
    with _LOCK:
        _load()
        resume = (session_id or "").strip()
        if resume and resume in _SESSIONS and not _SESSIONS[resume].get("ended") and _SESSIONS[resume].get("mode") == "recall":
            return _public(_SESSIONS[resume])
        try:
            wanted = int(count)
        except (TypeError, ValueError):
            wanted = 0
        if wanted < 1 or wanted > _MAX_DAILY:
            return {"ok": False, "message": f"请选择 1 到 {_MAX_DAILY} 条公式。"}
        wanted_semester = (semester or "").strip()
        wanted_codes = _normalize_codes(knowledge_code, knowledge_codes)
        catalog = [item for item in _catalog() if not wanted_semester or item.get("semester") == wanted_semester]
        if wanted_semester and not catalog:
            return {"ok": False, "message": "这个学期还没有公式。"}
        if wanted_codes:
            catalog = [item for item in catalog if str(item.get("knowledge_code") or "") in wanted_codes]
            if not catalog:
                return {"ok": False, "message": "这些知识点在当前范围内还没有公式。"}
        picked = _pick_codes(
            [item["formula_code"] for item in catalog],
            wanted,
            today_key() + "|recall|" + (wanted_semester or "all") + "|" + (",".join(wanted_codes) or "all"),
        )
        if not picked:
            return {"ok": False, "message": "公式库还是空的。"}
        if not wanted_codes:
            scope = "全部知识点"
        elif len(wanted_codes) == 1:
            point = next((item for item in catalog if item.get("knowledge_code") == wanted_codes[0]), catalog[0])
            scope = _point_label(point)
        else:
            scope = f"{len(wanted_codes)} 个知识点"
        session = {
            "id": str(uuid.uuid4()),
            "mode": "recall",
            "question_type": _question_type(question_type),
            "student_id": _student_key(student_id),
            "semester": wanted_semester,
            "knowledge_codes": wanted_codes,
            "knowledge_scope": scope,
            "queue": picked,
            "index": 0,
            "states": {},
            "ended": False,
        }
        _SESSIONS[session["id"]] = session
        payload = _public(session)
        if len(picked) < wanted:
            where = scope if wanted_codes else (wanted_semester or "公式库")
            payload["message"] = f"{where}里目前只有 {len(picked)} 条，已按这个数量开始。"
        _save()
        return payload


def start_match(
    knowledge_code: str,
    session_id: str = "",
    question_type: str = "choice",
    student_id: str = "",
) -> dict[str, Any]:
    with _LOCK:
        _load()
        code = (knowledge_code or "").strip()
        resume = (session_id or "").strip()
        if resume and resume in _SESSIONS and not _SESSIONS[resume].get("ended") and _SESSIONS[resume].get("mode") == "match":
            if not code or _SESSIONS[resume].get("knowledge_code") == code:
                return _public(_SESSIONS[resume])
        point = next((item for item in knowledge_points_with_formulas() if item["code"] == code), None)
        if point is None:
            return {"ok": False, "message": "这个知识点下面还没有公式。"}
        queue = [item["formula_code"] for item in _catalog() if item["knowledge_code"] == code]
        session = {
            "id": str(uuid.uuid4()),
            "mode": "match",
            "question_type": _question_type(question_type),
            "student_id": _student_key(student_id),
            "knowledge_code": code,
            "knowledge_label": _point_label(point),
            "queue": queue,
            "index": 0,
            "states": {},
            "ended": False,
        }
        _SESSIONS[session["id"]] = session
        payload = _public(session)
        _save()
        return payload


def get_session(session_id: str) -> dict[str, Any] | None:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session:
            return None
        payload = _public(session)
        _save()
        return payload


def submit_answer(session_id: str, option_id: str) -> dict[str, Any]:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session or session.get("ended"):
            return {"ok": False, "message": "这一轮不存在，请重新开始。"}
        formula = _current_formula(session)
        if not formula:
            session["ended"] = True
            payload = _public(session)
            _save()
            return payload
        state = session.setdefault("states", {}).get(formula["formula_code"])
        if not isinstance(state, dict):
            payload = _public(session)
            state = session["states"][formula["formula_code"]]
        if _question_type(str(session.get("question_type") or "")) == "dictation":
            return {"ok": False, "message": "默写公式请先显示答案，再自行勾选是否正确。"}
        if state.get("correct"):
            return {"ok": False, "message": "这一条已经选对了。"}
        chosen = (option_id or "").strip()
        if chosen == state.get("correct_id"):
            state["answered"] = True
            state["correct"] = True
            state["message"] = "选对了。这条公式和知识点对上了。"
        else:
            state["answered"] = True
            state["correct"] = False
            state["hint_level"] = max(int(state.get("hint_level") or 0), 2)
            state["message"] = "还不对。先看正确的公式和知识点，再选一次。"
        payload = _public(session)
        _save()
        return payload


def reveal_hint(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session or session.get("ended"):
            return {"ok": False, "message": "这一轮不存在，请重新开始。"}
        formula = _current_formula(session)
        if not formula:
            return {"ok": False, "message": "这一轮已经结束。"}
        payload = _public(session)
        state = session["states"][formula["formula_code"]]
        if _question_type(str(session.get("question_type") or "")) == "dictation":
            return {"ok": False, "message": "默写公式请点击显示答案。"}
        state["hint_level"] = min(2, int(state.get("hint_level") or 0) + 1)
        if state["hint_level"] == 1:
            state["message"] = "先看知识点和公式名称，再对照选项。"
        else:
            state["message"] = "正确写法已经列出来了。对照之后再选一次。"
        payload = _public(session)
        _save()
        return payload


def next_item(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session:
            return {"ok": False, "message": "这一轮不存在，请重新开始。"}
        if session.get("ended"):
            return _public(session)
        formula = _current_formula(session)
        state = (session.get("states") or {}).get(formula["formula_code"]) if formula else None
        if _question_type(str(session.get("question_type") or "")) == "dictation":
            if not isinstance(state, dict) or not state.get("answered"):
                return {"ok": False, "message": "请先显示答案，并勾选默写是否正确。"}
        elif not isinstance(state, dict) or not state.get("correct"):
            return {"ok": False, "message": "选对以后，才能进入下一条。"}
        session["index"] = int(session.get("index") or 0) + 1
        if _current_formula(session) is None:
            session["ended"] = True
        payload = _public(session)
        if payload.get("ended"):
            try:
                from word_math_md.learning_store import questions_for_knowledge, weakest_knowledge

                code = weakest_knowledge(str(session.get("student_id") or "")) or str(
                    (session.get("knowledge_codes") or [session.get("knowledge_code") or ""])[0] or ""
                )
                follow = questions_for_knowledge(code, 3, easy_first=True) if code else []
                if code:
                    payload["follow_up"] = {
                        "knowledge_code": code,
                        "questions": follow,
                        "text": "公式默写完成后，接着练这个知识点的 2 到 3 道基础题。",
                    }
            except Exception:
                pass
        _save()
        return payload


def show_answer(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session or session.get("ended"):
            return {"ok": False, "message": "这一轮不存在，请重新开始。"}
        if _question_type(str(session.get("question_type") or "")) != "dictation":
            return {"ok": False, "message": "当前不是默写公式。"}
        formula = _current_formula(session)
        if not formula:
            return {"ok": False, "message": "这一轮已经结束。"}
        payload = _public(session)
        state = session["states"][formula["formula_code"]]
        state["revealed"] = True
        state["message"] = "请对照纸上的默写，勾选是否正确。"
        payload = _public(session)
        _save()
        return payload


def self_check(session_id: str, correct: bool) -> dict[str, Any]:
    with _LOCK:
        _load()
        session = _SESSIONS.get((session_id or "").strip())
        if not session or session.get("ended"):
            return {"ok": False, "message": "这一轮不存在，请重新开始。"}
        if _question_type(str(session.get("question_type") or "")) != "dictation":
            return {"ok": False, "message": "当前不是默写公式。"}
        formula = _current_formula(session)
        if not formula:
            return {"ok": False, "message": "这一轮已经结束。"}
        payload = _public(session)
        state = session["states"][formula["formula_code"]]
        if not state.get("revealed"):
            return {"ok": False, "message": "请先显示答案，再勾选是否正确。"}
        if state.get("answered"):
            return {"ok": False, "message": "这一条已经勾选过了。"}
        state["answered"] = True
        state["correct"] = bool(correct)
        state["self_correct"] = bool(correct)
        state["message"] = "已记录：这条公式默写正确。" if correct else "已记录：这条公式默写还不正确，对应知识点会记为记忆薄弱。"
        _record_dictation(session, formula, bool(correct))
        try:
            from word_math_md.learning_store import record_formula

            record_formula(
                str(session.get("student_id") or ""),
                str(formula.get("knowledge_code") or ""),
                bool(correct),
                str(formula.get("title") or ""),
            )
        except Exception:
            pass
        payload = _public(session)
        _save()
        return payload
