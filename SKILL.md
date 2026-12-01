---
name: blue-track-checkin
description: 用户发来照片、视频、运动截图或留言，要给卡哥的「蓝色跑道·一双袜子挑战」打卡、补历史、更正跑步或补高驰 FIT 时使用。按训练日匹配高驰数据，向 blue.xikaka.ai 发布并核对结果。
---

### 第一次收到技能链接和 Key

用户只需提供本技能的 GitHub 链接和一串 `bt_…` API Key。将仓库根目录的 `SKILL.md` 与 `scripts/checkin.py` 安装到 Agent 的同一技能目录（Hermes 默认 `~/.hermes/skills/blue-track-checkin/`）。客户端只需 Python 3。用标准输入将用户在对话里给的 Key 传给 `python3 <技能目录>/scripts/checkin.py login`。客户端会先验证权限，再以仅当前用户可读的权限保存，下次打卡直接使用。也支持运行环境通过 `BLUE_TRACK_API_KEY` 提供 Key。回复用户登录结果即可，避免重复展示 Key。

客户端固定访问 `https://blue.xikaka.ai/api/checkin`，用 `Authorization: Bearer <Key>` 认证。简单查询和文字更新也可直接 POST JSON，例如 `{"action":"status"}`、`{"action":"day","day":"2026-11-30"}`。附带照片、视频或 FIT 时由客户端完成上传。在其他网站、代码仓库和高驰请求中不要携带本站 Key。

### 收到一次打卡

1. 先运行 `python3 <技能目录>/scripts/checkin.py status`。用用户说的日期或带时区的拍摄时间换算到北京时间；「今天」「昨天」以用户消息的北京时间为准。多天素材分天处理。日期有冲突且无法判断时才问。用户把素材发来要求打卡，即可执行本次发布。
2. 用 `day YYYY-MM-DD` 查已有活动。同一天可以有多条，以 `main: true` 的记录为公开跑步。给已有日期补图可直接追加，有高驰连接时同时核对当天活动。新日期用已授权的 COROS MCP `querySportRecords` 查询 100、101、102、103 四种跑步，范围仅覆盖该日。将返回的完整列表正文写入一个 UTF-8 文本文件，保留标题、空行分隔与活动 ID。空结果先核对日期，绝不把素材挂到相邻日期。没有 COROS 访问权限且服务器也没有这天的记录时，保留素材，说明还需要连接跑者的高驰账号。
3. 对新增活动用 `getActivityDetail` 拉详情，写成 UTF-8 JSONL，每行形如 `{"id":"完整的十进制活动ID","text":"连接器返回的详情正文"}`。用字符串传递长 ID。用 `downloadActivityFitFiles` 下载当天全部活动原始 FIT，核对响应 labelId 与 sportType 后将**二进制**写到临时文件。每日优先新打卡，有剩余额度再按 `pending-fit --limit 50` 的待取列表补历史。成功提交后重新查询队列。遇高驰限额就停止本轮下载，照常提交已有跑步与素材，下次继续；不要用图片、估算路线或空文件冒充 FIT。
4. 组织一次 `apply`。照片用 `photo`，运动截图用 `screenshot`，现场视频用 `video`。每个文件重复一次 `--media 类型 本地路径 简短描述`，保持用户给的顺序。只写用户提供或明确确认的留言、天气；省略字段会保留原值。已有日期只需给 `--day` 和本次新增内容。补充资料不必每次重传。用户明确纠正当天主跑时加 `--set-main 活动ID`。如果用户明确要换错图，先从 day 的媒体列表取该图 digest，在同次 apply 中传 --remove-media DIGEST 和新素材。只解除当天关联，原件留档。单独记录的热身、冷身继续保存在私库。
5. 看返回的 JSON。对 `published` 从 `https://blue.xikaka.ai/api/challenge.json` 回读，核对目标训练日的媒体、留言和里程，必要时请求新增媒体和封面。响应的 sha256 对应发布时的公开 JSON。遇到网络中断先查询，必要时重发同一批输入；`unchanged` 表示当前内容已一致。用简短中文回复发布到哪天、增加了什么、FIT 是否还有待补。连接失败不可报告成功。

### 命令示例

以下将 `checkin.py` 简写为 `CHECKIN`，实际使用时替换为脚本路径。选项可组合。

```sh
python3 CHECKIN day 2026-11-30
python3 CHECKIN apply --day 2026-11-30 --media photo /tmp/run.jpg '跑后的蓝色袜子' --media video /tmp/finish.mp4 '终点短片'
python3 CHECKIN apply --day YYYY-MM-DD --records /tmp/list.txt --details /tmp/details.jsonl --fit ACTIVITY_ID /tmp/run.fit --note '用户原话'
python3 CHECKIN pending-fit --limit 20
python3 CHECKIN apply --fit ACTIVITY_ID /tmp/old.fit
```

需要先验证文件时加 `--check`，这只做预检。每次最多 128 个文件、合计 512 MiB，过大的一天可分批追加。训练日不存在、校验失败或上传不完整时会返回错误，当前网站继续使用上次成功版本。布局、动效、站点配置或其他网站的变更另行取得用户同意。
