# 选型决策树

> 拿到一个视频任务,30 秒内决定走哪条路。

## 1. 决策总览

```
你的任务
  │
  ├─ 时长 > 3 min
  │      └─→ 横版 (docs/01-horizontal-pipeline.md)
  │
  ├─ 时长 ≤ 60 s
  │      └─→ 竖版 (docs/02-vertical-template.md)
  │             │
  │             ├─ 哲学 / 历史 / 马克思 → T1 sphere_formula
  │             ├─ 经济 / 金融 / 资本   → T2 coin_set
  │             ├─ 科技 / 未来 / AI     → T3 horizon_glow
  │             └─ 情感 / 人 / 异化     → T4 silk_warm
  │
  ├─ 任务:拉片 / 视频解构
  │      └─→ film-strip-analysis (抽帧 + 转写 + AI 视觉分析)
  │
  ├─ 任务:动画 / 数学 / 技术解说
  │      └─→ Manim / Remotion
  │
  ├─ 任务:React 代码化视频
  │      └─→ Remotion (30 规则 React-based 视频)
  │
  ├─ 任务:纯配音 / 克隆音色
  │      └─→ edge-tts / CosyVoice / ElevenLabs (三层 fallback)
  │
  ├─ 任务:BGM 生成
  │      └─→ musicgen-local (本地) / audio-jingle (短 jingle)
  │
  └─ 任务:封面图 / 海报
         └─→ image-poster / magazine-poster / ideogram-4-prd
```

## 2. 横版选型(EP05+)

```
横版
  │
  ├─ 时长 5-6 min,精炼版
  │      └─→ v7 短精版(40 镜 5:22,~15 min)
  │
  ├─ 时长 10+ min,长片
  │      └─→ v6 final(60 镜 11:01,~8 min,image-01 真图)
  │
  └─ 时长灵活,标准
         └─→ EP05+ 标准链路(35 镜,~25 min)
```

## 3. 竖版选型(基于内容主题)

| 主题 | 模板 | 推荐色系 |
|------|------|---------|
| 哲学史 / 马克思 / 黑格尔 | T1 sphere_formula | 深空黑 + 冷白 |
| 资本论 / 经济周期 / 金融 | T2 coin_set | 古铜金 + 哑光黑 |
| AI 未来 / 科技 / 星际 | T3 horizon_glow | 极夜深蓝 + 远光 |
| 人性 / 异化 / 情感 | T4 silk_warm | 暖丝红 + 米黄 |

## 4. 工具选型

| 任务 | 首选 | 备选 | 备注 |
|------|------|------|------|
| 中文旁白 | edge-tts (Yunxi) | CosyVoice 克隆 | edge-tts 离线免费 |
| 英文旁白 | ElevenLabs | edge-tts (Guy/Jenny) | ElevenLabs 音质更自然 |
| AI 生图 | fal-ai | Ideogram / Midjourney | fal-ai 便宜且快 |
| AI 生视频 | fal-ai (Kling) | Runway / Pika | 注意 token 配额 |
| 视频合成 | ffmpeg | Remotion | 80% 场景 ffmpeg 够用 |
| 字幕烧制 | Pillow | ffmpeg subtitles | macOS ffmpeg 多无 libass |

## 5. 决策检查表

- [ ] 时长确定了吗?(> 3 min 横版 / ≤ 60 s 竖版)
- [ ] 内容主题确定了吗?(决定模板)
- [ ] 旁白语言确定了吗?(决定 TTS 引擎)
- [ ] 出片预算时间?(决定并发档位)
- [ ] 是否需要 AI 生图?(决定 token 成本)

## 6. 反决策(什么时候**不要**做)

- ❌ 时长不确定 → 先写脚本再选,不要先选型
- ❌ 主题不确定 → 用 T1 sphere_formula 通用黑 + AI 生图兜底
- ❌ 预算 < 5 min → 不要做视频,做图文
- ❌ Token 配额 < 1000 → 不要走 AI 生图,纯文字 + 模板背景
