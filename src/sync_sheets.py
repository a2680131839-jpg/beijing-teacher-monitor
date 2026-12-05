"""通过 Google Sheets API (gspread) 精确同步变更行与拟聘名册，零样式破坏 (v2.0)。"""

from __future__ import annotations

import json
import os
from typing import Any


def make_hyperlink(url: str, label: str) -> str:
    clean_url = (url or "").strip().replace('"', '""')
    clean_label = (label or "").strip().replace('"', '""')
    if not clean_url:
        return ""
    return f'=HYPERLINK("{clean_url}", "{clean_label}")'


def build_row_updates(school: dict[str, Any]) -> dict[str, dict[str, str]]:
    """
    严格对齐当前 Google Sheets 实际列结构：
    - 实时招聘动态与岗位要求库: F=编制, G=批次, H=官网, I=网申, L=意向, M=状态
    - 全市全域中小学招考总览: H=招聘归属批次, J=官网, K=申报系统
    """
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
    """生成与 `📊 近两年录用人员背景与大数据透视` A28:H50 完全一致的 8 列行。"""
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


def _open_spreadsheet(spreadsheet_id: str):
    creds_raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not creds_raw:
        raise RuntimeError("未配置环境变量 GOOGLE_SERVICE_ACCOUNT_JSON，跳过 Google Sheets 同步。")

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

    roster_rows = [build_roster_row(r) for r in new_hires]

    if dry_run:
        print(
            f"[DRY-RUN] 计划更新 {len(changed_schools)} 所学校，"
            f"追加 {len(roster_rows)} 条拟聘人员背景记录。"
        )
        return {"schools_updated": len(changed_schools), "hires_appended": len(roster_rows)}

    sh = _open_spreadsheet(spreadsheet_id)
    if changed_schools:
        sh.worksheet(worksheet_names["live_postings"]).batch_update(
            live_batch, value_input_option="USER_ENTERED"
        )
        sh.worksheet(worksheet_names["overview"]).batch_update(
            overview_batch, value_input_option="USER_ENTERED"
        )

    if roster_rows:
        ws_roster = sh.worksheet(worksheet_names["hired_roster"])
        ws_roster.append_rows(roster_rows, value_input_option="USER_ENTERED", table_range="A28:H50")

    return {"schools_updated": len(changed_schools), "hires_appended": len(roster_rows)}
