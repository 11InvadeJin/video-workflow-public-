# 工具栈与已验证状态

> 每个工具都标注:**已验证** / **备选** / **未验证**。避免重复踩坑。

## 1. 核心工具(必装)

| 工具 | 状态 | 用途 | 备注 |
|------|------|------|------|
| **ffmpeg** | ✅ 已验证 | 视频合成 / 转码 / 静音修复 | macOS `brew install ffmpeg`;**无 libass** 也能跑(走 Pillow 烧字幕) |
| **edge-tts** | ✅ 已验证 | TTS 配音(默认) | `pip install edge-tts`,Yunxi/Xiaoxiao 神经声线 |
| **Pillow** | ✅ 已验证 | 字幕烧制 / 背景合成 | 避开 ffmpeg libass 依赖 |
| **Python 3.11+** | ✅ 已验证 | 运行环境 | 3.12 / 3.13 也可,3.14 装 iopaint 有兼容问题 |

## 2. AI 生成(可选)

| 工具 | 状态 | 用途 | 备注 |
|------|------|------|------|
| **fal-ai** | ✅ 已验证 | 通用图/视/音(Nano Banana, Seedance) | 便宜,需 API key |
| **Ideogram 4.0** | ✅ 已验证 | 文字 / 海报 / 品牌之王 | arena.ai ELO 1204 #9 |
| **Midjourney** | ⏸ 未验证 | 高质量图 | 等用户解锁 OAuth |
| **SD (Stable Diffusion)** | ⏸ 未验证 | 本地生图 | M4 16GB 可跑 SDXL |

## 3. 视频合成

| 工具 | 状态 | 用途 | 备注 |
|------|------|------|------|
| **ffmpeg** | ✅ 已验证 | 80% 场景 | concat / silenceremove / setpts |
| **Remotion** | ✅ 已验证 | React-based 视频 | 适合 30 规则量产 / 数据驱动 |
| **HyperFrames** | ✅ 已验证 | 视频合成 / 转场 | 适合单次 + 字幕 + AI Agent |
| **Manim** | ✅ 已验证 | 数学 / 技术解说 | 公式动画首选 |

## 4. 音频

| 工具 | 状态 | 用途 | 备注 |
|------|------|------|------|
| **edge-tts** | ✅ 已验证 | TTS 默认 | 免费,离线 |
| **CosyVoice** | ✅ 已验证 | 中文音色克隆 | 本地 M4 16GB 可跑 |
| **ElevenLabs** | ✅ 已验证 | 英文高品质 | 需 API key |
| **musicgen-local** | ✅ 已验证 | 本地 BGM | M4 16GB 可跑小模型 |

## 5. 已验证关键事实

### ffmpeg

- macOS homebrew ffmpeg **多数无 libass** → 字幕走 Pillow
- `silenceremove` 段级(而非整片)可修复旁白"断断续续"
- `setpts=PTS/<ratio>` 等比加速 video 同步
- `crf` 拉低 + CBR 模式可控制 bitrate
- `xfade` 滤镜会丢时长,改用 `concat` filter

### Pillow

- 字幕字号 ≥ 56px 在 1080×1920 上可读
- 思源黑体 / Noto Sans CJK SC 系统已装
- `GRID_SPACING=120, GRID_ALPHA=0.10` 是辅助对齐好参数

### TTS

- edge-tts mp3 头无静音 → silenceremove 不会删头部
- 长句反向溢出 → 加双向 silence pad/trim 解决
- 三层 fallback:edge-tts → CosyVoice → ElevenLabs

## 6. macOS 特定坑

- bash 3.2(zsh 默认)跑 ffmpeg 批量有 3 坑(数组 / find -print0 / 路径含空格)
- ffmpeg 8.1 (brew) 在视频 pipeline 有 4 新坑
- py3.14 装 iopaint 失败 → 用 `uv + python@3.12` 兜底

## 7. 工具能力清单

详见原 `~/.claude/skills/video-workflow-hub/SKILL.md` §2(21 skill 矩阵)。

## 8. 双目录同步(部署前必跑)

```bash
diff -q path-A/baidu-dujia-video/SKILL.md path-B/baidu-dujia-video/SKILL.md
diff -q path-A/video-workflow-hub/SKILL.md path-B/video-workflow-hub/SKILL.md
```

避免同 skill 两个目录版本漂移。
