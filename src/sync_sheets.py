"""通过 Google Sheets API (gspread) 精确同步学校动态与拟聘名册，带远程去重与零样式破坏 (v2.2)。"""

from __future__ import annotations

import json
import os
import re
from typing import Any


def make_hyperlink(url: str, label: str) -> str:
    clean_url = (url or "").strip().replace('"', '""')
    clean_label = (label or "").strip().replace('"', '""')
    if not clean_url:
        return ""
    return f'=HYPERLINK("{clean_url}", "{clean_label}")'


def _norm_school(school: str) -> str:
    return re.sub(r"\s*[（(][^）)]+[）)]", "", (school or "")).strip()


def build_row_updates(school: dict[str, Any]) -> dict[str, dict[str, str]]:
    row = int(school["seq_num"]) + 1
    official_formula = make_hyperlink(school.get("official_url", ""), "🌐 官网直达")
    apply_label = "🔗 申报入口(已截止)" if school.get("status") == "历史招考" else "🔗 申报入口"
    apply_formula = make_hyperlink(school.get("apply_url", ""), apply_label)

    return {
        "live_postings": {
            f"F{row}": school.get("quota_hukou") or school.get("quota", ""),
            f"G{row}": school.get("batch_type") or school.get("batch", ""),
            f"H{row}": official_formula,
            f"I{row}": apply_formula,
            f"L{row}": school.get("intent", ""),
            f"M{row}": school.get("status", ""),
        },
        "overview": {
            f"H{row}": school.get("batch_type") or school.get("batch", ""),
            f"J{row}": official_formula,
            f"K{row}": apply_formula,
        },
    }


def build_roster_row(record: dict[str, str]) -> list[str]:
    return [
        record["name"],
        record["school"],
        record["role"],
        record["degree"],
        record["university"],
        record["hukou"],
        record["date"],
        make_hyperlink(record["source_url"], "🔗 官方真实公示"),
    ]


def _find_worksheet(sh, target_name: str, fallback_keyword: str):
    for ws in sh.worksheets():
        if ws.title == target_name or ws.title.startswith(target_name) or fallback_keyword in ws.title:
            return ws
    raise RuntimeError(f"未找到工作表: {target_name}")


def _open_spreadsheet(spreadsheet_id: str):
    creds_raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not creds_raw:
        return None
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.file",
    ]
    creds = Credentials.from_service_account_info(json.loads(creds_raw), scopes=scopes)
    return gspread.authorize(creds).open_by_key(spreadsheet_id)


def sync_changed_schools(
    spreadsheet_id: str,
    worksheet_names: dict[str, str],
    changed_schools: list[dict[str, Any]],
    new_hires: list[dict[str, str]] | None = None,
    dry_run: bool = False,
) -> dict[str, int]:
    new_hires = new_hires or []
    if not changed_schools and not new_hires:
        return {"schools_updated": 0, "hires_appended": 0}

    live_batch: list[dict[str, Any]] = []
    overview_batch: list[dict[str, Any]] = []
    for school in changed_schools:
        updates = build_row_updates(school)
        for cell, val in updates["live_postings"].items():
            live_batch.append({"range": cell, "values": [[val]]})
        for cell, val in updates["overview"].items():
            overview_batch.append({"range": cell, "values": [[val]]})

    if dry_run:
        return {"schools_updated": len(changed_schools), "hires_appended": len(new_hires)}

    sh = _open_spreadsheet(spreadsheet_id)
    if sh is None:
        print("[SKIP] 未配置 GOOGLE_SERVICE_ACCOUNT_JSON，跳过 Google Sheets 同步。")
        return {"schools_updated": 0, "hires_appended": 0}

    if changed_schools:
        _find_worksheet(sh, worksheet_names["live_postings"], "实时招聘动态").batch_update(
            live_batch, value_input_option="USER_ENTERED"
        )
        _find_worksheet(sh, worksheet_names["overview"], "全市全域中小学招考总览").batch_update(
            overview_batch, value_input_option="USER_ENTERED"
        )

    appended_count = 0
    if new_hires:
        ws_roster = _find_worksheet(sh, worksheet_names["hired_roster"], "近两年录用人员背景")
        existing_vals = ws_roster.get("A28:B500")
        remote_keys = {
            (r[0].strip(), _norm_school(r[1]))
            for r in existing_vals
            if len(r) >= 2 and r[0].strip()
        }
        dedup_rows = []
        for rec in new_hires:
            key = (rec["name"].strip(), _norm_school(rec["school"]))
            if key not in remote_keys:
                remote_keys.add(key)
                dedup_rows.append(build_roster_row(rec))
        if dedup_rows:
            ws_roster.append_rows(dedup_rows, value_input_option="USER_ENTERED", table_range="A28:H500")
            appended_count = len(dedup_rows)

    return {"schools_updated": len(changed_schools), "hires_appended": appended_count}
