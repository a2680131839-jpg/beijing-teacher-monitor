"""通过 Google Sheets API (gspread) 精确同步变更行，零样式破坏。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def make_hyperlink(url: str, label: str) -> str:
    """严格生成规范的 Google Sheets =HYPERLINK(url, "文本") 公式，禁止裸 URL。"""
    clean_url = (url or "").strip().replace('"', '""')
    clean_label = (label or "").strip().replace('"', '""')
    if not clean_url:
        return ""
    return f'=HYPERLINK("{clean_url}", "{clean_label}")'


def build_row_updates(school: dict[str, Any]) -> dict[str, dict[str, str]]:
    """
    根据学校对象生成两张主表的单元格增量更新映射（保留原行斑马纹、边框与字体）。
    - Row = seq_num + 1（第 1 行为表头）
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
            f"G{row}": school.get("batch_type") or school.get("batch", ""),
            f"I{row}": school.get("status", ""),
            f"J{row}": official_formula,
            f"K{row}": apply_formula,
        },
    }


def sync_changed_schools(
    spreadsheet_id: str,
    worksheet_names: dict[str, str],
    changed_schools: list[dict[str, Any]],
    dry_run: bool = False,
) -> int:
    """仅向 Google Sheets 批量写入发生变化的单元格，避免全表覆盖破坏格式。"""
    if not changed_schools:
        return 0

    live_batch: list[dict[str, Any]] = []
    overview_batch: list[dict[str, Any]] = []

    for school in changed_schools:
        updates = build_row_updates(school)
        for cell, val in updates["live_postings"].items():
            live_batch.append({"range": cell, "values": [[val]]})
        for cell, val in updates["overview"].items():
            overview_batch.append({"range": cell, "values": [[val]]})

    if dry_run:
        print(f"[DRY-RUN] 计划更新 {len(changed_schools)} 所学校，共 {len(live_batch) + len(overview_batch)} 个单元格。")
        return len(changed_schools)

    creds_raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not creds_raw:
        raise RuntimeError("未配置环境变量 GOOGLE_SERVICE_ACCOUNT_JSON，跳过 Google Sheets 同步。")

    import gspread
    from google.oauth2.service_account import Credentials

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive.file",
    ]
    creds_dict = json.loads(creds_raw)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    gc = gspread.authorize(creds)
    sh = gc.open_by_key(spreadsheet_id)

    ws_live = sh.worksheet(worksheet_names["live_postings"])
    ws_overview = sh.worksheet(worksheet_names["overview"])

    ws_live.batch_update(live_batch, value_input_option="USER_ENTERED")
    ws_overview.batch_update(overview_batch, value_input_option="USER_ENTERED")
    return len(changed_schools)
