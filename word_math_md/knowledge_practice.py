"""One knowledge point, one shuffled round, one question at a time."""

from __future__ import annotations

import json
import random
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from word_math_md.daily_practice import (
    check_answer,
    mark_variant_checked,
    public_question,
    public_variant,
    variant_reviewed,
)
from word_math_md.exam_bank import get_questions_by_ids, list_knowledge_points, list_questions_by_knowledge
from word_math_md.knowledge_catalog import list_catalog
from word_math_md.question_variant import variant_question
from word_math_md.solution_steps import ensure_question_steps
from word_math_md.step_coach import after_original, continue_to_variant, mark_mastered, new_coach, next_solution_hint, public_coach

_LOCK = threading.Lock()
_CACHE_LOCK = threading.Lock()
_SESSIONS: dict[str, dict[str, Any]] = {}
_QUESTION_CACHE: dict[str, dict[str, Any]] = {}
_STORE = Path(tempfile.gettempdir()) / "word-math-md-practice-sessions.json"


def _load_store() -> None:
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


def _save_store() -> None:
    _STORE.write_text(json.dumps(_SESSIONS, ensure_ascii=False), encoding="utf-8")


def list_practice_points() -> list[dict[str, Any]]:
    rows = []
    for item in list_catalog():
        rows.append(
            {
                "code": item.get("code") or "",
                "description": item.get("description") or "",
                "semester": item.get("semester") or "",
                "major_category": item.get("major_category") or "",
                "minor_category": item.get("minor_category") or "",
                "question_count": int(item.get("question_count") or 0),
            }
        )
    return rows


def _point_meta(code: str) -> dict[str, str]:
    for item in list_knowledge_points(limit=2000):
        if str(item.get("code") or "") == code:
            return {
                "code": code,
                "description": str(item.get("description") or ""),
            }
    return {"code": code, "description": ""}


def _remember_questions(rows: list[dict[str, Any]]) -> None:
    with _CACHE_LOCK:
        for row in rows:
            qid = str(row.get("id") or "")
            if qid and row.get("stem_md") is not None:
                _QUESTION_CACHE[qid] = row


def _cached_question(qid: str) -> dict[str, Any] | None:
    with _CACHE_LOCK:
        row = _QUESTION_CACHE.get(qid)
        return dict(row) if isinstance(row, dict) else None


def _load_questions(question_ids: list[str]) -> list[dict[str, Any]]:
    with _CACHE_LOCK:
        missing = [qid for qid in question_ids if qid and qid not in _QUESTION_CACHE]
    if missing:
        _remember_questions(get_questions_by_ids(missing))
    rows = []
    for qid in question_ids:
        row = _cached_question(qid)
        if row:
            rows.append(row)
    return rows


def _prefetch_ids(question_ids: list[str]) -> None:
    with _CACHE_LOCK:
        missing = [qid for qid in question_ids if qid and qid not in _QUESTION_CACHE]
    if not missing:
        return
    try:
        _remember_questions(get_questions_by_ids(missing))
    except Exception:
        return


def _schedule_prefetch(session: dict[str, Any]) -> None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    upcoming = [str(qid) for qid in queue[index + 1 : index + 3] if qid]
    if upcoming:
        threading.Thread(target=_prefetch_ids, args=(upcoming,), daemon=True).start()


def _question_ids(code: str) -> list[str]:
    from word_math_md.learning_store import difficulty_key

    found = list_questions_by_knowledge([code], limit=400)
    rows = [item for item in (found.get("questions") or []) if isinstance(item, dict)]
    _remember_questions(rows)
    rows.sort(key=difficulty_key)
    ids = []
    seen = set()
    for item in rows:
        qid = str(item.get("id") or "")
        if qid and qid not in seen:
            seen.add(qid)
            ids.append(qid)
    return ids


def _current_row(session: dict[str, Any]) -> dict[str, Any] | None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    if index >= len(queue):
        return None
    qid = str(queue[index] or "")
    cached = session.get("current_row") if isinstance(session.get("current_row"), dict) else None
    if cached and str(cached.get("id") or "") == qid:
        return cached
    rows = _load_questions([qid])
    if not rows:
        return None
    session["current_row"] = rows[0]
    return rows[0]


