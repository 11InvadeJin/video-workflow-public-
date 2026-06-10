# 横版 EP05+ 完整 6 步链路

> 适用:5–11 min 长视频,16:9 / 1920×1080,B 站 / 百家号 / 视频号长片。
> 出片时间:~25 min(单版本)/ ~8 min(v6 真图版)/ ~15 min(v7 短精版)

## 真源:`shots.json`

```json
[
  {
    "id": "s01",
    "duration": 7.0,
    "narration": "开场白文案,7 秒说完",
    "overlay": "C0103",
    "image_prompt": "cinematic wide shot, ...",
    "transition": "fade",
    "bgm_zone": "intro"
  },
  ...
]
```

字段:
- `id` 段号
- `duration` 段时长(秒)
- `narration` 旁白文案(直接喂 TTS)
- `overlay` 可选叠加文字 ID
- `image_prompt` AI 生图 prompt
- `transition` 段尾转场(fade / crossfade / cut)
- `bgm_zone` BGM 分区(决定哪段 BGM 循环)

## 6 步链路

```
1. gen_images      → AI 生图(1 并发,避免 5h token 配额)
2. gen_audio       → edge-tts 旁白(按 shot 切分)
3. gen_bgm         → 7 zone BGM(按章节切换,acrossfade 衔接)
4. compose         → 视频合成(2-6 并发)
5. compose_v3      → 终混(BGM 分区对齐 + 字幕烧制)
6. make_vertical   → (可选)横转竖
```

### 关键参数

- **图片并发**:1(不要图快,token 配额撞了 5h 才能恢复)
- **BGM 音量**:0.084(从 30+ 案例调出的"不抢戏"极轻档)
- **字幕**:Pillow 烧制(2-4 字 UPPERCASE chunks),避开 ffmpeg libass 缺失
- **段尾转场**:默认 fade 0.5s,强转场 crossfade 0.8s

## v6 真图升级路线(2026 验证)

- v1-v5 程序化背景被"垃圾"否决 3 次
- v6 用 image-01 真图生成分镜,实测 60 段 11:01 出片,~8 min
- 必走 gen_real_images.py → update_shots_v6_real.py → v6b_v5_compose.py 三步

## v7 短精版(5-6 min 8 章 40 镜)

- cp -r v7 <新主题>_v7 + 改 shots_v7.json + bash _run_v7.sh
- 5:22 / 40 段 / 89 MB
- 8 章结构 + edge-tts fallback + 48kHz/2ch QT 兼容

## 横→竖重封装(2026-06 v12 验证)

5 步 ~30 min,把横版长片转 9:16 竖版:

1. i2i 无字版底片
2. PIL 60 段背景合成
3. concat demux
4. silenceremove(段级,旁白修复)
5. ffmpeg setpts 同步加速 + crop 1920:950 去横版字幕

实测:413.81s → 343.97s / 45MB,静音 25.7% → 5.6%。

## 旁白断句修复(2026-06 验证)

ffmpeg 旁白累积出现"声音缺失"感,实为 silenceremove 全删中间静音导致。修复:

```bash
# 段级(而非整片)silenceremove
ffmpeg -i in.wav -af "silenceremove=stop_duration=0.35:stop_silence=0.15" out.wav
# 视频等比加速对齐
ffmpeg -i in.mp4 -filter:v "setpts=PTS/<ratio>" -an out.mp4
```

3 档参数:温和 0.5 / 标准 0.35 / 激进 0.25。
