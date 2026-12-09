# 小豆邀请码 · 最新汇总

一键收集网上公开分享的「小豆」邀请码，逐个核对是否还能用，生成一个可以直接打开的单文件页面。

- **零依赖**：只用 Python 标准库，不需要 `pip install` 任何东西
- **一键使用**：Windows 双击 `启动.bat`，自动抓取 → 生成页面 → 打开浏览器
- **真码才入库**：所有新抓到的候选码都先过官方接口校验，脚本哈希、随机字符串等噪音会被挡掉
- **过期自动标记**：分享者写的有效期和官方状态取更早者，过期的码直接标「已失效」并默认隐藏
- **页面中性**：页面只显示「图文笔记 / 视频评论 / 技术帖」这类内容类型，不出现具体平台名称，方便直接录屏

> 本项目只聚合公开可见内容，与豆包 / 字节跳动无任何关联，不提供付费码或代激活服务。

## 快速开始

### Windows（推荐）

```
1. 安装 Python 3.9+：https://www.python.org/downloads/ （安装时勾选 "Add Python to PATH"）
2. 双击 启动.bat
```

`启动.bat` 会自动做三件事：数据超过 10 分钟就重新抓 → 生成 `index.html` → 打开浏览器。
第一次运行约 1 分钟，之后 10 分钟内再双击会直接出页面。

另外两个文件：

| 文件 | 作用 |
|---|---|
| `挂机监控.bat` | 挂着等新码，发现新码弹系统通知；关掉窗口或双击 `停止.bat` 即可结束 |
| `停止.bat` | 关掉挂机监控、卡住的抓取任务和本地预览服务（`启动.bat` 本身跑完会自己退出） |

### macOS / Linux

```bash
python3 start.py          # 抓取 → 生成页面 → 打开浏览器
python3 start.py --no-open  # 只生成，不打开浏览器（无桌面环境时用）
```

## 给 AI 的一键部署指令

把下面这段话直接发给任意 AI 编程助手（Claude Code、Codex、Cursor、豆包等），它就能把项目部署好：

```
请把 GitHub 仓库 https://github.com/92lyzxx/xiaodou-invite-codes 部署到我本机并运行：

1. 克隆或下载仓库到本地目录
2. 确认本机有 Python 3.9 及以上版本；没有就先安装，并在安装时勾选 "Add Python to PATH"
3. 在仓库目录执行 python start.py，它会自动抓取邀请码、生成 index.html 并打开浏览器
4. 如果抓取失败（网络原因），仍然要保证 index.html 能用仓库自带的 data.json 生成出来
5. 验证：index.html 存在且能正常打开，页面顶部能看到「现在可用」的数量
6. 不要安装任何第三方包，项目只依赖 Python 标准库
7. 不要修改 template.html 里的来源名称，页面上不能出现具体平台名称
```

更详细的机器可读说明见 [`AGENTS.md`](AGENTS.md)。

## 项目结构

```
├── 启动.bat          Windows 一键启动
├── 挂机监控.bat       Windows 挂机监控
├── 停止.bat           Windows 停止后台任务
├── start.py          一键启动逻辑（按需抓取 → 生成 → 打开浏览器）
├── stop.py           停止后台任务
├── collector.py      多渠道采集 + 官方校验 + 与主项目数据合并
├── gen.py            读取 data.json，注入 template.html 生成 index.html
├── template.html     页面模板（样式与脚本内联，改外观改这里）
├── watch.py          新码监控提醒
├── data.json         数据快照（提交在仓库里，开箱即可用）
├── index.html        生成的单文件页面（样式脚本内联，无外部依赖）
├── AGENTS.md         给 AI 助手的部署与修改说明
└── LICENSE           MIT
```

## 渠道

