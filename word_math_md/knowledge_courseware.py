"""Upload PPT courseware, store PDF, and list knowledge-point files."""

from __future__ import annotations

import hashlib
import re
import subprocess
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from word_math_md.exam_bank import BUCKET, _client, _ensure_bucket, public_asset_url

TABLE = "knowledge_point_courseware"
MAX_BYTES = 80 * 1024 * 1024
ALLOWED_SUFFIX = {".ppt", ".pptx"}
PDF_MIME = "application/pdf"
CONVERT_TIMEOUT_SEC = 180
POWERPNT_CANDIDATES = (
    Path(r"C:\Program Files\Microsoft Office\root\Office16\POWERPNT.EXE"),
    Path(r"C:\Program Files (x86)\Microsoft Office\root\Office16\POWERPNT.EXE"),
    Path(r"C:\Program Files\Microsoft Office\Office16\POWERPNT.EXE"),
)
_CONVERT_LOCK = threading.Lock()
_PS_CONVERT = r"""
param(
  [Parameter(Mandatory = $true)][string]$Src,
  [Parameter(Mandatory = $true)][string]$Dst
)
$ErrorActionPreference = 'Stop'
$ppt = $null
$pres = $null
$startedHere = $false
try {
  $before = @(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue)
  $ppt = New-Object -ComObject PowerPoint.Application
  $after = @(Get-Process -Name POWERPNT -ErrorAction SilentlyContinue)
  $startedHere = ($before.Count -eq 0 -and $after.Count -gt 0)
  $pres = $ppt.Presentations.Open($Src, $true, $false, $false)
  if (Test-Path -LiteralPath $Dst) { Remove-Item -LiteralPath $Dst -Force }
  $pres.SaveAs($Dst, 32)
  $pres.Close()
  $pres = $null
  if ($startedHere) { $ppt.Quit() }
} finally {
  if ($null -ne $pres) { try { $pres.Close() } catch {} }
  if ($startedHere -and $null -ne $ppt) { try { $ppt.Quit() } catch {} }
}
"""


def _storage_folder(code: str) -> str:
    safe = hashlib.sha1(code.encode("utf-8")).hexdigest()[:16]
    return f"knowledge-ppt/{safe}"


def _normalize_code(code: str) -> str:
    code = (code or "").strip()
    if not code:
        raise ValueError("无效的知识点编号。")
    return code


def _safe_filename(name: str) -> str:
    base = Path(name or "courseware.pptx").name
    base = re.sub(r'[\\/:*?"<>|]+', "_", base).strip() or "courseware.pptx"
    ext = Path(base).suffix.lower()
    if ext not in ALLOWED_SUFFIX:
        raise ValueError("仅支持 .ppt 或 .pptx 课件。")
    return base


def _pdf_filename(name: str) -> str:
    stem = Path(name or "courseware").stem or "courseware"
    return f"{stem}.pdf"


def _is_pdf_row(row: dict[str, Any]) -> bool:
    key = str(row.get("storage_key") or "").lower()
    filename = str(row.get("filename") or "").lower()
    mime = str(row.get("mime_type") or "").lower()
    return key.endswith(".pdf") or filename.endswith(".pdf") or mime == PDF_MIME


def powerpoint_available() -> bool:
    return any(path.is_file() for path in POWERPNT_CANDIDATES)