def _steps(session: dict[str, Any]) -> list[dict[str, Any]]:
    row = _current_row(session)
    if not row:
        return []
    return ensure_question_steps(row, persist=True)


def _coach(session: dict[str, Any]) -> dict[str, Any]:
    coach = session.get("coach")
    if not isinstance(coach, dict):
        coach = new_coach(_steps(session))
        session["coach"] = coach
    return coach


def _public_current(session: dict[str, Any]) -> dict[str, Any] | None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    while index < len(queue):
        qid = str(queue[index] or "")
        cached = session.get("current_row") if isinstance(session.get("current_row"), dict) else None
        if cached and str(cached.get("id") or "") == qid:
            session["index"] = index
            session["queue"] = queue
            return public_question(cached)
        rows = _load_questions([qid])
        if rows:
            session["index"] = index
            session["queue"] = queue
            session["current_row"] = rows[0]
            _schedule_prefetch(session)
            return public_question(rows[0])
        queue.pop(index)
    session["queue"] = queue
    session["index"] = index
    return None


def _progress(session: dict[str, Any]) -> dict[str, Any]:
    results = list(session.get("results") or [])
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    total = len(queue)
    current_no = min(index + 1, total) if total else 0
    return {
        "index": index,
        "current_no": current_no,
        "total": total,
        "answered": len(results),
        "correct_count": sum(1 for item in results if item.get("correct")),
        "submitted": bool(session.get("submitted")) or (session.get("coach") or {}).get("phase") not in {None, "answering"},
        "mastered": bool((session.get("coach") or {}).get("mastered")),
        "ended": bool(session.get("ended")),
    }


def _summary(session: dict[str, Any]) -> dict[str, Any]:
    results = list(session.get("results") or [])
    wrong = [str(item.get("question_id")) for item in results if not item.get("correct")]
    return {
        "answered": len(results),
        "correct_count": sum(1 for item in results if item.get("correct")),
        "wrong_question_ids": wrong,
        "total": len(session.get("queue") or []),
    }


def _payload(session: dict[str, Any]) -> dict[str, Any]:
    question = None if session.get("ended") else _public_current(session)
    if question is None and not session.get("ended") and not (session.get("queue") or []):
        session["ended"] = True
    progress = _progress(session)
    out = {
        "ok": True,
        "session_id": session.get("id"),
        "knowledge": {
            "code": session.get("code") or "",
            "description": session.get("description") or "",
        },
        "question": question,
        "progress": progress,
        "last_result": session.get("last_result"),
        "coach": public_coach(_coach(session), _steps(session)) if question else None,
        "variant": public_variant(session["variant"]) if isinstance(session.get("variant"), dict) else None,
        "student_id": session.get("student_id") or "",
        "help": session.get("help"),
        "difficulty": session.get("difficulty") or "基础",
        "formula_first": bool(session.get("formula_first")),
    }
    if session.get("ended") or question is None:
        session["ended"] = True
        out["ended"] = True
        out["question"] = None
        out["summary"] = _summary(session)
        out["progress"] = _progress(session)
    else:
        out["ended"] = False
    return out


def start_round(code: str, resume_session_id: str = "", student_id: str = "") -> dict[str, Any]:
    wanted = (code or "").strip()
    if not wanted:
        return {"ok": False, "message": "请先选择一个知识点。"}
    with _LOCK:
        _load_store()
        resume_id = (resume_session_id or "").strip()
        if resume_id and resume_id in _SESSIONS:
            session = _SESSIONS[resume_id]
            if session.get("code") == wanted and not session.get("ended"):
                payload = _payload(session)
                _save_store()
                return payload
        ids = _question_ids(wanted)
        if not ids:
            return {"ok": False, "message": "这个知识点下还没有题目。请先给题目勾选这个知识点。"}
        meta = _point_meta(wanted)
        from word_math_md.learning_store import hint_policy

        formula_first = True
        session = {
            "id": str(uuid.uuid4()),
            "code": wanted,
            "description": meta.get("description") or "",
            "student_id": student_id,
            "consecutive_wrong": 0,
            "formula_first": formula_first,
            "difficulty": "基础",
            "queue": ids,
            "index": 0,
            "submitted": False,
            "results": [],
            "last_result": None,
            "ended": False,
            "coach": None,
            "variant": None,
        }
        _SESSIONS[session["id"]] = session
        payload = _payload(session)
        from word_math_md.learning_store import help_for_knowledge, hint_policy as _hint_policy

        payload["help"] = help_for_knowledge(wanted)
        if _hint_policy(student_id, wanted) == "strong":
            payload["message"] = "这个知识点的公式还需要先确认。先看公式或动画，再开始做题。"
            payload["help"]["reason"] = payload["message"]
        else:
            payload["message"] = "先看懂这个知识点，再开始做题。"
        session["help"] = payload["help"]
        _save_store()
        return payload


