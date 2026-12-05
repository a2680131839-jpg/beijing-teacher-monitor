"""每日巡检与双端实时同步总入口 v2.2（精准过滤 + 实时学校匹配 + 录用名册去重）。"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.notify import format_report, send_webhook_if_configured
from src.roster_monitor import process_roster_notices
from src.school_matcher import match_and_update_schools
from src.scraper import load_config, run_scrape
from src.sync_sheets import sync_changed_schools

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description="北京中小学舞蹈教师招聘与录用背景实时巡检 v2.2")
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

    # 1. 精准抓取真实公告与拟聘公示
    new_events, new_rosters = run_scrape(config_path, events_path, offline=args.offline)
    logger.info("巡检完成：新招考公告 %d 条，新拟聘公示 %d 条。", len(new_events), len(new_rosters))

    # 2. 自动匹配 162 所目标校并实时更新招募状态与网申入口
    matched_schools = match_and_update_schools(schools_path, new_events)
    logger.info("学校匹配完成：实时更新 %d 所目标校在招状态。", len(matched_schools))

    # 3. 自动解析拟聘公示中的真实中小学录用人员及学历院校背景（严格去重+真实日期）
    new_hires = process_roster_notices(new_rosters, roster_path, offline=args.offline)
    logger.info("拟聘名册提取完成：净新增 %d 名中小学真实录用人员。", len(new_hires))

    # 4. 自动归档过期岗位
    expired = transition_expired_postings(schools_path)
    logger.info("状态流转完成：自动归档 %d 所已截止学校。", len(expired))

    all_changed_schools = {s["id"]: s for s in (matched_schools + expired)}
    changed_list = list(all_changed_schools.values())

    # 5. 实时重建前端与同步 Google Sheets
    stats = None
    if changed_list or args.force_rebuild:
        stats = rebuild_dashboard(schools_path, html_path)
        logger.info("前端看板已重建：%s", stats)

    if changed_list or new_hires:
        sync_res = sync_changed_schools(
            spreadsheet_id=cfg["spreadsheet_id"],
            worksheet_names=cfg["worksheets"],
            changed_schools=changed_list,
            new_hires=new_hires,
            dry_run=args.dry_run,
        )
        logger.info("Google Sheets 实时同步完成：%s", sync_res)

    report = format_report(new_events, new_rosters, new_hires, expired, stats)
    print(report)
    if new_events or new_rosters or new_hires or changed_list or args.always_notify:
        send_webhook_if_configured("北京中小学教师招聘与录用巡检简报", report)


if __name__ == "__main__":
    main()
