---
name: blue-track-checkin
description: 给卡哥的「蓝色跑道·一双袜子挑战」打卡、补历史照片或视频、更正跑步或补高驰 FIT 时使用。从运动截图或打卡图读取跑步日期与里程，匹配高驰活动后发布到 blue.xikaka.ai。
---

### 第一次收到技能链接和 Key

用户只需提供本技能的 GitHub 链接和一串 `bt_…` API Key。将仓库根目录的 `SKILL.md` 与 `scripts/checkin.py` 安装到 Agent 的同一技能目录（Hermes 默认 `~/.hermes/skills/blue-track-checkin/`）。客户端只需 Python 3。用标准输入将用户在对话里给的 Key 传给 `python3 <技能目录>/scripts/checkin.py login`。客户端会先验证权限，再以仅当前用户可读的权限保存，下次打卡直接使用。也支持运行环境通过 `BLUE_TRACK_API_KEY` 提供 Key。回复用户登录结果即可，避免重复展示 Key。

客户端固定访问 `https://blue.xikaka.ai/api/checkin`，用 `Authorization: Bearer <Key>` 认证。简单查询和文字更新也可直接 POST JSON，例如 `{"action":"status"}`、`{"action":"day","day":"2026-11-30"}`。附带照片、视频或 FIT 时由客户端完成上传。在其他网站、代码仓库和高驰请求中不要携带本站 Key。

### 从素材找到跑步日期

1. 逐张看打卡图、运动截图或照片上的跑步水印。读出清晰可见的**运动日期、开始时间、单次距离、用时**，按需读配速或活动 ID。可用图像理解或本地 OCR。区分运动详情、手机状态栏和分享时间，以及单次里程与累计里程。用户明确说「今天跑的」「昨天跑的」时，按消息发出时的北京时间换算。原片拍摄时间可以佐证同次跑步。转发时间、截屏时间、文件修改时间都不能用作训练日期。
2. 用下面的 `lookup` 查询已归档的高驰活动。图上明确到年月日就传完整日期。只有「11 月 30 日」就传 `11-30`，客户端会列出从 2025-11-01 到北京时间今天之间每个可能年份的这一天，含独立热身、冷身。逐条对照图上的起跑时分与距离，按图中显示精度考虑四舍五入。用 `day YYYY-MM-DD` 可查看当天媒体。需要区分用时或配速时，查高驰详情或公开数据里对应 ID 的跑步。涉及跨时区时按实际起跑时刻换算北京时间后归日。
3. 年份缺失时，用已知时间范围或起跑时间、距离等信息锁定同一次跑步。图中连月日也缺失时，可先按已知月份、用时和里程在公开数据中找主跑，再核对高驰记录。指定日期尚未归档或当天记录与截图不符时，有高驰连接就查对应日期的源记录。用户给的日期与图上冲突、多个候选仍吻合、或找不到记录时，先问一个能区分的问题，例如「这张是 2025 年还是 2026 年 11 月 30 日的？」只暂缓归属不明的素材。
4. 多天的素材按训练日分别处理。用户说明同一趟的照片和视频可以沿用那张运动截图的日期。混发的素材只在用户说明或拍摄信息足以对应时分组。用户说截图「只用来找日期」时，仅上传要展示的照片和视频。

### 发布到匹配的训练日

1. 用 `python3 <技能目录>/scripts/checkin.py status` 核对连接。用户要求打卡或补历史且目标明确，即可发布。已有跑步直接追加素材。新活动用已授权的 COROS MCP `querySportRecords` 查目标训练日的 100、101、102、103 四种跑步。将返回的完整列表正文写入 UTF-8 文本文件，保留标题、空行分隔与活动 ID。没有高驰权限且站点未收录这条跑步时，保留素材并说明还需要连接跑者的高驰账号。
2. 对新增活动用 `getActivityDetail` 拉详情，写成 UTF-8 JSONL，每行形如 `{"id":"完整的十进制活动ID","text":"连接器返回的详情正文"}`。用字符串传递长 ID。用 `downloadActivityFitFiles` 下载目标训练日全部活动原始 FIT，核对响应 labelId 与 sportType 后将**二进制**写到临时文件。有剩余额度再按 `pending-fit --limit 50` 补历史。成功提交后重新查询队列。遇高驰限额就提交已有跑步与素材，下次继续取 FIT。
3. 每个训练日各用一次 `apply --day YYYY-MM-DD`。匹配到具体活动时加 `--run 活动ID`。仅按日期补图时由站点选取当天主跑。独立热身、冷身继续留档，每天最多计一次主跑。仅在用户明确纠正主跑时用 `--set-main 活动ID`。照片用 `photo`，截图用 `screenshot`，现场视频用 `video`，每个文件按用户给的顺序重复一次 `--media 类型 本地路径 简短描述`。留言、天气仅在用户提供时传入。用户要求更换错图时，从 `day` 的媒体列表取该图 digest，同次提交 `--remove-media DIGEST` 与新素材。原件保留归档。
4. 对 `published` 从 `https://blue.xikaka.ai/api/challenge.json` 回读，核对目标训练日的媒体、留言和里程，必要时请求新增媒体和封面。响应的 sha256 对应发布时的公开 JSON。遇到网络中断先查询，必要时重发同一批输入。`unchanged` 表示当前内容已一致。回复实际补到的年月日、匹配的跑步里程、增加的素材及待补 FIT，单列仍需确认的素材。

### 命令示例

以下将 `checkin.py` 简写为 `CHECKIN`，实际使用时替换为脚本路径。选项可组合。

```sh
python3 CHECKIN lookup 11-30
python3 CHECKIN lookup 2025-11-30
python3 CHECKIN day 2026-11-30
python3 CHECKIN apply --day 2026-11-30 --media photo /tmp/run.jpg '跑后的蓝色袜子' --media video /tmp/finish.mp4 '终点短片'
python3 CHECKIN apply --day YYYY-MM-DD --records /tmp/list.txt --details /tmp/details.jsonl --fit ACTIVITY_ID /tmp/run.fit --note '用户原话'
python3 CHECKIN pending-fit --limit 20
python3 CHECKIN apply --fit ACTIVITY_ID /tmp/old.fit
```

需要先验证文件时加 `--check`，这只做预检。每次最多 128 个文件、合计 512 MiB，过大的一天可分批追加。训练日不存在、校验失败或上传不完整时会返回错误，当前网站继续使用上次成功版本。布局、动效、站点配置或其他网站的变更另行取得用户同意。
