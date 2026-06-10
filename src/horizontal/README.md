# 横版管线 (Horizontal Pipeline)

> 5–11 min 长视频,16:9 / 1920×1080,B 站 / 百家号 / 视频号长片。
> 出片时间 ~15–25 min(单版本)。

## 状态

横版链路的**核心方法论**和**SOP**已在 [`docs/01-horizontal-pipeline.md`](../../docs/01-horizontal-pipeline.md) 完整描述。

本目录(`src/horizontal/`)是**代码骨架占位**,实际生产代码因耦合到具体业务/项目结构,
暂以参考实现 / 模板形式提供。

## 6 步链路(代码骨架)

```python
# gen_images.py     — AI 生图(1 并发,shots.json 驱动)
# gen_audio.py      — edge-tts 旁白(按 shot 切分)
# gen_bgm.py        — 7 zone BGM(按章节切换,acrossfade 衔接)
# compose.py        — 视频合成(2-6 并发)
# compose_v3.py     — 终混(BGM 分区对齐 + Pillow 烧字幕)
# make_vertical.py  — (可选)横转竖 9:16
```

## 关键参数(从 30+ 案例调出)

- **图片并发**:1(避免 5h token 配额)
- **BGM 音量**:0.084(不抢戏极轻档)
- **字幕**:Pillow 烧制(2-4 字 UPPERCASE chunks)
- **段尾转场**:默认 fade 0.5s

## v6 / v7 升级路径

| 版本 | 镜数 | 时长 | 出片时间 | 入口 |
|------|------|------|---------|------|
| EP05+ 标准 | 35 镜 | ~10 min | ~25 min | 标准 6 步 |
| v6 真图 | 60 镜 | 11:01 | ~8 min | image-01 主背景 |
| v7 短精 | 40 镜 | 5:22 | ~15 min | cp -r 模板启动 |

## 一键启动(伪代码)

```bash
# 标准版
cp -r ep05 ep06
# 改 ep06/shots.json
bash ep06/run_all.sh

# v7 短精版
cp -r v7 <新主题>_v7
# 改 shots_v7.json
bash _run_v7.sh
```

## 实际生产代码

由于横版链路与具体业务(分镜数据 / 配音 / 素材来源)耦合较深,
暂未抽离出通用版本。如果你需要在自己的项目里跑通:

1. 参考 [`docs/01-horizontal-pipeline.md`](../../docs/01-horizontal-pipeline.md) 6 步 SOP
2. 准备 `shots.json`(结构见 README)
3. 选 TTS 引擎(edge-tts / CosyVoice / ElevenLabs)
4. 选 AI 生图服务(fal-ai / Ideogram / Midjourney)
5. 按 SOP 顺序串脚本

## 已知问题 / 修复

详见 [`../docs/05-lessons-learned.md`](../docs/05-lessons-learned.md):

- "声音缺失"= 段尾 TAIL 静音累积,段级 silenceremove 修复
- shots.json duration vs ffprobe 真值不一致,QA 抽帧会错位
- ffmpeg subtitles 路径截断 → Pillow 烧字幕
- xfade 丢时长 → 改 concat filter
