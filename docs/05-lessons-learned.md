# 30+ 案例踩坑总结

> 这是真正值钱的部分。从 30+ 真实视频迭代里沉淀出来的"别再踩"清单。

## 1. 设计阶段

### ❌ 凭直觉设计模板
**教训**:早期按"看起来对"设计模板,用户直接说"垃圾"。

✅ **正确做法**:从 ≥20 真实案例抽共性,看真实分布再定比例。
竖版三段比例 9/86/4 就是反推 26 个视频行扫描出来的,**不是拍脑袋**。

### ❌ 程序化生成背景
**教训**:v3/v4/v5 连续 3 次被用户说"垃圾"。PIL 画的色块 + 装饰元素 vs AI 真图,观感差距巨大。

✅ **正确做法**:必须 AI 生图。fal-ai / Ideogram / Midjourney 任选。
- 模板是"骨架",AI 生图是"血肉"
- 4 模板 × 5 色系 × N 主题 = 大量可复用

## 2. 素材生成阶段

### ❌ gen_images 36 并发
**教训**:开 36 并发 5 分钟撞 5h token 配额,只能等。

✅ **正确做法**:1 并发,慢但稳。或者用 token-aware 队列。

### ❌ 同 skill 双目录版本漂移
**教训**:`.agents/skills/baidu-dujia-video/` 改了,`.claude/skills/` 没同步,跑出错的版本。

✅ **正确做法**:
```bash
# 部署前必跑
diff -q path-A/baidu-dujia-video/SKILL.md path-B/baidu-dujia-video/SKILL.md
# sha 一致才算同步
```

## 3. 音频阶段

### ❌ "声音缺失"被误诊为"文件缺失"
**教训**:用户反馈"声音断断续续",第一反应是文件丢了,实际是 silenceremove 把所有中间静音删了。

✅ **正确做法**:
- 先量化:`ffprobe` + `silencedetect` 算静音占比
- 段级(而非整片)silenceremove,参数 `stop_duration=0.35:stop_silence=0.15`
- 视频 `setpts=PTS/<ratio>` 等比加速同步

3 档参数:温和 0.5 / 标准 0.35 / 激进 0.25

### ❌ edge-tts mp3 头无静音
**教训**:silenceremove 不会删头部静音,长句反向溢出。

✅ **正确做法**:双向 silence pad/trim。固定 RATE=-30%。

## 4. 合成阶段

### ❌ ffmpeg subtitles 路径截断
**教训**:macOS homebrew ffmpeg 多数无 libass,`subtitles=` 路径一长就截断或报错。

✅ **正确做法**:Pillow 烧字幕,完全绕开 ffmpeg subtitles。

### ❌ xfade 丢时长
**教训**:ffmpeg `xfade` 滤镜会丢 0.3-0.5s,几段累积就明显。

✅ **正确做法**:用 `concat` filter 或 demuxer 模式,精确控制时长。

### ❌ crf 拉低 bitrate 不控
**教训**:`-crf 18` 拉低质量但 bitrate 不设,文件可能比默认还大。

✅ **正确做法**:`-crf 18 -b:v 5M` 或 CBR 模式。

## 5. QA 阶段

### ❌ shots.json duration vs ffprobe 真值不一致
**教训**:35 段 × 平均 0.4s 偏差 = 14s 累积偏移,抽帧时 ch7 抽到 ch8 画面。

✅ **正确做法**:
- 用 ffprobe 真实累加,不用 shots.json 数值
- qa_v2.py:ffprobe 真时长累加 + silencedetect CSV
- 段级抽帧对齐

### ❌ 段尾 TAIL 静音累积
**教训**:70.4s / 25.7% 听感"断断续续"=段尾 0.3s 静音 × 60 段累积。

✅ **正确做法**:compact_segments.py 段级 silenceremove + setpts 等比加速。

## 6. 沟通阶段

### ❌ 用户口述模糊反复问
**教训**:用户说"再调调",AI 反复 AskUserQuestion,效率极低。

✅ **正确做法**(铁律):
- **最小可视化版本优先**:出最小可视版本(抽帧 / 缩略图)给用户看
- **他骂哪个具体点改哪个**:不要猜意图
- **不要说"行不行"**:直接做,用户会指出来

### ❌ 凭"我以为"做决策
**教训**:"声音缺失"误判为"文件缺失"是经典案例。

✅ **正确做法**:
- 能直接验证的,优先用命令验证(不靠脑补)
- 命令失败先读错误信息,不硬猜
- 老实说"跑了失败",不要"假设通过"

## 7. 安全边界(公开仓库)

**推公网前必脱敏**:
- 个人品牌 / 用户名 / 学员数据 / 金额目标
- 私有 vault 路径 / memory 路径
- 自动化 ID / CronCreate ID
- 本地绝对路径(转相对路径或参数化)
- `origin: <personal-prefix>` 字段

**正确做法**:
- 通用方法论公开,具体项目私有不混
- `grep -rE "<your-brand>|<your-name>|私人路径|私有 vault"` 0 命中再推
- 公开仓库用 MIT License,允许二次使用

## 8. 流程入口

| 阶段 | 入口 |
|------|------|
| 任务来了 | `docs/03-selection-tree.md` 30 秒选型 |
| 横版 | `docs/01-horizontal-pipeline.md` 6 步链路 |
| 竖版 | `docs/02-vertical-template.md` v4 模板 |
| 工具选型 | `docs/04-tooling-stack.md` 已验证状态 |
| 出问题 | 本文件,先查踩坑清单 |