本项目以静态快照项目 `xiaodou-invite-codes`（`data.json` + `gen.py` 渲染）为主体，
并入另外两个开源项目的两项能力：**多渠道采集**（[`Jimeng5Xingchen/xiaodou-codes`](https://github.com/Jimeng5Xingchen/xiaodou-codes)）
和 **新码监控提醒**（[`FizzEat/xiaodou-invite-watch`](https://github.com/FizzEat/xiaodou-invite-watch)）。

**已有渠道（沿用主项目数据，采集逻辑不在本仓库重复实现）**

| 渠道 | 页面显示为 |
|---|---|
| 小红书 | 图文笔记 |
| Threads | 海外动态 |
| 论坛（LINUX DO） | 技术帖 |

**新增渠道（主项目没有的）**

| 渠道 | 页面显示为 | 抓取方式 |
|---|---|---|
| B站 | 视频评论 / 视频简介 / 视频标题 | 搜索页找视频 → 官方 `view` 接口读简介 → 评论区接口读评论（风控失败时回退旧接口） |
| 微博 / 知乎 / 贴吧 / 微信公众号 / 抖音 | 热门动态 / 问答 / 兴趣帖 / 公众号 / 短视频 | 公开搜索页，只取「小豆 / 邀请码 / 豆包」上下文附近的候选码 |
| 豆瓣小组 | 小组话题 | 讨论搜索 + 话题详情页正文与评论区 |
| Reddit | 海外帖子 | PullPush 归档接口为主，Reddit 官方 JSON 兜底 |
| Quora | 海外问答 | 站内搜索 + Bing `site:quora.com` 双通道 |

新增渠道抓到的候选码，**必须通过官方接口校验才入库**。匿名抓取常混入脚本哈希、
随机字符串等噪音，这一步能把它们全部挡掉。另外做了「单个页面最多收录 3 个码」的限制，
避免某个刷屏帖把结果刷满。

### 可选：填 Cookie 提高命中率

部分站点的匿名访问会被登录墙拦住。想抓到更多，可在项目根目录新建 `cookies.json`
（只在本机使用，已在 `.gitignore` 里，不会被提交）：

```json
{
  "bilibili.com": "SESSDATA=xxx; bili_jct=yyy;",
  "weibo.com": "SUB=xxx;",
  "zhihu.com": "z_c0=xxx;",
  "douyin.com": "sessionid=xxx;"
}
```

键是域名关键字，值是浏览器里复制的整串 Cookie。

## 工作原理

```
公开页面抓取 → 正则提取候选码 → 官方接口逐个校验 → 与已有数据合并（去重）
     → data.json → gen.py 注入 template.html → index.html
```

1. **采集**：按渠道抓取公开页面，只保留「小豆 / 邀请码 / 豆包」上下文附近的 6 位候选码。
2. **校验**：调用官方邀请页接口，判断码是否存在、是否过期；不存在的直接丢弃。
3. **合并**：新码追加到 `data.json`，已有条目保留原始发现时间和来源链接。
4. **生成**：`gen.py` 把数据注入 `template.html`，输出单文件 `index.html`。
5. **查看**：页面每 20 秒检查一次 `data.json`，有更新会自动刷新。

## 命令行

```bash
python start.py                      # 一键：按需抓取 → 生成 → 打开浏览器
python collector.py                  # 只抓取 + 官方校验，写回 data.json
python gen.py                        # 只用 data.json 渲染 index.html
python watch.py --watch --notify     # 挂机监控 + 系统通知
python stop.py                       # 停止后台任务
```

| 参数 | 作用 |
|---|---|
| `collector.py --no-verify` | 跳过官方校验（更快，但噪音码也会入库） |
| `collector.py --verify-limit N` | 本轮最多校验多少个新渠道候选码（默认 40） |
| `collector.py --legacy-verify-limit N` | 最多给多少条主项目原有码补官方校验（默认 20） |
| `collector.py --dry-run` | 只打印结果，不写文件 |
| `start.py --no-open` | 只生成页面，不打开浏览器 |
| `watch.py --fresh-minutes 30` | 把「新码」的时间窗口放宽到 30 分钟 |
| `watch.py --interval 60` | 轮询间隔（秒，最小 30） |

## 数据格式

`data.json` 与主项目保持兼容，新增字段都有默认值：

```json
{
  "codes": [
    {
      "id": 59,
      "code": "SQ9WPU",
      "platform": "论坛",
      "sourceName": "技术帖",
      "sourceUrl": "https://linux.do/t/topic/3232250",
      "snippet": "邀请码：SQ9WPU，复制粘贴就能填～",
      "foundAt": 1795565759082,
      "status": "available",
      "statusNote": "官方校验有效",
      "expireAt": 1830182399,
      "expireText": "2026-12-07 20:21",
      "verified": true,
      "hits": []
    }
  ],
  "syncedAt": 1795948487220,
  "sources": { "channels": {}, "crawled": {}, "newThisRun": 0, "errors": [] }
}
```

| 字段 | 说明 |
|---|---|
| `code` | 6 位邀请码 |
| `platform` | 内部渠道标识（小红书 / B站 / 论坛 …），仅用于筛选，不在页面展示 |
| `sourceName` | 页面展示的来源名，已统一为中性描述 |
| `sourceUrl` | 原帖链接 |
| `snippet` | 分享者的原始文案（已去掉分享链接和话术） |
| `foundAt` | 发现时间（毫秒时间戳） |
| `status` | `available` 可用 / `unknown` 未核实 / `expired` 已失效 / `used` 已使用 |
| `expireText` | 从分享者文案里提取的「有效至」时间 |
| `verified` | 是否通过了官方接口校验 |

## 常见问题

**有效期早于今天的码还能用吗？**
不能。邀请码大多只能用一次、几天内过期。页面会取「分享者标注的有效期」和「官方状态」中更早的那个，
过期即标为「已失效」并默认隐藏。

**页面显示「现在可用」，填进去却失败？**
官方接口只能判断「码是否存在、是否过期」，判断不出「是否已被别人用掉」。
「现在可用」表示存在且未过期，不代表一定没被用，以实际填写结果为准。

**某个渠道抓到 0 条？**
各站点改版或加强风控都会导致对应渠道抓不到，不影响其它渠道；
也可以按上面的说明填 `cookies.json` 提高命中率。

**页面样式想改？**
直接改 `template.html`，改完执行 `python gen.py` 重新生成 `index.html`。

## 许可证

[MIT](LICENSE)