def convert_ppt_bytes_to_pdf(data: bytes, suffix: str) -> bytes:
    ext = (suffix or "").lower()
    if not ext.startswith("."):
        ext = f".{ext}"
    if ext not in ALLOWED_SUFFIX:
        raise ValueError("仅支持 .ppt 或 .pptx 课件。")
    if not data:
        raise ValueError("课件文件为空。")
    if not powerpoint_available():
        raise ValueError("本机未安装 PowerPoint，无法把课件转成 PDF。")
    with _CONVERT_LOCK:
        with tempfile.TemporaryDirectory(prefix="cw-pdf-") as tmp:
            folder = Path(tmp)
            src = folder / f"source{ext}"
            dst = folder / "courseware.pdf"
            script = folder / "convert.ps1"
            src.write_bytes(data)
            script.write_text(_PS_CONVERT, encoding="utf-8")
            try:
                completed = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(script),
                        "-Src",
                        str(src),
                        "-Dst",
                        str(dst),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=CONVERT_TIMEOUT_SEC,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ValueError("课件转换为 PDF 超时，请稍后重试。") from exc
            if completed.returncode != 0 or not dst.is_file():
                detail = (completed.stderr or completed.stdout or "").strip()
                raise ValueError("课件转换为 PDF 失败。" + (f" {detail[:180]}" if detail else ""))
            pdf = dst.read_bytes()
    if not pdf.startswith(b"%PDF"):
        raise ValueError("课件转换为 PDF 失败。")
    if len(pdf) > MAX_BYTES:
        raise ValueError("转换后的 PDF 超过 80 MB。")
    return pdf


def serialize_courseware(row: dict[str, Any]) -> dict[str, Any]:
    key = str(row.get("storage_key") or "")
    url = public_asset_url(key) if key else ""
    item_id = str(row.get("id") or "")
    preview = f"/api/exam-bank/knowledge-courseware/{item_id}/file" if item_id else url
    filename = row.get("filename") or ""
    if _is_pdf_row(row):
        filename = _pdf_filename(filename or "courseware.pdf")
    return {
        "id": row.get("id"),
        "knowledge_code": row.get("knowledge_code"),
        "title": row.get("title") or filename or "",
        "filename": filename,
        "mime_type": PDF_MIME if _is_pdf_row(row) else (row.get("mime_type") or ""),
        "byte_size": int(row.get("byte_size") or 0),
        "sort_order": int(row.get("sort_order") or 0),
        "public_url": url,
        "preview_url": preview,
        "download_url": f"{preview}?download=1" if item_id else url,
        "office_view_url": preview,
        "created_at": row.get("created_at"),
    }


def _download_storage(client, key: str) -> bytes:
    data = client.storage.from_(BUCKET).download(key)
    if isinstance(data, bytes):
        return data
    if hasattr(data, "read"):
        return data.read()
    return bytes(data or b"")


def _upload_pdf(client, code: str, pdf: bytes) -> str:
    _ensure_bucket(client)
    key = f"{_storage_folder(code)}/{uuid.uuid4().hex[:16]}.pdf"
    client.storage.from_(BUCKET).upload(
        key,
        pdf,
        {"content-type": PDF_MIME, "upsert": "false", "cache-control": "3600"},
    )
    return key


def _ensure_pdf_row(client, row: dict[str, Any]) -> dict[str, Any]:
    if _is_pdf_row(row):
        return row
    key = str(row.get("storage_key") or "")
    code = str(row.get("knowledge_code") or "")
    item_id = str(row.get("id") or "")
    if not key or not code or not item_id:
        return row
    raw = _download_storage(client, key)
    suffix = Path(key).suffix.lower() or Path(str(row.get("filename") or "")).suffix.lower() or ".pptx"
    pdf = convert_ppt_bytes_to_pdf(raw, suffix)
    new_key = _upload_pdf(client, code, pdf)
    now = datetime.now(timezone.utc).isoformat()
    updated = {
        "filename": _pdf_filename(str(row.get("filename") or "courseware.pptx")),
        "storage_key": new_key,
        "mime_type": PDF_MIME,
        "byte_size": len(pdf),
        "updated_at": now,
    }
    saved = client.table(TABLE).update(updated).eq("id", item_id).execute()
    try:
        client.storage.from_(BUCKET).remove([key])
    except Exception:
        pass
    merged = dict(row)
    merged.update((saved.data or [updated])[0])
    return merged


