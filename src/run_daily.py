"""每日巡检与双端同步总入口（供 GitHub Actions 或本地 cron 调用）。"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.notify import format_report, send_webhook_if_configured
from src.scraper import load_config, run_scrape
from src.sync_sheets import sync_changed_schools

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="北京中小学舞蹈教师招聘每日工程化巡检")
    parser.add_argument("--dry-run", action="store_true", help="仅演练，不写入 Google Sheets")
    parser.add_argument("--offline", action="store_true", help="离线模式，跳过网络抓取")
    parser.add_argument("--force-rebuild", action="store_true", help="无变更时也强制重建 HTML")
    parser.add_argument("--always-notify", action="store_true", help="无新增时也发送推送")
    args = parser.parse_args()

    config_path = ROOT / "config/sources.yaml"
    schools_path = ROOT / "data/schools_162.json"
    events_path = ROOT / "data/discovered_events.json"
    html_path = ROOT / "docs/index.html"

    cfg = load_config(config_path)

    # 1. 抓取新公告
    new_events = run_scrape(config_path, events_path, offline=args.offline)
    logger.info("巡检完成：新发现 %d 条公告。", len(new_events))

    # 2. 自动归档过期岗位
    expired = transition_expired_postings(schools_path)
    logger.info("状态流转完成：自动归档 %d 所已截止学校。", len(expired))

    # 3. 仅当有变化或显式要求时，才重建前端与同步 Google Sheets
    stats = None
    if expired or args.force_rebuild:
        stats = rebuild_dashboard(schools_path, html_path)
        logger.info("前端看板已重建：%s", stats)

    if expired:
        synced = sync_changed_schools(
            spreadsheet_id=cfg["spreadsheet_id"],
            worksheet_names=cfg["worksheets"],
            changed_schools=expired,
            dry_run=args.dry_run,
        )
        logger.info("Google Sheets 同步完成：更新 %d 所学校。", synced)

    # 4. 输出与推送简报
    report = format_report(new_events, expired, stats)
    print(report)
    if new_events or expired or args.always_notify:
        send_webhook_if_configured("北京中小学教师招聘巡检简报", report)


if __name__ == "__main__":
    main()
