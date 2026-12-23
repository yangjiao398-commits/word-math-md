"""Turn a stored analysis and solution into short student steps."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from word_math_md.sheet_grade import normalize_blank

_SENTENCE = re.compile(r"(?<=[。！？；])")
_MATH = re.compile(r"\$([^$]+)\$")
_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_EXPECT_TAIL = re.compile(
    r"(?:故选|所以选|因此选|答案[是为：:]|所以|因此|故)\s*([A-Da-d]|[^。；\n]{1,28})"
)
_MAX_STEPS = 6
_VERSION = 1


def _clean(text: str) -> str:
    from word_math_md.daily_practice import unescape_markup

    value = unescape_markup(text or "")
    value = _IMAGE.sub(" ", value)
    value = value.replace("**", "")
    return re.sub(r"[ \t]+", " ", value).strip()


def source_hash(analysis_md: str, solution_md: str) -> str:
    raw = f"{_clean(analysis_md)}\n{_clean(solution_md)}".encode("utf-8")
    return hashlib.sha1(raw).hexdigest()


def _chunks(text: str) -> list[str]:
    parts: list[str] = []
    for line in re.split(r"\n+", text):
        line = line.strip(" \t-•")
        if not line:
            continue
        bits = [bit.strip() for bit in _SENTENCE.split(line) if bit.strip()]
        parts.extend(bits or [line])
    merged: list[str] = []
    for part in parts:
        if merged and len(re.sub(r"\s+", "", part)) < 8:
            merged[-1] = merged[-1] + part
        else:
            merged.append(part)
    if len(merged) <= _MAX_STEPS:
        return merged
    folded = merged[: _MAX_STEPS - 1]
    folded.append("".join(merged[_MAX_STEPS - 1 :]))
    return folded


def _action(chunk: str, index: int) -> str:
    head = re.split(r"[，,。：:]", chunk, maxsplit=1)[0].strip()
    head = re.sub(r"\$[^$]*\$", "", head).strip()
    if 2 <= len(head) <= 18:
        return head
    return f"第 {index} 步"


def _expect(chunk: str) -> str:
    maths = [item.strip() for item in _MATH.findall(chunk) if item.strip()]
    if maths:
        return maths[-1]
    tail = _EXPECT_TAIL.search(chunk)
    if tail:
        return tail.group(1).strip(" 。；;，,")
    plain = re.sub(r"\s+", "", chunk)
    return plain[-18:] if plain else ""


def extract_steps(analysis_md: str, solution_md: str) -> list[dict[str, str]]:
    """Build steps from the stored text. Empty when there is nothing to split."""
    analysis = _clean(analysis_md)
    solution = _clean(solution_md)
    chunks = _chunks(analysis)
    for chunk in _chunks(solution):
        if chunk not in chunks:
            chunks.append(chunk)
    if len(chunks) > _MAX_STEPS:
        chunks = chunks[: _MAX_STEPS - 1] + ["".join(chunks[_MAX_STEPS - 1 :])]
    steps = []
    for index, chunk in enumerate(chunks, start=1):
        expect = _expect(chunk)
        if not chunk or not expect:
            continue
        steps.append(
            {
                "action": _action(chunk, index),
                "ask": f"第 {index} 步先自己做。这一步你得到什么？",
                "reveal": chunk,
                "expect": expect,
            }
        )
    return steps


def step_matches(expect: str, student: str) -> bool:
    got = normalize_blank(student)
    want = normalize_blank(expect)
    if not got or not want:
        return False
    if got == want:
        return True
    if len(got) >= 2 and (got in want or want in got):
        return True
    return False


def question_has_steps(question: dict[str, Any]) -> bool:
    """True when a question already has steps or can produce them from its text."""
    if stored_steps(question):
        return True
    return bool(
        extract_steps(
            str(question.get("analysis_md") or ""),
            str(question.get("solution_md") or ""),
        )
    )


def stored_steps(question: dict[str, Any]) -> list[dict[str, Any]]:
    extra = question.get("extra") if isinstance(question.get("extra"), dict) else {}
    steps = extra.get("solution_steps") if isinstance(extra, dict) else None
    digest = source_hash(str(question.get("analysis_md") or ""), str(question.get("solution_md") or ""))
    if (
        isinstance(extra, dict)
        and extra.get("solution_steps_hash") == digest
        and isinstance(steps, list)
        and steps
    ):
        return [step for step in steps if isinstance(step, dict) and step.get("ask") and step.get("expect")]
    return []


def attach_scenes(question_id: str, steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not steps or not question_id:
        return steps
    try:
        from word_math_md.exam_bank import get_deepseek_animation

        saved = get_deepseek_animation(question_id)
    except Exception:
        saved = None
    scene = (saved or {}).get("scene") if isinstance(saved, dict) else None
    scene_steps = scene.get("steps") if isinstance(scene, dict) else None
    if not isinstance(scene_steps, list) or not scene_steps:
        return steps
    attached = []
    for index, step in enumerate(steps):
        item = dict(step)
        if index < len(scene_steps):
            item["scene_href"] = (
                "/static/plane-player.html?scene="
                f"/api/exam-bank/questions/{question_id}/deepseek-animation/scene"
                f"&embed=1&auto=1&until={index + 1}"
            )
        attached.append(item)
    return attached


def ensure_question_steps(question: dict[str, Any], *, persist: bool = False) -> list[dict[str, Any]]:
    """Return stored steps, or extract them and optionally write them onto the question."""
    existing = stored_steps(question)
    if existing:
        steps = existing
    else:
        steps = extract_steps(str(question.get("analysis_md") or ""), str(question.get("solution_md") or ""))
        if steps and persist and question.get("id"):
            _persist_steps(question, steps)
    question["solution_steps"] = steps
    return attach_scenes(str(question.get("id") or ""), steps)


def _persist_steps(question: dict[str, Any], steps: list[dict[str, str]]) -> None:
    question_id = str(question.get("id") or "")
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", question_id):
        return
    try:
        from word_math_md.exam_bank import _client

        client = _client()
        found = client.table("questions").select("id,extra").eq("id", question_id).limit(1).execute()
        if not found.data:
            return
        extra = found.data[0].get("extra") if isinstance(found.data[0].get("extra"), dict) else {}
        extra = dict(extra or {})
        extra["solution_steps"] = steps
        extra["solution_steps_hash"] = source_hash(
            str(question.get("analysis_md") or ""),
            str(question.get("solution_md") or ""),
        )
        extra["solution_steps_version"] = _VERSION
        client.table("questions").update({"extra": extra}).eq("id", question_id).execute()
        question["extra"] = extra
    except Exception:
        return


def saved_variant_ids(question_ids: list[str]) -> set[str]:
    ids = [qid for qid in question_ids if re.fullmatch(r"[0-9a-fA-F-]{36}", qid or "")]
    if not ids:
        return set()
    try:
        from word_math_md.exam_bank import _client

        client = _client()
        found: set[str] = set()
        for start in range(0, len(ids), 80):
            chunk = ids[start : start + 80]
            res = (
                client.table("variant_questions")
                .select("source_question_id,supported")
                .in_("source_question_id", chunk)
                .eq("supported", True)
                .execute()
            )
            for row in res.data or []:
                if row.get("source_question_id"):
                    found.add(str(row["source_question_id"]))
        return found
    except Exception:
        return set()
