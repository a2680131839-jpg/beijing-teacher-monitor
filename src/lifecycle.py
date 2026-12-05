"""招考状态生命周期管理：自动将已过截止日的岗位流转为历史招考。"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from typing import Any

BJT = timezone(timedelta(hours=8))


def extract_deadline(school: dict[str, Any]) -> date | None:
    explicit = school.get("deadline")
    if explicit:
        try:
            return date.fromisoformat(str(explicit)[:10])
        except ValueError:
            pass
    return None


def transition_expired_postings(
    schools_path: Path,
    today: date | None = None,
) -> list[dict[str, Any]]:
    today = today or datetime.now(BJT).date()
    schools: list[dict[str, Any]] = json.loads(schools_path.read_text(encoding="utf-8"))
    changed: list[dict[str, Any]] = []

    for s in schools:
        if s.get("status") != "正在招募":
            continue
        dl = extract_deadline(s)
        if dl and dl < today:
            s["status"] = "历史招考"
            s["recruitment_status"] = "历史招考"
            s["status_desc"] = f"⏳ 网申已于 {dl.isoformat()} 截止，自动归档为历史招考"
            changed.append(s)

    if changed:
        schools_path.write_text(
            json.dumps(schools, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    return changed
