"""Shared reveal flow for daily practice and knowledge practice."""

from __future__ import annotations

from typing import Any

def new_coach(steps: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "phase": "answering",
        "step_index": 0,
        "revealed": False,
        "has_steps": bool(steps),
        "mastered": False,
        "message": "先自己做这一题。需要时只能看当前这一步的问句。",
    }


def public_coach(coach: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    phase = str(coach.get("phase") or "answering")
    current = steps[0] if steps else None
    shown = []
    if phase == "stepping":
        for step in steps:
            shown.append(
                {
                    "action": str(step.get("action") or ""),
                    "reveal": str(step.get("reveal") or ""),
                    "scene_href": str(step.get("scene_href") or ""),
                }
            )
    return {
        "phase": phase,
        "has_steps": bool(steps),
        "step_no": 0,
        "step_total": len(steps),
        "action": "",
        "ask": str(current.get("ask") or "") if phase == "answering" and current else "",
        "revealed": phase == "stepping",
        "reveal": "",
        "expect": "",
        "scene_href": "",
        "steps": shown,
        "mastered": bool(coach.get("mastered")),
        "message": str(coach.get("message") or ""),
    }


def _hint_from_step(step: dict[str, Any], index: int) -> str:
    import re

    action = str(step.get("action") or "").strip()
    reveal = str(step.get("reveal") or "").strip()
    reveal = re.split(r"(解得|故选|所以选|因此选|答案[是为])", reveal, maxsplit=1)[0]
    reveal = reveal.strip(" ，,。；;：:")
    body = reveal or action or "先看这一步在求什么"
    if action and not re.fullmatch(r"第\s*\d+\s*步", action) and action not in body and body not in action:
        body = f"{action}。{body}"
    return f"第 {index} 步提示：{body}"


def next_solution_hint(coach: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    if not steps:
        return {
            "ok": True,
            "has_steps": False,
            "hint": "这道题还没有分步详解。先自己做完再提交。",
            "hints": [],
            "hint_level": 0,
            "hint_total": 0,
            "done": True,
        }
    level = int(coach.get("hint_level") or 0)
    if level < len(steps):
        level += 1
        coach["hint_level"] = level
    hints = [_hint_from_step(steps[index], index + 1) for index in range(level)]
    return {
        "ok": True,
        "has_steps": True,
        "step_no": level,
        "hint": hints[-1],
        "hints": hints,
        "hint_level": level,
        "hint_total": len(steps),
        "done": level >= len(steps),
    }


def hint_ask(coach: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    if not steps:
        return {
            "ok": True,
            "has_steps": False,
            "hint": "这道题还没有分步详解。先自己做完再提交，不要假装能逐步讲。",
        }
    index = int(coach.get("step_index") or 0)
    if coach.get("phase") != "stepping":
        index = 0
    index = max(0, min(index, len(steps) - 1))
    return {
        "ok": True,
        "has_steps": True,
        "step_no": index + 1,
        "hint": str(steps[index].get("ask") or ""),
    }


def after_original(coach: dict[str, Any], steps: list[dict[str, Any]], correct: bool) -> dict[str, Any]:
    if correct:
        coach["phase"] = "variant"
        coach["revealed"] = False
        coach["message"] = "原题做对了。先跳过讲解，做一道变式。变式做对，才算这道题会了。"
        return coach
    if not steps:
        coach["phase"] = "answering"
        coach["message"] = "还不对。这道题还没有分步详解，可以再试一次。"
        return coach
    coach["phase"] = "stepping"
    coach["step_index"] = 0
    coach["revealed"] = True
    coach["message"] = "还不对。下面按步骤列出详解，对照你自己的思路。看完再做变式。"
    return coach


def continue_to_variant(coach: dict[str, Any]) -> dict[str, Any]:
    if coach.get("phase") == "variant":
        return {"ok": True}
    if coach.get("phase") != "stepping":
        return {"ok": False, "message": "先做完原题，再做变式。"}
    coach["phase"] = "variant"
    coach["message"] = "对照完了。下面做变式，变式做对才算这道题会了。"
    return {"ok": True}


def submit_step(coach: dict[str, Any], steps: list[dict[str, Any]], answer: str) -> dict[str, Any]:
    del steps, answer
    return continue_to_variant(coach)


def mark_mastered(coach: dict[str, Any], message: str) -> dict[str, Any]:
    coach["phase"] = "mastered"
    coach["mastered"] = True
    coach["revealed"] = False
    coach["message"] = message
    return coach
