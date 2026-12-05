"""每日巡检与双端同步总入口 v2.0（覆盖招考公告 + 拟聘录用人员背景 + 过期归档）。"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.notify import format_report, send_webhook_if_configured
from src.roster_monitor import process_roster_notices
from src.scraper import load_config, run_scrape
from src.sync_sheets import sync_changed_schools

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="北京中小学舞蹈教师招聘与录用背景每日工程化巡检 v2.0")
    parser.add_argument("--dry-run", action="store_true", help="仅演练，不写入 Google Sheets")
    parser.add_argument("--offline", action="store_true", help="离线模式，跳过网络抓取")
    parser.add_argument("--force-rebuild", action="store_true", help="无变更时也强制重建 HTML")
    parser.add_argument("--always-notify", action="store_true", help="无新增时也发送推送")
    args = parser.parse_args()

    config_path = ROOT / "config/sources.yaml"
    schools_path = ROOT / "data/schools_162.json"
    events_path = ROOT / "data/discovered_events.json"
    roster_path = ROOT / "data/hired_roster.json"
    html_path = ROOT / "docs/index.html"

    cfg = load_config(config_path)

    # 1. 全源抓取招考公告 + 拟聘公示
    new_events, new_rosters = run_scrape(config_path, events_path, offline=args.offline)
    logger.info("巡检完成：新招考公告 %d 条，新拟聘公示 %d 条。", len(new_events), len(new_rosters))

    # 2. 解析拟聘公示中的真实录用人员及学历院校背景
    new_hires = process_roster_notices(new_rosters, roster_path, offline=args.offline)
    logger.info("拟聘名册提取完成：净新增 %d 名真实录用人员。", len(new_hires))

    # 3. 自动归档过期岗位
    expired = transition_expired_postings(schools_path)
    logger.info("状态流转完成：自动归档 %d 所已截止学校。", len(expired))

    # 4. 仅当有变化或显式要求时，才重建前端与同步 Google Sheets
    stats = None
    if expired or args.force_rebuild:
        stats = rebuild_dashboard(schools_path, html_path)
        logger.info("前端看板已重建：%s", stats)

    if expired or new_hires:
        sync_res = sync_changed_schools(
            spreadsheet_id=cfg["spreadsheet_id"],
            worksheet_names=cfg["worksheets"],
            changed_schools=expired,
            new_hires=new_hires,
            dry_run=args.dry_run,
        )
        logger.info("Google Sheets 同步完成：%s", sync_res)

    # 5. 输出与推送简报
    report = format_report(new_events, new_rosters, new_hires, expired, stats)
    print(report)
    if new_events or new_rosters or new_hires or expired or args.always_notify:
        send_webhook_if_configured("北京中小学教师招聘与录用巡检简报", report)


if __name__ == "__main__":
    main()