def get_session(session_id: str) -> dict[str, Any] | None:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return None
        payload = _payload(session)
        _save_store()
        return payload


def submit_answer(session_id: str, answer: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        if session.get("ended"):
            return {"ok": False, "message": "本轮已经结束。"}
        if _coach(session).get("phase") not in {"answering", None}:
            return {"ok": False, "message": "这道题已经提交过了。"}
        question = _public_current(session)
        if not question:
            session["ended"] = True
            payload = _payload(session)
            _save_store()
            return payload
        row = session.get("current_row") if isinstance(session.get("current_row"), dict) else None
        if not row or str(row.get("id") or "") != str(question.get("id") or ""):
            rows = _load_questions([str(question.get("id"))])
            row = rows[0] if rows else None
        if not row:
            return {"ok": False, "message": "当前题目已不存在，请进入下一题。"}
        graded = check_answer(row, answer)
        result = {
            "question_id": question.get("id"),
            "correct": bool(graded.get("correct")),
            "status": graded.get("status"),
        }
        coach = _coach(session)
        steps = _steps(session)
        after_original(coach, steps, bool(result.get("correct")))
        independent = bool(result.get("correct")) and int(coach.get("hint_level") or 0) == 0
        if result.get("correct") and independent:
            coach["message"] = "这题没有看提示，也没有看详解。你是自己做对的。下面做一道变式。"
        elif result.get("correct"):
            coach["message"] = "这题做对了。下次可以试着先不看提示。下面做一道变式。"
        if result.get("correct"):
            session["consecutive_wrong"] = 0
            session["difficulty"] = "试卷"
            session["help"] = None
        else:
            session["consecutive_wrong"] = int(session.get("consecutive_wrong") or 0) + 1
            from word_math_md.learning_store import help_for_knowledge

            session["help"] = help_for_knowledge(str(session.get("code") or ""))
            if int(session.get("consecutive_wrong") or 0) >= 2:
                session["help"]["reason"] = "连续两题还不稳，先看这个知识点的公式或课件，下一题会退回更基础的题。"
                session["difficulty"] = "基础"
        session["last_independent"] = independent
        session["last_answer"] = answer
        try:
            from word_math_md.learning_store import record_question

            record_question(
                str(session.get("student_id") or ""),
                question_id=str(question.get("id") or ""),
                knowledge_code=str(session.get("code") or ""),
                source="practice",
                student_answer=answer,
                original_correct=bool(result.get("correct")),
                independent=independent,
                hint_steps=int(coach.get("hint_level") or 0) or (0 if result.get("correct") else 1),
                stuck_step=0 if result.get("correct") else 1,
            )
        except Exception:
            pass
        session["submitted"] = coach.get("phase") != "answering"
        session["last_result"] = result
        results = session.setdefault("results", [])
        if results and results[-1].get("question_id") == result.get("question_id"):
            results[-1] = result
        else:
            results.append(result)
        payload = _payload(session)
        payload["result"] = result
        _save_store()
        return payload


def explain_current(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        if session.get("ended"):
            return {"ok": False, "message": "本轮已经结束。"}
        payload = next_solution_hint(_coach(session), _steps(session))
        _save_store()
        return payload


def submit_current_step(session_id: str, answer: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        result = continue_to_variant(_coach(session))
        if not result.get("ok"):
            return result
        payload = _payload(session)
        _save_store()
        return payload


def start_variant(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        coach = _coach(session)
        ready = continue_to_variant(coach) if coach.get("phase") == "stepping" else {"ok": coach.get("phase") == "variant"}
        if not ready.get("ok"):
            return {"ok": False, "message": "先做完原题，再做变式。"}
        row = _current_row(session)
        if not row:
            return {"ok": False, "message": "当前题目已不存在。"}
    try:
        variant = variant_question(row)
    except Exception as exc:
        variant = {"supported": False, "message": f"变式失败：{exc}"}
    with _LOCK:
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        if variant.get("supported"):
            saved = dict(variant)
            saved["type_code"] = row.get("type_code") or variant.get("type_code") or ""
            session["variant"] = saved
            _coach(session)["message"] = "变式已准备好。方法不变，先自己做。"
        else:
            mark_mastered(_coach(session), "这道题暂时没有变式。原题已经做完，可以进入下一题。")
        payload = _payload(session)
        _save_store()
        return payload


def check_variant(session_id: str, answer: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        variant = session.get("variant") if isinstance(session.get("variant"), dict) else None
        if not variant:
            return {"ok": False, "message": "请先生成这道题的变式。"}
        graded = check_answer(
            {
                "type_code": variant.get("type_code") or "solution",
                "answer_md": variant.get("answer") or variant.get("answer_md") or "",
            },
            answer,
        )
        coach = _coach(session)
        mark_variant_checked(variant, bool(graded.get("correct")))
        if graded.get("correct"):
            mark_mastered(coach, "变式也对了。这道题会了，可以进入下一题。")
        else:
            coach["message"] = "变式还不对。下面是正确答案和详解，看完可以进入下一题。"
        try:
            from word_math_md.learning_store import record_question

            row = _current_row(session) or {}
            record_question(
                str(session.get("student_id") or ""),
                question_id=str(row.get("id") or ""),
                knowledge_code=str(session.get("code") or ""),
                source="practice",
                student_answer=str(session.get("last_answer") or answer),
                original_correct=bool((session.get("last_result") or {}).get("correct")),
                independent=bool(session.get("last_independent")),
                hint_steps=int(coach.get("hint_level") or 0),
                variant_correct=bool(graded.get("correct")),
            )
        except Exception:
            pass
        payload = _payload(session)
        payload["variant_correct"] = bool(graded.get("correct"))
        _save_store()
        return payload


def reset_store(path: Path | None = None) -> None:
    global _STORE
    with _LOCK:
        _SESSIONS.clear()
        with _CACHE_LOCK:
            _QUESTION_CACHE.clear()
        if path is not None:
            _STORE = path
        if _STORE.exists():
            _STORE.unlink()


def next_question(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        if session.get("ended"):
            return _payload(session)
        if not session.get("submitted"):
            return {"ok": False, "message": "请先提交当前题。"}
        if not (_coach(session).get("mastered") or variant_reviewed(session.get("variant"))):
            return {"ok": False, "message": "请先提交变式。提交后会给出正确答案和详解，然后可以进入下一题。"}
        session["index"] = int(session.get("index") or 0) + 1
        queue = list(session.get("queue") or [])
        index = int(session.get("index") or 0)
        remain = queue[index:]
        if remain:
            rows = _load_questions(remain)
            from word_math_md.learning_store import difficulty_key

            if int(session.get("consecutive_wrong") or 0) >= 2:
                rows.sort(key=difficulty_key)
                session["difficulty"] = "基础"
            elif session.get("last_independent"):
                rows.sort(key=difficulty_key, reverse=True)
                session["difficulty"] = "试卷"
            session["queue"] = queue[:index] + [str(item.get("id") or "") for item in rows if item.get("id")]
        session["submitted"] = False
        session["last_result"] = None
        session["current_row"] = None
        session["coach"] = None
        session["variant"] = None
        if _public_current(session) is None:
            session["ended"] = True
        payload = _payload(session)
        _save_store()
        return payload


def finish_round(session_id: str) -> dict[str, Any]:
    with _LOCK:
        _load_store()
        session = _SESSIONS.get(session_id)
        if not session:
            return {"ok": False, "message": "本轮练习不存在，请重新选择知识点。"}
        session["ended"] = True
        payload = _payload(session)
        _save_store()
        return payload
