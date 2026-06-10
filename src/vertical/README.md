# 竖版管线 (Vertical Pipeline)

> 30–60s 短视频,9:16 / 1080×1920,抖音 / 小红书 / 视频号。出片时间 ~5–10 min。

## 快速开始

```bash
# 1. 装依赖
pip install -r requirements.txt
brew install ffmpeg          # 必须

# 2. 一行出片(默认 T1 sphere_formula)
python text_to_video.py \
    --text "你的文案,30-60s 适合" \
    --output my_first_video.mp4 \
    --orientation vertical

# 3. 换模板
python text_to_video.py \
    --text "资本主义的基本矛盾..." \
    --output mp4/ep02_capitalism.mp4 \
    --orientation vertical \
    --template coin_set
```

## 模板选择

| 模板 | 适用主题 | 命令参数 |
|------|---------|---------|
| `sphere_formula` | 哲学 / 历史 / 马克思 | `--template sphere_formula` |
| `coin_set` | 经济 / 金融 / 资本 | `--template coin_set` |
| `horizon_glow` | 科技 / 未来 / AI | `--template horizon_glow` |
| `silk_warm` | 情感 / 人 / 异化 | `--template silk_warm` |

## v6 layered 模式

四角色块 + AI 生图双层叠加,适合更复杂构图。

```bash
# 1. i2i 生成参考图
export V6_REFERENCE_IMAGE="/path/to/your/reference.jpg"
python v6_layered_i2i.py --template sphere_formula --ref-image "$V6_REFERENCE_IMAGE"

# 2. 视频合成
python v6_layered_video.py --compose
```

需要兼容 OpenAI Images API 的服务(任何 `image-to-image` 端点):

```bash
export MiniMax_API_KEY="your-api-key"
export MiniMax_BASE_URL="https://your-api-endpoint.com"  # 替换为你的服务地址
export MiniMax_IMG_MODEL="your-model-name"              # 替换为你的模型名
```

## 关键设计原则

详见 [`../docs/02-vertical-template.md`](../docs/02-vertical-template.md)。

**TL;DR**:
- 真实三段比例 9/86/4(锁死,不要 1:1:1)
- 必须 AI 生图,程序化背景被否决 3 次
- 字幕走 Pillow(避开 ffmpeg libass 缺失)

## 文件说明

- `text_to_video.py` — 主程序(869 行),支持横/竖/方三种 orientation
- `v6_layered_i2i.py` — v6 i2i 模式(AI 生图 + 模板叠加)
- `v6_layered_video.py` — v6 video 模式(分层合成)
- `requirements.txt` — Python 依赖

## 进阶

### 自定义字体

```python
# text_to_video.py line 23
DEFAULT_FONT_PATH = "/path/to/your/font.ttf"  # 思源黑体 / Noto Sans CJK SC
```

### 自定义配色

修改 `TEMPLATES` 字典里的 RGB 值,详见 [docs/02-vertical-template.md](../docs/02-vertical-template.md) §"4 模板库"。

### 批量出片

```bash
# 30 视频批量(经验证)
for i in {1..30}; do
    python text_to_video.py \
        --text "第 $i 段文案..." \
        --output "batch/v${i}.mp4" \
        --orientation vertical
done
```

## 已知限制

- macOS homebrew ffmpeg 多无 libass → 字幕走 Pillow 烧制
- py3.14 装 iopaint 失败 → 推荐 py3.11 / py3.12
- 浅色色系 / 动漫风 / 数字人未验证

详见 [`../docs/05-lessons-learned.md`](../docs/05-lessons-learned.md)。
