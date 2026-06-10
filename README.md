# Video Workflow

> 横版 / 竖版 AI 视频制作工作流,经过 30+ 真实视频迭代验证。
> 一条命令出片,模板化、可复用、可批量。

两条主线:

| 主线 | 用途 | 出片时间 | 平台 |
|------|------|---------|------|
| **横版 (Horizontal)** | 长视频,5–11 min | ~25 min / 单版本 | B 站 / 百家号 / 视频号长片 |
| **竖版 (Vertical)** | 短视频,30–60 s | ~5–10 min | 抖音 / 小红书 / 视频号 |

## 📦 姊妹 Repo(只关心一种的可以直接看)

如果你只关心**横版长视频**,看: [video-workflow-horizontal](https://github.com/11InvadeJin/video-workflow-horizontal)

如果你只关心**竖版短视频**,看: [video-workflow-vertical](https://github.com/11InvadeJin/video-workflow-vertical)

本 repo 是**总览 + 选型决策树**,包含横/竖双主线索引 + 通用方法论。

## ✨ 核心能力

- 🎬 **真源驱动**:`shots.json` / 文案文件 → 一键出片,无需手动剪辑
- 🖼️ **AI 生图背景**:经过 30+ 案例验证的 4 模板 × 多色系(深度学习拒绝"程序化背景")
- 🔊 **多 TTS 引擎**:edge-tts 默认 / CosyVoice 克隆 / ElevenLabs 三层 fallback
- 🎞️ **ffmpeg 组合编排**:PIL 烧字幕 + BGM 分区切换 + silenceremove 旁白修复
- 📐 **横→竖重封装**:长片一站式转 9:16 竖版(裁边 + 加速 + 静音压缩)
- ✅ **QA 自检**:ffprobe 真时长 + 抽帧时间偏移检测

## 🚀 5 分钟上手(竖版)

```bash
git clone https://github.com/<your-account>/video-workflow
cd video-workflow
pip install -r src/vertical/requirements.txt
brew install ffmpeg   # 必须;无 drawtext 也能跑(走 PIL 烧字幕)

# 一行出片
python src/vertical/text_to_video.py \
    --text "你的文案,30-60s 适合" \
    --output my_first_video.mp4 \
    --orientation vertical \
    --template sphere_formula
```

详细参数见 [`src/vertical/README.md`](src/vertical/README.md)。

## 🛠 工具栈

| 层 | 工具 | 用途 |
|----|------|------|
| 素材 | Edge / CosyVoice / ElevenLabs | TTS 配音 |
| 素材 | fal-ai / Ideogram / Midjourney | AI 生图 |
| 编排 | ffmpeg | 视频合成 / 转码 / 静音修复 |
| 字幕 | Pillow | 自定义字体烧字幕(避开 ffmpeg libass 依赖) |
| 质检 | ffprobe + silenceremove | 旁白断句 / 静音累积检测 |

## 📚 文档

- [docs/01-horizontal-pipeline.md](docs/01-horizontal-pipeline.md) — 横版 EP05+ 完整 6 步链路
- [docs/02-vertical-template.md](docs/02-vertical-template.md) — 竖版 v4 模板设计原理
- [docs/03-selection-tree.md](docs/03-selection-tree.md) — 横/竖 选型决策树
- [docs/04-tooling-stack.md](docs/04-tooling-stack.md) — 工具栈与已验证状态
- [docs/05-lessons-learned.md](docs/05-lessons-learned.md) — 30+ 案例踩坑总结

## 🎯 选型决策树

```
你的任务
  │
  ├─ 时长 > 3 min ──→ 横版 (docs/01)
  │
  ├─ 时长 ≤ 60 s ───→ 竖版 (docs/02)
  │      │
  │      ├─ 哲学 / 历史 / 马克思 → T1 sphere_formula
  │      ├─ 经济 / 金融 / 资本   → T2 coin_set
  │      ├─ 科技 / 未来 / AI     → T3 horizon_glow
  │      └─ 情感 / 人 / 异化     → T4 silk_warm
  │
  ├─ 拉片 / 视频解构 ──→ 抽帧 + 转写 + AI 视觉分析
  ├─ 动画 / 数学演示  ──→ Manim / Remotion
  └─ 纯配音 / 克隆音色 ──→ edge-tts / CosyVoice / ElevenLabs
```

## ⚠️ 反模式(避免)

- ❌ 凭直觉设计模板 → 必须从 ≥20 真实案例抽共性
- ❌ 程序化生成背景 → 用户 3 次否决"垃圾",必须 AI 生图
- ❌ gen_images 36 并发 → 5h token 配额秒撞,必须 1 并发
- ❌ ffmpeg 自带 subtitles 烧字 → macOS homebrew ffmpeg 多数无 libass,改走 Pillow
- ❌ 同 skill 双目录版本漂移 → 部署前 `diff -q` 同步

## 🤝 贡献

欢迎提 issue / PR。本仓库聚焦**通用方法论**与**可复用代码**,不收录具体视频项目。

## 📄 License

MIT
