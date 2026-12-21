"""One knowledge point, one shuffled round, one question at a time."""

from __future__ import annotations

import json
import random
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any

from word_math_md.daily_practice import check_answer, public_question
from word_math_md.exam_bank import get_questions_by_ids, list_knowledge_points, list_questions_by_knowledge
from word_math_md.knowledge_catalog import list_catalog

_LOCK = threading.Lock()
_SESSIONS: dict[str, dict[str, Any]] = {}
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


def _question_ids(code: str) -> list[str]:
    found = list_questions_by_knowledge([code], limit=400)
    ids = []
    seen = set()
    for item in found.get("questions") or []:
        qid = str(item.get("id") or "")
        if qid and qid not in seen:
            seen.add(qid)
            ids.append(qid)
    return ids


def _public_current(session: dict[str, Any]) -> dict[str, Any] | None:
    queue = list(session.get("queue") or [])
    index = int(session.get("index") or 0)
    while index < len(queue):
        rows = get_questions_by_ids([queue[index]])
        if rows:
            session["index"] = index
            session["queue"] = queue
            session["current_row"] = rows[0]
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
        "submitted": bool(session.get("submitted")),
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


def start_round(code: str, resume_session_id: str = "") -> dict[str, Any]:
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
        random.shuffle(ids)
        meta = _point_meta(wanted)
        session = {
            "id": str(uuid.uuid4()),
            "code": wanted,
            "description": meta.get("description") or "",
            "queue": ids,
            "index": 0,
            "submitted": False,
            "results": [],
            "last_result": None,
            "ended": False,
        }
        _SESSIONS[session["id"]] = session
        payload = _payload(session)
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
        if session.get("submitted"):
            return {"ok": False, "message": "这道题已经提交过了。"}
        question = _public_current(session)
        if not question:
            session["ended"] = True
            payload = _payload(session)
            _save_store()
            return payload
        row = session.get("current_row") if isinstance(session.get("current_row"), dict) else None
        if not row or str(row.get("id") or "") != str(question.get("id") or ""):
            rows = get_questions_by_ids([str(question.get("id"))])
            row = rows[0] if rows else None
        if not row:
            return {"ok": False, "message": "当前题目已不存在，请进入下一题。"}
        graded = check_answer(row, answer)
        result = {
            "question_id": question.get("id"),
            "correct": bool(graded.get("correct")),
            "status": graded.get("status"),
        }
        session["submitted"] = True
        session["last_result"] = result
        session.setdefault("results", []).append(result)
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
        if not session.get("submitted"):
            return {"ok": False, "message": "请先提交当前题。"}
        queue = list(session.get("queue") or [])
        index = int(session.get("index") or 0)
        if index >= len(queue):
            return {"ok": False, "message": "当前没有可讲解的题目。"}
        row = session.get("current_row") if isinstance(session.get("current_row"), dict) else None
        if not row or str(row.get("id") or "") != str(queue[index]):
            rows = get_questions_by_ids([queue[index]])
            row = rows[0] if rows else None
        if not row:
            return {"ok": False, "message": "当前题目已不存在。"}
        code = str(session.get("code") or "")
        description = str(session.get("description") or "")
        hint = f"这题用到：{code} {description}".strip() if code or description else "先看题目在问什么，再决定用哪条知识。"
        return {
            "ok": True,
            "hint": hint,
            "answer_md": row.get("answer_md") or "",
            "analysis_md": row.get("analysis_md") or "",
            "solution_md": row.get("solution_md") or "",
        }


def reset_store(path: Path | None = None) -> None:
    global _STORE
    with _LOCK:
        _SESSIONS.clear()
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
        session["index"] = int(session.get("index") or 0) + 1
        session["submitted"] = False
        session["last_result"] = None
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
