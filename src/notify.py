"""可选推送通知模块：支持飞书 / 钉钉 / Server酱 Webhook（有新增或状态流转时才打扰）。"""

from __future__ import annotations

import logging
import os
from typing import Any

import requests

logger = logging.getLogger(__name__)


def format_report(
    new_events: list[dict[str, Any]],
    expired_schools: list[dict[str, Any]],
    stats: dict[str, int] | None,
) -> str:
    lines = ["【北京中小学舞蹈与艺术教师招聘 · 自动巡检简报】"]
    if new_events:
        lines.append(f"\n🆕 本次新发现 {len(new_events)} 条招考公告：")
        for ev in new_events[:15]:
            tag = "🎯[艺术高优]" if ev.get("is_art_priority") else "📌[综合]"
            lines.append(f"- {tag} {ev['title']} ({ev['source']})\n  {ev['url']}")
    else:
        lines.append("\n✅ 本次巡检未发现新的招考公告。")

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
    """按环境变量自动选择 Webhook 发送通知；未配置时仅打印日志。"""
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
