"""北京中小学舞蹈与艺术教师招聘巡检抓取模块。"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
import yaml
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)
BJT = timezone(timedelta(hours=8))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def load_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def url_id(url: str) -> str:
    return hashlib.sha256(url.strip().encode("utf-8")).hexdigest()[:16]


def matches_keywords(title: str, cfg: dict[str, Any]) -> tuple[bool, bool]:
    """返回 (是否命中基础招考词, 是否命中舞蹈/艺术高优词)。"""
    kw = cfg.get("keywords", {})
    if any(bad in title for bad in kw.get("exclude_any", [])):
        return False, False
    hit_base = any(k in title for k in kw.get("include_any", []))
    hit_art = any(k in title for k in kw.get("priority_art", []))
    return hit_base, hit_art


def fetch_html_links(source: dict[str, Any], timeout: int = 20) -> list[dict[str, str]]:
    """从列表页提取所有带有效标题与链接的条目。"""
    resp = requests.get(source["url"], headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or "utf-8"
    soup = BeautifulSoup(resp.text, "lxml")

    results: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for a in soup.find_all("a", href=True):
        title = " ".join(a.get_text(" ", strip=True).split())
        if len(title) < 8:
            continue
        href = urljoin(source.get("base_url", source["url"]), a["href"].strip())
        if not href.startswith("http") or href in seen_urls:
            continue
        seen_urls.add(href)
        results.append(
            {
                "id": url_id(href),
                "title": title,
                "url": href,
                "source": source["name"],
            }
        )
    return results


def run_scrape(
    config_path: Path,
    events_path: Path,
    offline: bool = False,
) -> list[dict[str, Any]]:
    """执行一次全源巡检，返回本次新增的去重条目列表。"""
    cfg = load_config(config_path)
    if events_path.exists():
        store = json.loads(events_path.read_text(encoding="utf-8"))
    else:
        store = {"last_run": None, "items": []}

    existing_ids = {item["id"] for item in store.get("items", [])}
    now_str = datetime.now(BJT).strftime("%Y-%m-%d %H:%M")
    new_items: list[dict[str, Any]] = []

    if not offline:
        for src in cfg.get("sources", []):
            try:
                links = fetch_html_links(src)
            except Exception as exc:
                logger.warning("抓取失败 [%s]: %s", src["name"], exc)
                continue

            for item in links:
                if item["id"] in existing_ids:
                    continue
                hit_base, hit_art = matches_keywords(item["title"], cfg)
                if not hit_base:
                    continue
                record = {
                    **item,
                    "is_art_priority": hit_art,
                    "discovered_at": now_str,
                }
                existing_ids.add(item["id"])
                new_items.append(record)

    if new_items:
        store["items"] = new_items + store.get("items", [])
    store["last_run"] = now_str
    events_path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    return new_items
