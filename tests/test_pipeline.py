"""核心数据校验、拟聘公示解析过滤、公式生成与前端重建自动化测试 (v2.0)。"""

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.roster_monitor import parse_inline_roster_html
from src.sync_sheets import build_roster_row, build_row_updates, make_hyperlink

ROOT = Path(__file__).resolve().parent.parent


class TestPipelineV2(unittest.TestCase):
    def test_master_data_schema(self):
        schools = json.loads((ROOT / "data/schools_162.json").read_text(encoding="utf-8"))
        self.assertEqual(len(schools), 162)
        required = {"id", "seq_num", "name", "district", "status", "official_url", "apply_url"}
        for s in schools:
            self.assertTrue(required.issubset(s.keys()), f"缺少字段: {s.get('id')}")

    def test_hired_roster_schema(self):
        roster = json.loads((ROOT / "data/hired_roster.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(roster["records"]), 15)
        row = build_roster_row(roster["records"][0])
        self.assertEqual(len(row), 8)
        self.assertTrue(row[7].startswith("=HYPERLINK("))

    def test_roster_html_parser_filters_non_teachers(self):
        sample_html = """
        <table>
          <tr><th>接收单位</th><th>应聘岗位</th><th>姓名</th><th>最高学历</th><th>毕业院校</th></tr>
          <tr><td>后勤基建处卫生所</td><td>内科主治医师岗</td><td>孟晶晶</td><td>硕士研究生</td><td>哈尔滨医科大学</td></tr>
          <tr><td>北京第一实验中学</td><td>舞蹈专任教师</td><td>张傲生</td><td>硕士研究生</td><td>北京舞蹈学院</td></tr>
        </table>
        """
        parsed = parse_inline_roster_html(sample_html, "http://www.bnds.cn/2026/notice_0623/756.html", "2026-06-23")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["name"], "张傲生")
        self.assertEqual(parsed[0]["university"], "北京舞蹈学院")

    def test_hyperlink_and_row_updates(self):
        schools = json.loads((ROOT / "data/schools_162.json").read_text(encoding="utf-8"))
        updates = build_row_updates(schools[0])
        self.assertIn("H2", updates["live_postings"])
        self.assertIn("H2", updates["overview"])
        self.assertEqual(
            make_hyperlink("https://www.cnuhs.cn", "🌐 官网直达"),
            '=HYPERLINK("https://www.cnuhs.cn", "🌐 官网直达")',
        )

    def test_lifecycle_and_dashboard_rebuild(self):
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

            changed = transition_expired_postings(schools_copy, today=date(2026, 12, 5))
            self.assertEqual(len(changed), 1)
            stats = rebuild_dashboard(schools_copy, html_copy, timestamp="2026-12-05 09:00")
            self.assertEqual(stats["total"], 162)
            self.assertIn("2026-12-05 09:00 定时巡检同步 (GitHub Actions v2.0)", html_copy.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
