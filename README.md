# 北京中小学舞蹈与艺术教师招聘与录用背景自动巡检系统 (v2.0)

## v2.0 核心升级亮点
1. **双频实时巡检**：GitHub Actions 升级为每天北京时间 **09:00 与 18:00** 双次自动巡检；
2. **新增拟聘录用背景自动解析 (`src/roster_monitor.py`)**：自动监控十一学校、朝阳/西城/石景山/门头沟/北舞等 10 大官方源，自动解析网页内联拟聘公示表、过滤校医院/后勤杂岗，提取“姓名+录用校+学历+毕业院校+落户+链接”并写入 `data/hired_roster.json` 与 Google Sheets `A28:H50`；
3. **2026-12-05 最新核查数据已内置**：同步建华实验亦庄学校、清华附中大兴学校、中国音乐学院附属北京实验学校、首师大附中科学城学校、清华附小等最新在招信息及 15 名真实公示录用背景。

## 一键覆盖更新你本地的 GitHub 仓库
把本压缩包解压后覆盖到 `D:\Desktop\教招\beijing-teacher-monitor`，在 PowerShell 执行：
```powershell
cd "D:\Desktop\教招"
if (Test-Path ".\beijing-teacher-monitor") { cd ".\beijing-teacher-monitor" }
git add .
git commit -m "upgrade: v2.0 roster monitor & Dec 2026 audit data"
git push
```
