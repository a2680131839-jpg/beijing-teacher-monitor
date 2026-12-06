"""v2.2 精准过滤、学校实时匹配、拟聘日期提取与去重自动化测试。"""

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.roster_monitor import normalize_school, parse_inline_roster_html
from src.school_matcher import match_and_update_schools
from src.scraper import is_real_article_url
from src.sync_sheets import build_roster_row, build_row_updates, make_hyperlink

ROOT = Path(__file__).resolve().parent.parent


class TestPipelineV22(unittest.TestCase):
    def test_url_filter_blocks_nav_junk(self):
        self.assertFalse(is_real_article_url("https://www.gaoxiaojob.com/hotword/123", "中小学普通教师岗"))
        self.assertTrue(
            is_real_article_url(
                "https://www.gaoxiaojob.com/announcement/detail/450681.html",
                "北京市建华实验亦庄学校2027年教师招聘信息",
            )
        )

        self.assertTrue(
            is_real_article_url(
                "https://m.bjbys.net.cn/c/2026-11-04/313742.shtml",
                "北京市东城区教育委员会所属事业单位2026年第三批公开招聘公告",
            )
        )
        self.assertTrue(
            is_real_article_url(
                "https://jy.bsu.edu.cn/front/showContent.jspa?channelId=695&contentId=104838",
                "北京体育大学2026年秋季教育专场校园双选会邀请函",
            )
        )

    def test_roster_extracts_real_date_and_filters_kindergarten(self):
        sample_html = """
        <p>发布日期：2026-06-23 08:41:45</p>
        <table>
          <tr><th>接收单位</th><th>应聘岗位</th><th>姓名</th><th>最高学历</th><th>毕业院校</th></tr>
          <tr><td>后勤基建处卫生所</td><td>内科主治医师岗</td><td>孟晶晶</td><td>硕士研究生</td><td>哈尔滨医科大学</td></tr>
          <tr><td>北京第一实验学校幼儿园</td><td>幼师</td><td>刘雨桐</td><td>大学本科</td><td>首都师范大学</td></tr>
          <tr><td>北京第一实验中学</td><td>舞蹈专任教师</td><td>张傲生</td><td>硕士研究生</td><td>北京舞蹈学院</td></tr>
        </table>
        """
        parsed = parse_inline_roster_html(sample_html, "https://www.bnds.cn/2026/notice_0623/756.html", "2026-12-06")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["name"], "张傲生")
        self.assertEqual(parsed[0]["date"], "2026-06-23")
        self.assertEqual(normalize_school("北京第一实验中学 (中学部)"), "北京第一实验中学")

    def test_school_matcher_updates_live_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            schools_copy = Path(tmp) / "schools.json"
            shutil.copy2(ROOT / "data/schools_162.json", schools_copy)
            events = [
                {
                    "title": "北京中学2027年春季公开招聘艺术舞蹈教师公告",
                    "url": "https://www.gaoxiaojob.com/announcement/detail/999999.html",
                    "is_art_priority": True,
                    "discovered_at": "2026-12-06 09:00",
                }
            ]
            updated = match_and_update_schools(schools_copy, events)
            self.assertEqual(len(updated), 1)
            self.assertEqual(updated[0]["id"], "CY-01")
            self.assertEqual(updated[0]["apply_url"], "https://www.gaoxiaojob.com/announcement/detail/999999.html")

    def test_master_schema_and_formulas(self):
        schools = json.loads((ROOT / "data/schools_162.json").read_text(encoding="utf-8"))
        self.assertEqual(len(schools), 162)
        self.assertEqual(
            make_hyperlink("https://www.cnuhs.cn", "🌐 官网直达"),
            '=HYPERLINK("https://www.cnuhs.cn", "🌐 官网直达")',
        )
        updates = build_row_updates(schools[0])
        self.assertIn("H2", updates["live_postings"])
        roster = json.loads((ROOT / "data/hired_roster.json").read_text(encoding="utf-8"))
        self.assertEqual(len(build_roster_row(roster["records"][0])), 8)

    def test_lifecycle_and_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            schools_copy = tmp_dir / "schools.json"
            html_copy = tmp_dir / "index.html"
            shutil.copy2(ROOT / "data/schools_162.json", schools_copy)
            shutil.copy2(ROOT / "docs/index.html", html_copy)
            data = json.loads(schools_copy.read_text(encoding="utf-8"))
            target = next(s for s in data if s["status"] == "正在招募")
            target["deadline"] = "2026-01-01"
            schools_copy.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(len(transition_expired_postings(schools_copy, today=date(2026, 12, 5))), 1)
            stats = rebuild_dashboard(schools_copy, html_copy, timestamp="2026-12-05 09:00")
            self.assertEqual(stats["total"], 162)


if __name__ == "__main__":
    unittest.main()