def list_courseware(code: str) -> list[dict[str, Any]]:
    code = _normalize_code(code)
    client = _client()
    res = (
        client.table(TABLE)
        .select("*")
        .eq("knowledge_code", code)
        .order("sort_order")
        .order("created_at")
        .execute()
    )
    rows = [_ensure_pdf_row(client, row) for row in (res.data or [])]
    return [serialize_courseware(row) for row in rows]


def list_courseware_for_codes(codes: list[str]) -> dict[str, list[dict[str, Any]]]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in codes:
        code = (raw or "").strip()
        if not code or code in seen:
            continue
        seen.add(code)
        cleaned.append(code)
    if not cleaned:
        return {}
    client = _client()
    res = (
        client.table(TABLE)
        .select("*")
        .in_("knowledge_code", cleaned)
        .order("sort_order")
        .order("created_at")
        .execute()
    )
    out: dict[str, list[dict[str, Any]]] = {code: [] for code in cleaned}
    for row in res.data or []:
        code = row.get("knowledge_code")
        if code in out:
            out[code].append(serialize_courseware(_ensure_pdf_row(client, row)))
    return out


def migrate_courseware_to_pdf() -> dict[str, int]:
    client = _client()
    res = client.table(TABLE).select("*").execute()
    converted = 0
    skipped = 0
    for row in res.data or []:
        if _is_pdf_row(row):
            skipped += 1
            continue
        _ensure_pdf_row(client, row)
        converted += 1
    return {"converted": converted, "skipped": skipped, "total": converted + skipped}


def get_courseware_file(item_id: str) -> tuple[bytes, str, str]:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", item_id or ""):
        raise ValueError("无效的课件 id")
    client = _client()
    res = client.table(TABLE).select("*").eq("id", item_id).limit(1).execute()
    if not res.data:
        raise ValueError("课件不存在")
    row = _ensure_pdf_row(client, res.data[0])
    key = str(row.get("storage_key") or "")
    if not key:
        raise ValueError("课件不存在")
    data = _download_storage(client, key)
    filename = _pdf_filename(str(row.get("filename") or "courseware.pdf"))
    return data, filename, PDF_MIME


def upload_courseware(
    code: str,
    filename: str,
    data: bytes,
    *,
    title: str = "",
) -> dict[str, Any]:
    code = _normalize_code(code)
    if not data:
        raise ValueError("课件文件为空。")
    if len(data) > MAX_BYTES:
        raise ValueError("课件不能超过 80 MB。")
    safe_name = _safe_filename(filename)
    client = _client()
    exists = (
        client.table("knowledge_points")
        .select("code")
        .eq("code", code)
        .limit(1)
        .execute()
    )
    if not exists.data:
        raise ValueError(f"知识点 {code} 不存在，请先维护编号。")
    pdf = convert_ppt_bytes_to_pdf(data, Path(safe_name).suffix.lower())
    key = _upload_pdf(client, code, pdf)
    display = (title or "").strip() or Path(safe_name).stem
    now = datetime.now(timezone.utc).isoformat()
    row = {
        "knowledge_code": code,
        "title": display,
        "filename": _pdf_filename(safe_name),
        "storage_key": key,
        "mime_type": PDF_MIME,
        "byte_size": len(pdf),
        "sort_order": 0,
        "updated_at": now,
    }
    inserted = client.table(TABLE).insert(row).execute()
    saved = (inserted.data or [row])[0]
    return serialize_courseware(saved)


def delete_courseware(item_id: str) -> None:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", item_id or ""):
        raise ValueError("无效的课件 id")
    client = _client()
    res = client.table(TABLE).select("storage_key").eq("id", item_id).limit(1).execute()
    if not res.data:
        raise ValueError("课件不存在")
    key = res.data[0].get("storage_key")
    client.table(TABLE).delete().eq("id", item_id).execute()
    if key:
        try:
            client.storage.from_(BUCKET).remove([key])
        except Exception:
            pass
