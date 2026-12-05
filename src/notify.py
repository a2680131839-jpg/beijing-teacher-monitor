"""可选推送通知模块：支持飞书 / Server酱 Webhook（有新增或录用公示时才打扰）。"""

from __future__ import annotations

import logging
import os
from typing import Any

import requests

logger = logging.getLogger(__name__)


def format_report(
    new_events: list[dict[str, Any]],
    new_rosters: list[dict[str, Any]],
    new_hires: list[dict[str, str]],
    expired_schools: list[dict[str, Any]],
    stats: dict[str, int] | None,
) -> str:
    lines = ["【北京中小学舞蹈与艺术教师招聘 · 自动巡检简报 v2.0】"]
    if new_events:
        lines.append(f"\n🆕 新发现 {len(new_events)} 条招考公告：")
        for ev in new_events[:15]:
            tag = "🎯[艺术高优]" if ev.get("is_art_priority") else "📌[综合]"
            lines.append(f"- {tag} {ev['title']} ({ev['source']})\n  {ev['url']}")
    else:
        lines.append("\n✅ 本次巡检未发现新的招考公告。")

    if new_rosters:
        lines.append(f"\n📋 新发现 {len(new_rosters)} 条拟聘/落户公示：")
        for r in new_rosters[:10]:
            lines.append(f"- {r['title']} ({r['source']})\n  {r['url']}")

    if new_hires:
        lines.append(f"\n🎓 新提取入库 {len(new_hires)} 名真实录用人员背景：")
        for h in new_hires[:10]:
            lines.append(f"- {h['name']} | {h['school']} | {h['degree']} | {h['university']}")

    if expired_schools:
        lines.append(f"\n⏳ 自动归档已截止岗位 {len(expired_schools)} 所：")
        for s in expired_schools:
            lines.append(f"- {s['id']} {s['name']} -> 历史招考")

    if stats:
        lines.append(
            f"\n📊 看板最新统计：总计 {stats['total']} 所 ｜ 正在招募 {stats['recruiting']} ｜ "
            f"即将启动 {stats['upcoming']} ｜ 历史招考 {stats['historical']}"
        )
    return "\n".join(lines)


def send_webhook_if_configured(title: str, body: str) -> bool:
    feishu_url = os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    if feishu_url:
        resp = requests.post(
            feishu_url,
            json={"msg_type": "text", "content": {"text": f"{title}\n\n{body}"}},
            timeout=15,
        )
        resp.raise_for_status()
        return True

    sc_key = os.environ.get("SERVERCHAN_SENDKEY", "").strip()
    if sc_key:
        resp = requests.post(
            f"https://sctapi.ftqq.com/{sc_key}.send",
            data={"title": title, "desp": body},
            timeout=15,
        )
        resp.raise_for_status()
        return True

    logger.info("未配置推送 Webhook，简报已输出至运行日志。")
    return False
