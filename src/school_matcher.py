"""新招考公告与 162 所目标学校自动匹配模块 (v2.2 新增)。

一旦巡检抓到 162 所目标校中的最新招聘公告，自动：
1. 将状态切为 `正在招募`；
2. 更新 `batch` 与 `apply_url` 为该最新公告直达链接；
3. 返回变更学校列表，供 Google Sheets 与在线看板实时同步更新。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def _school_aliases(name: str) -> list[str]:
    aliases: list[str] = []
    # 提取括号内简称（如 "清华大学附属小学 (清华附小)" -> ["清华大学附属小学", "清华附小"]）
    m = re.search(r"[（(]([^）)]+)[）)]", name)
    base = re.sub(r"\s*[（(][^）)]+[）)]", "", name).strip()
    if len(base) >= 4:
        aliases.append(base)
    if m and len(m.group(1).strip()) >= 3 and m.group(1).strip() not in ("本部", "朝阳"):
        aliases.append(m.group(1).strip())
    # 去掉“北京市”前缀的简称（如 "北京市第一七一中学" -> "第一七一中学"）
    if base.startswith("北京市") and len(base) >= 6:
        aliases.append(base[3:])
    return aliases


def match_and_update_schools(
    schools_path: Path,
    new_events: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    if not new_events:
        return []

    schools: list[dict[str, Any]] = json.loads(schools_path.read_text(encoding="utf-8"))
    updated: list[dict[str, Any]] = []
    updated_ids: set[str] = set()

    for ev in new_events:
        title = ev.get("title", "")
        url = ev.get("url", "")
        disc_date = str(ev.get("discovered_at", ""))[:10]
        if not title or not url:
            continue

        for s in schools:
            if s["id"] in updated_ids:
                continue
            aliases = _school_aliases(s["name"])
            if any(alias in title for alias in aliases):
                new_batch = f"{title} ({disc_date}监测)"
                if s.get("apply_url") == url and s.get("status") == "正在招募":
                    continue
                s["status"] = "正在招募"
                s["recruitment_status"] = "正在招募"
                s["batch"] = new_batch
                s["batch_type"] = new_batch
                s["apply_url"] = url
                s["status_desc"] = f"🔥 {disc_date} 监测到最新招聘：{title}"
                if ev.get("is_art_priority"):
                    s["intent"] = "高意向"
                updated.append(s)
                updated_ids.add(s["id"])
                break

    if updated:
        schools_path.write_text(json.dumps(schools, ensure_ascii=False, indent=2), encoding="utf-8")
    return updated
