# 北京中小学舞蹈与艺术教师招聘自动巡检系统（工程化版）

本项目将原有的聊天定时任务彻底重构为独立的 **Python + GitHub Actions** 自动化流水线，实现：
- **每天北京时间 09:00 自动联网巡检**北京市人社局、北京市教委及高校人才网北京中小学专区；
- **无变更不打扰、有变更才同步**：仅在出现新公告或岗位过期归档时才触发 Google Sheets 写入、前端重建与通知推送；
- **零样式破坏写入 Google Sheets**：通过官方 API 精准按单元格 `batch_update`，严格保留原表 15 列结构、`=HYPERLINK()` 公式、斑马纹和边框；
- **GitHub Pages 永久在线看板**：自动更新 `docs/index.html`，无需再反复下载离线 HTML/ZIP。

## 目录结构

```text
beijing-teacher-monitor/
├── .github/workflows/daily_inspect.yml  # 每日 09:00 (UTC+8) 自动运行配置
├── config/sources.yaml                  # 监测网站、关键词与目标表格 ID 配置
├── data/
│   ├── schools_162.json                 # 162 所学校单一数据源 (Single Source of Truth)
│   └── discovered_events.json           # 已抓取公告去重记录
├── docs/index.html                      # 交互式前端看板（直接托管 GitHub Pages）
├── src/
│   ├── scraper.py                       # 招考公告抓取与艺术关键词过滤
│   ├── lifecycle.py                     # 过期岗位自动归档流转
│   ├── build_dashboard.py               # 看板 HTML 自动重建与计数联动
│   ├── sync_sheets.py                   # Google Sheets 官方 API 精准写入
│   ├── notify.py                        # 飞书 / Server酱 微信推送
│   └── run_daily.py                     # 每日总调度入口
├── tests/test_pipeline.py               # 自动化校验与单测
└── requirements.txt
```

## 5 分钟上线步骤

### 1. 创建 GitHub 仓库并推送代码
解压本压缩包后，在目录内执行：
```bash
git init
git add .
git commit -m "init: beijing teacher recruitment automation"
git branch -M main
git remote add origin https://github.com/<你的用户名>/beijing-teacher-monitor.git
git push -u origin main
```

### 2. 开启 GitHub Pages（获得永久在线看板网址）
进入仓库 **Settings → Pages → Build and deployment**：
- Source 选择 `Deploy from a branch`
- Branch 选择 `main`，目录选择 `/docs`，点击 Save。
几分钟后即可通过 `https://<你的用户名>.github.io/beijing-teacher-monitor/` 直接访问实时看板。

### 3. 配置 Google Sheets 自动化权限（只需配一次）
1. 在 [Google Cloud Console](https://console.cloud.google.com/) 创建一个项目，启用 **Google Sheets API**；
2. 进入 **IAM 与管理 → 服务账号**，创建一个服务账号并生成 JSON 密钥文件；
3. 打开你的目标表格（ID: `1pumTqJvpqWDGk0DpWsteBP_69fhIsQa1lFjzc8moImA`），点击右上角 **共享**，把该服务账号的邮箱（`xxx@xxx.iam.gserviceaccount.com`）加为 **编辑者**；
4. 在 GitHub 仓库进入 **Settings → Secrets and variables → Actions → New repository secret**：
   - Name: `GOOGLE_SERVICE_ACCOUNT_JSON`
   - Secret: 粘贴刚才下载的整段 JSON 内容。

### 4. （可选）配置手机推送通知
在同一个 Actions Secrets 页面添加以下任意一个：
- `FEISHU_WEBHOOK_URL`：飞书群机器人 Webhook 地址；
- `SERVERCHAN_SENDKEY`：Server酱 SendKey（推送到微信）。

## 本地开发与 Cursor 接管

用 Cursor 打开本文件夹后即可直接运行测试或演练：
```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m src.run_daily --offline --dry-run --force-rebuild
```
