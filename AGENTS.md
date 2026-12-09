# AGENTS.md

本文件给 AI 编程助手看，说明这个项目是什么、怎么部署、怎么验证、改的时候要注意什么。

## 项目是什么

小豆邀请码汇总工具：抓取网上公开分享的「小豆」邀请码，用官方接口逐个校验，
生成一个单文件页面 `index.html`。

- 语言：Python 3.9+，**只用标准库**，没有 `requirements.txt`，不要执行 `pip install`
- 运行环境：Windows 优先（提供三个 `.bat`），macOS / Linux 用 `python3 start.py`
- 数据文件：`data.json`（随仓库提交，开箱即可生成页面）

## 部署步骤

1. 获取代码：`git clone <仓库地址>` 或下载并解压 ZIP
2. 确认 Python：`python --version` 需要 3.9 及以上；缺失时引导用户安装
   https://www.python.org/downloads/ 并勾选 "Add Python to PATH"
3. 启动：
   - Windows：双击 `启动.bat`
   - 任意系统：`python start.py`
4. 验证：
   - 仓库目录下生成（或更新）了 `index.html`
   - 用浏览器打开 `index.html`，页面顶部能看到「现在可用」的数量
   - `data.json` 里 `codes` 数组非空
5. 抓取可能因为网络或站点风控失败。失败时 `start.py` 会沿用上一份 `data.json` 生成页面，
   这是预期行为，不要因此中断部署。

## 修改约束

- **不要引入第三方依赖。** 项目卖点是零依赖，所有功能必须用标准库实现。
- **页面上不能出现具体平台名称。** `template.html` 里的 `SOURCE_LABEL` 和 `collector.py` 里的
  `normalize_source_name()` 负责把渠道名映射成「图文笔记 / 视频评论 / 技术帖」这类中性描述，
  不要改回平台名。内部字段 `platform` 可以保留平台名，但不展示。
- **一键入口不能破坏。** `启动.bat` → `start.py` 这条链路必须保持「双击即可用」，
  不要要求用户先敲命令或改配置。
- **官方校验必须保留。** 新渠道抓到的候选码必须先通过官方接口校验才入库，
  否则会混入脚本哈希、随机字符串等噪音。
- **不要提交隐私文件。** `cookies.json`（可选 Cookie）、`watch-seen.json`（监控状态）
  已在 `.gitignore` 里，不要把它们加入版本库。

## 文件职责

| 文件 | 职责 |
|---|---|
| `start.py` | 一键入口：数据超过 10 分钟则调用 `collector.py`，然后调用 `gen.py`，最后打开浏览器 |
| `collector.py` | 多渠道抓取、候选码提取、官方接口校验、与已有 `data.json` 合并去重 |
| `gen.py` | 读取 `data.json`，把数据注入 `template.html` 的占位符，输出 `index.html` |
| `template.html` | 页面模板，样式与脚本全部内联，无外部依赖 |
| `watch.py` | 轮询 `data.json`，对新发现的码做去重提醒，可选系统通知 |
| `stop.py` | 结束本项目的后台 Python 进程（挂机监控、卡住的抓取、本地预览服务） |
| `data.json` | 数据快照，字段见 README 的「数据格式」 |

## 常见改动怎么做

- **改页面外观**：只改 `template.html`，然后运行 `python gen.py`。不要直接改 `index.html`，
  它是生成产物。
- **加一个新渠道**：在 `collector.py` 里新增 `collect_xxx()`，返回候选码列表；
  在 `run()` 里接入；在 `normalize_source_name()` 和 `template.html` 的 `SOURCE_LABEL`
  里补上中性名称。
- **调抓取数量**：看 `collector.py` 的 `--verify-limit`、`--legacy-verify-limit` 参数。
- **本地预览**：`file://` 直接打开 `index.html` 即可；某些内置浏览器会拒绝 `file://`，
  这时用 `python -m http.server 8765 --bind 127.0.0.1` 起本地服务再访问。

## 验收清单

- [ ] `python start.py` 能跑完并生成 `index.html`
- [ ] `index.html` 能独立打开，不依赖网络和外部文件
- [ ] 页面可见文字里没有具体平台名称
- [ ] `python watch.py --self-test` 通过
- [ ] `python stop.py` 在没有后台任务时给出友好提示，不会报错
