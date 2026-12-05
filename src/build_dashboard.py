"""根据 data/schools_162.json 重建 docs/index.html（可直接托管到 GitHub Pages）。"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

BJT = timezone(timedelta(hours=8))


def rebuild_dashboard(
    schools_path: Path,
    html_path: Path,
    timestamp: str | None = None,
) -> dict[str, int]:
    schools = json.loads(schools_path.read_text(encoding="utf-8"))
    html = html_path.read_text(encoding="utf-8")

    counts = Counter(s.get("status", "") for s in schools)
    n_recruiting = counts.get("正在招募", 0)
    n_upcoming = counts.get("即将启动", 0)
    n_historical = counts.get("历史招考", 0)

    # 1. 替换内嵌 schoolsData
    new_json_str = json.dumps(schools, ensure_ascii=False, indent=2)
    pattern = r"const schoolsData = \[.*?\];"
    if not re.search(pattern, html, flags=re.DOTALL):
        raise ValueError("未在 index.html 中找到 `const schoolsData = [...];` 锚点")
    html = re.sub(
        pattern,
        lambda _: f"const schoolsData = {new_json_str};",
        html,
        count=1,
        flags=re.DOTALL,
    )

    # 2. 更新下拉筛选数量
    html = re.sub(
        r"🔥 正在招募 / 网申中 \(\d+\)",
        f"🔥 正在招募 / 网申中 ({n_recruiting})",
        html,
    )
    html = re.sub(
        r"📅 即将启动 / 预告中 \(\d+\)",
        f"📅 即将启动 / 预告中 ({n_upcoming})",
        html,
    )
    html = re.sub(
        r"⏳ 历史招考 / 常规批 \(\d+\)",
        f"⏳ 历史招考 / 常规批 ({n_historical})",
        html,
    )

    # 3. 更新同步时间戳 (YYYY-MM-DD HH:mm)
    ts = timestamp or datetime.now(BJT).strftime("%Y-%m-%d %H:%M")
    html = re.sub(
        r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} 定时巡检同步 \(.*?\)",
        f"{ts} 定时巡检同步 (GitHub Actions)",
        html,
    )

    html_path.write_text(html, encoding="utf-8")
    return {
        "total": len(schools),
        "recruiting": n_recruiting,
        "upcoming": n_upcoming,
        "historical": n_historical,
    }
