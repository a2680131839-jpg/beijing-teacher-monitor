"""核心数据校验、公式生成与前端重建自动化测试。"""

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.build_dashboard import rebuild_dashboard
from src.lifecycle import transition_expired_postings
from src.sync_sheets import build_row_updates, make_hyperlink

ROOT = Path(__file__).resolve().parent.parent


class TestPipeline(unittest.TestCase):
    def test_master_data_schema(self):
        schools = json.loads((ROOT / "data/schools_162.json").read_text(encoding="utf-8"))
        self.assertEqual(len(schools), 162)
        required = {"id", "seq_num", "name", "district", "status", "official_url", "apply_url"}
        for s in schools:
            self.assertTrue(required.issubset(s.keys()), f"缺少字段: {s.get('id')}")

    def test_hyperlink_formula_format(self):
        f = make_hyperlink("https://www.cnuhs.cn", "🌐 官网直达")
        self.assertEqual(f, '=HYPERLINK("https://www.cnuhs.cn", "🌐 官网直达")')

    def test_row_updates_preserve_structure(self):
        schools = json.loads((ROOT / "data/schools_162.json").read_text(encoding="utf-8"))
        updates = build_row_updates(schools[0])
        self.assertIn("H2", updates["live_postings"])
        self.assertTrue(updates["live_postings"]["H2"].startswith("=HYPERLINK("))
        self.assertIn("K2", updates["overview"])

    def test_lifecycle_and_dashboard_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            schools_copy = tmp_dir / "schools.json"
            html_copy = tmp_dir / "index.html"
            shutil.copy2(ROOT / "data/schools_162.json", schools_copy)
            shutil.copy2(ROOT / "docs/index.html", html_copy)

            # 给第 1 所“正在招募”的学校写入一个过期日期验证自动流转
            data = json.loads(schools_copy.read_text(encoding="utf-8"))
            target = next(s for s in data if s["status"] == "正在招募")
            target["deadline"] = "2026-01-01"
            schools_copy.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

            changed = transition_expired_postings(schools_copy, today=date(2026, 12, 5))
            self.assertEqual(len(changed), 1)
            self.assertEqual(changed[0]["status"], "历史招考")

            stats = rebuild_dashboard(schools_copy, html_copy, timestamp="2026-12-05 09:00")
            self.assertEqual(stats["total"], 162)
            self.assertEqual(stats["recruiting"], 59)
            self.assertEqual(stats["historical"], 46)
            rebuilt_html = html_copy.read_text(encoding="utf-8")
            self.assertIn("2026-12-05 09:00 定时巡检同步 (GitHub Actions)", rebuilt_html)
            self.assertIn("🔥 正在招募 / 网申中 (59)", rebuilt_html)


if __name__ == "__main__":
    unittest.main()
