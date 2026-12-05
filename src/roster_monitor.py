"""拟聘用人员公示表解析与背景结构化提取模块 (v2.2 精准去重 + 真实日期版)。"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)
BJT = timezone(timedelta(hours=8))

NON_K12_BLOCKLIST = (
    "幼儿园",
    "主治医师",
    "卫生所",
    "校医",
    "护士",
    "后勤",
    "基建",
    "保安",
    "保洁",
    "会计",
    "出纳",
    "驾驶员",
)

DATE_PATTERNS = (
    re.compile(r"(?:发布日期|发布时间|日期|公示时间)[：:\s]*(202\d)[-/年.](\d{1,2})[-/月.](\d{1,2})"),
    re.compile(r"(202\d)年(\d{1,2})月(\d{1,2})日"),
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
}


def normalize_school(school: str) -> str:
    """去除学段括号后缀用于严格去重，例如 `北京第一实验中学 (中学部)` -> `北京第一实验中学`。"""
    return re.sub(r"\s*[（(][^）)]+[）)]", "", (school or "")).strip()


def is_valid_k12_teacher(row_text: str) -> bool:
    return not any(bad in row_text for bad in NON_K12_BLOCKLIST)


def extract_publish_date(html_text: str, fallback_date: str) -> str:
    """优先从公告正文提取真实发布日期，避免用抓取当天日期冒充录用日期。"""
    for pat in DATE_PATTERNS:
        m = pat.search(html_text)
        if m:
            y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
            return f"{y:04d}-{mo:02d}-{d:02d}"
    return fallback_date


def parse_inline_roster_html(html: str, source_url: str, fallback_date: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    real_date = extract_publish_date(soup.get_text(" ", strip=True), fallback_date)
    extracted: list[dict[str, str]] = []

    for table in soup.find_all("table"):
        rows = table.find_all("tr")
        if len(rows) < 2:
            continue
        headers = [c.get_text(" ", strip=True) for c in rows[0].find_all(["th", "td"])]
        if "姓名" not in "|".join(headers):
            continue

        def find_col(*names: str) -> int | None:
            for idx, h in enumerate(headers):
                if any(n in h for n in names):
                    return idx
            return None

        c_name = find_col("姓名")
        c_school = find_col("接收单位", "聘用单位", "录用单位", "单位", "部门")
        c_role = find_col("岗位", "学科", "职位")
        c_degree = find_col("最高学历", "学历")
        c_uni = find_col("毕业院校", "院校", "毕业学校")
        c_hukou = find_col("生源", "户籍", "户口")
        if c_name is None:
            continue

        for tr in rows[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) <= c_name:
                continue
            row_joined = " ".join(cells)
            if not is_valid_k12_teacher(row_joined):
                continue
            name = cells[c_name]
            if not name or len(name) > 12:
                continue
            school = cells[c_school] if c_school is not None and c_school < len(cells) else "北京市属公办校"
            extracted.append(
                {
                    "name": name,
                    "school": school,
                    "role": cells[c_role] if c_role is not None and c_role < len(cells) else "专任教师 (在编)",
                    "degree": cells[c_degree] if c_degree is not None and c_degree < len(cells) else "硕士研究生",
                    "university": cells[c_uni] if c_uni is not None and c_uni < len(cells) else "详见官方公示",
                    "hukou": cells[c_hukou] if c_hukou is not None and c_hukou < len(cells) else "公办在编 (详见公示)",
                    "date": real_date,
                    "source_url": source_url,
                }
            )
    return extracted


def process_roster_notices(
    roster_notices: list[dict[str, Any]],
    roster_path: Path,
    offline: bool = False,
) -> list[dict[str, str]]:
    if roster_path.exists():
        store = json.loads(roster_path.read_text(encoding="utf-8"))
    else:
        store = {"last_updated": None, "records": []}

    existing_keys = {(r["name"].strip(), normalize_school(r["school"])) for r in store.get("records", [])}
    today_str = datetime.now(BJT).strftime("%Y-%m-%d")
    newly_added: list[dict[str, str]] = []

    if not offline:
        for notice in roster_notices:
            try:
                resp = requests.get(notice["url"], headers=HEADERS, timeout=20)
                resp.raise_for_status()
                resp.encoding = resp.apparent_encoding or "utf-8"
                parsed = parse_inline_roster_html(resp.text, notice["url"], today_str)
            except Exception as exc:
                logger.warning("拟聘公示解析失败 [%s]: %s", notice["url"], exc)
                continue

            for rec in parsed:
                key = (rec["name"].strip(), normalize_school(rec["school"]))
                if key in existing_keys:
                    continue
                existing_keys.add(key)
                newly_added.append(rec)

    if newly_added:
        store["records"].extend(newly_added)
    store["last_updated"] = datetime.now(BJT).strftime("%Y-%m-%d %H:%M")
    roster_path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    return newly_added
