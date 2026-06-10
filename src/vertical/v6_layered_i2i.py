#!/usr/bin/env python3
"""v6_layered_i2i — 分层制作视频画布 (3 层独立 i2i + 烧中文 + PIL 合成)

v6 路线: 用 v4_t100 (或 v1-v5 优秀成果) 作 reference, 3 层独立 i2i:
  - 上 1/3 layer (top): 装饰画布 (数学密铺/历史/科技 等, 按 palette)
  - 中 1/3 layer (mid): 视觉内容 (数据图表/场景/人物, 按 palette)
  - 下 1/3 layer (bot): 装饰画布 (球体/科学元素, 按 palette)
每层 prompt 独立优化, 3 张图 PIL paste 合成 1080x1920, 然后烧中文标题/副标题/字幕.

5 palette: blue (科技/数据) / gold (历史/暖金) / purple (艺术/神秘)
          / green (自然/医学) / mono (通用/极简)

字幕修复 (对比 v6_0):
  - 字号 26pt (ImageFont.truetype 实际渲染约 30-35pt, 不再 100pt 偏大)
  - 换行 10 字符 (避免左/右裁切)
  - y=1336 居中 (v3 规范)

Usage:
  # 1 段 blue (验证)
  python v6_layered_i2i.py \\
    --title "今天我们用一本书的时间,重新理解现代性究竟是什么" \\
    --subtitle "21世纪的世界正在撕裂" \\
    --caption "今天我们用一本书的时间,重新理解现代性究竟是什么。21世纪的世界正在撕裂。" \\
    --palette blue \\
    --output /tmp/v6_layered_blue.jpg

  # 5 色系
  for p in blue gold purple green mono; do
    python v6_layered_i2i.py --palette $p --output /tmp/v6_layered_$p.jpg
  done

Reference image: 默认 v4_t100.jpg (v4 优秀成果, blue 调色板), 5 色系共用同一 reference
如果想做 5 色系不同 reference, 后续扩展 --reference 参数
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# === 常量(通过 env var 配置,避免硬编码第三方服务) ===
# 设置以下环境变量后再运行:
#   MiniMax_BASE_URL    - API 端点(任何兼容 OpenAI Images API 的服务)
#   MiniMax_IMG_MODEL   - 模型名
#   MiniMax_API_KEY     - API key
MINIMAX_BASE = os.environ.get("MiniMax_BASE_URL", "")
MINIMAX_IMG_MODEL = os.environ.get("MiniMax_IMG_MODEL", "")
DEFAULT_REFERENCE = os.environ.get(
    "V6_REFERENCE_IMAGE",
    str(Path(__file__).parent / "samples" / "reference.jpg"),
)
DEFAULT_FONT_PATH = "/System/Library/AssetsV2/com_apple_MobileAsset_Font8/86ba2c91f017a3749571a82f2c6d890ac7ffb2fb.asset/AssetData/PingFang.ttc"

# === 5 palette 主题色 + i2i prompt 模板 ===
PALETTES = {
    "blue": {
        "label": "科技/数据/现代",
        "top_prompt": (
            "horizontal 1920x1080 layer for video upper third, dark navy blue background densely covered with subtle math coordinate system watermark, "
            "F(2,4) labels and y=f(x) function plot in upper left area, "
            "abstract scientific visualization, blue tones only, "
            "no text, no Chinese characters, no letters, no numbers, no recognizable characters"
        ),
        "mid_prompt": (
            "horizontal 1920x1080 layer for video middle third, dark navy blue background with EXTREMELY DENSE 2D flat data visualization, "
            "many many bar charts, multiple line graphs, scatter plots, pie charts, data points, axis labels, "
            "even more dense and information-rich than typical data dashboards, "
            "every pixel covered with data visualization elements, no empty space, "
            "all elements in blue tones, abstract visualization, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
        "bot_prompt": (
            "horizontal 1920x1080 layer for video lower third, dark navy blue background with a single blue scientific sphere with longitude latitude grid and 2R formula watermark in lower right corner, "
            "lower left and middle area mostly empty dark space with subtle grid, "
            "blue tones only, abstract visualization, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
    },
    "gold": {
        "label": "历史/暖金/古典",
        "top_prompt": (
            "horizontal 1920x1080 layer for video upper third, dark warm sepia brown background densely covered with subtle vintage parchment texture, "
            "classical oil painting style elements like quill pen, candlelight glow, old manuscript edges in upper left area, "
            "warm golden tones only, abstract historical atmosphere, "
            "no text, no Chinese characters, no letters, no numbers, no recognizable characters"
        ),
        "mid_prompt": (
            "horizontal 1920x1080 layer for video middle third, dark warm brown background with EXTREMELY DENSE classical oil painting still life, "
            "many stacks of aged gold and silver coins on mahogany wood surface, multiple vintage quills and parchments, candlelight glow, dramatic chiaroscuro lighting, "
            "every visible element is a classical historical object (coins, books, candles, quills, manuscripts, hourglasses), no empty space, "
            "warm golden and bronze tones, classical Renaissance atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
        "bot_prompt": (
            "horizontal 1920x1080 layer for video lower third, dark warm brown background with a single vintage brass compass or astrolabe in lower right corner, "
            "lower left and middle area mostly empty dark wood texture with subtle candlelight glow, "
            "warm golden tones, classical historical atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
    },
    "purple": {
        "label": "艺术/神秘/心理",
        "top_prompt": (
            "horizontal 1920x1080 layer for video upper third, dark deep purple background densely covered with subtle abstract art elements, "
            "dreamlike surreal shapes, surrealist Salvador Dali style melting elements in upper left area, "
            "purple and violet tones only, abstract mystical atmosphere, "
            "no text, no Chinese characters, no letters, no numbers, no recognizable characters"
        ),
        "mid_prompt": (
            "horizontal 1920x1080 layer for video middle third, dark deep purple background with EXTREMELY DENSE surrealist abstract art, "
            "many melting clocks, multiple floating geometric shapes, dreamlike ethereal figures, "
            "every visible area covered with surreal elements (floating eyes, melting timepieces, abstract faces, geometric forms), no empty space, "
            "purple violet and indigo tones, mystical and psychological atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
        "bot_prompt": (
            "horizontal 1920x1080 layer for video lower third, dark deep purple background with a single abstract surrealist eye or mandala shape in lower right corner, "
            "lower left and middle area mostly empty dark void with subtle floating particles, "
            "purple violet tones, mystical psychological atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
    },
    "green": {
        "label": "自然/医学/环保",
        "top_prompt": (
            "horizontal 1920x1080 layer for video upper third, dark forest green background densely covered with subtle botanical leaves and tree branch silhouettes, "
            "scientific botanical illustration elements in upper left area, "
            "green and teal tones only, abstract natural atmosphere, "
            "no text, no Chinese characters, no letters, no numbers, no recognizable characters"
        ),
        "mid_prompt": (
            "horizontal 1920x1080 layer for video middle third, dark forest green background with EXTREMELY DENSE botanical and medical scientific illustration, "
            "many leaf cross-sections, multiple DNA helix structures, plant cellular diagrams, microscope views, plant anatomy details, "
            "every visible area covered with botanical/medical elements (cells, leaves, roots, stems, microscopic views), no empty space, "
            "all elements in green and teal tones, natural and medical atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
        "bot_prompt": (
            "horizontal 1920x1080 layer for video lower third, dark forest green background with a single tree ring cross-section or leaf shape in lower right corner, "
            "lower left and middle area mostly empty dark forest with subtle leaf patterns, "
            "green and teal tones, natural ecological atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
    },
    "mono": {
        "label": "通用/极简/单色",
        "top_prompt": (
            "horizontal 1920x1080 layer for video upper third, dark gray charcoal background densely covered with subtle minimal geometric grid lines, "
            "simple mathematical shapes in upper left area, "
            "monochrome gray tones only, abstract minimalist atmosphere, "
            "no text, no Chinese characters, no letters, no numbers, no recognizable characters"
        ),
        "mid_prompt": (
            "horizontal 1920x1080 layer for video middle third, dark gray charcoal background with EXTREMELY DENSE abstract geometric data visualization, "
            "many bar charts, multiple line graphs, scatter plots, radar charts, pie charts, all monochrome gray, "
            "every visible area covered with data visualization elements, no empty space, "
            "extremely information-rich minimal composition, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
        "bot_prompt": (
            "horizontal 1920x1080 layer for video lower third, dark gray charcoal background with a single minimal geometric sphere in lower right corner, "
            "lower left and middle area mostly empty dark gray with subtle minimal lines, "
            "monochrome gray tones, abstract minimalist atmosphere, "
            "no text, no Chinese characters, no letters, no numbers"
        ),
    },
}


# === i2i 调用 (带 retry) ===
def call_i2i(prompt: str, reference_b64: str, aspect_ratio: str = "16:9",
             max_retries: int = 3) -> str:
    """调 i2i image-to-image (兼容 OpenAI Images API 的服务),返回本地保存路径。"""
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN", "").strip()
    if not token:
        raise RuntimeError("ANTHROPIC_AUTH_TOKEN not set")
    payload = {
        "model": MINIMAX_IMG_MODEL,
        "prompt": prompt,
        "aspect_ratio": aspect_ratio,
        "image_base64": reference_b64,
        "response_format": "url",
        "n": 1,
        "prompt_optimizer": True,
    }
    last_err = None
    for attempt in range(max_retries):
        try:
            req = urllib.request.Request(
                f"{MINIMAX_BASE}/v1/image_generation",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            base = data.get("base_resp", {})
            if base.get("status_code", -1) != 0:
                raise RuntimeError(f"image-01 API error: {base}")
            urls = data.get("data", {}).get("image_urls", [])
            if not urls:
                raise RuntimeError("no image_urls in response")
            return urls[0]
        except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, json.JSONDecodeError) as e:
            last_err = e
            if attempt < max_retries - 1:
                wait = 3 * (attempt + 1)
                print(f"  [retry {attempt+1}/{max_retries}] {type(e).__name__}: {e}, wait {wait}s", file=sys.stderr)
                time.sleep(wait)
    raise RuntimeError(f"i2i 失败 {max_retries} 次: {last_err}")


def download_image(url: str, output_path: str) -> str:
    urllib.request.urlretrieve(url, output_path)
    if not (os.path.exists(output_path) and os.path.getsize(output_path) > 1024):
        raise RuntimeError(f"下载太小: {output_path}")
    return output_path


# === PIL 烧中文 (修字幕 PIL bug: 字号 26pt + 10 字符换行) ===
def burn_chinese_text(
    canvas: Image.Image,
    title: str = "",
    subtitle: str = "",
    caption: str = "",
    title_size: int = 60,
    subtitle_size: int = 36,
    caption_size: int = 44,
    caption_max_chars: int = 10,
    caption_y_center: int = 1468,  # v6 v9 2026-06-06 向上 3 字高度 (1600 - 132 = 1468)
    title_y_top: int = 280,
    font_path: str = DEFAULT_FONT_PATH,
) -> Image.Image:
    """在 canvas 上烧中文标题/副标题/字幕 (PIL layer 独立, 不影响 i2i 图)。

    v6 v9 第三次调整 (2026-06-06 对照真实度加深色 test_clips):
      - 标题 y_t 180 → 280 (上 1/3 中央, 对标 test_clips 实测)
      - 副标题 y_sub 380 → 400 (跟主标题间距 40)
      - 字幕 y_c 1600 → 1512 → 1468 (v6 v9 2026-06-06 向上 3 字高度, ~132px)
      - 标题字号 56 → 60
      - 副标题字号 34 → 36
      - 字幕字号 28 → 44 (提升 16pt, 跟真实对齐)
    """
    if not any([title, subtitle, caption]):
        return canvas

    img_rgba = canvas.convert("RGBA")
    overlay = Image.new("RGBA", img_rgba.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_title = ImageFont.truetype(font_path, title_size)
    font_subtitle = ImageFont.truetype(font_path, subtitle_size)
    font_caption = ImageFont.truetype(font_path, caption_size)

    def wrap_cjk(text: str, max_chars: int) -> list[str]:
        lines, cur = [], ""
        for ch in text:
            if len(cur) >= max_chars:
                lines.append(cur)
                cur = ch
            else:
                cur += ch
        if cur:
            lines.append(cur)
        return lines

    def text_centered(text: str, font, y: int, w: int = 1080, sw: int = 5) -> None:
        bbox = draw.textbbox((0, 0), text, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (w - tw) // 2
        yy = y - th // 2
        draw.text((x, yy), text, font=font, fill=(255, 255, 255, 255),
                  stroke_width=sw, stroke_fill=(0, 0, 0, 255))

    # 单一标题: 只显示主标题, 2 行同字号 (60pt) — 副标题已废弃
    if title:
        title_lines = wrap_cjk(title, 12)
        line_h_t = title_size + 18
        y_t = title_y_top
        for i, line in enumerate(title_lines):
            text_centered(line, font_title, y_t + i * line_h_t + line_h_t // 2, sw=6)

    # 字幕 (44pt, 10 字符换行, y=1600 下 1/3 中央) — 对标真实 test_clips
    if caption:
        cap_lines = wrap_cjk(caption, caption_max_chars)[:2]
        line_h_c = caption_size + 16
        y_c = caption_y_center - line_h_c * len(cap_lines) // 2
        for i, line in enumerate(cap_lines):
            text_centered(line, font_caption, y_c + i * line_h_c + line_h_c // 2, sw=5)

    return Image.alpha_composite(img_rgba, overlay).convert("RGB")


# === 主入口: 分层制作 v6 ===
def main() -> int:
    parser = argparse.ArgumentParser(description="v6 分层制作 (3 层 i2i + 烧中文 + PIL 合成)")
    parser.add_argument("--title", default="今天我们用一本书的时间,重新理解现代性究竟是什么",
                        help="主标题 (上 1/3 顶部)")
    parser.add_argument("--subtitle", default="21世纪的世界正在撕裂",
                        help="副标题 (主标题下方)")
    parser.add_argument("--caption", default="今天我们用一本书的时间,重新理解现代性究竟是什么。21世纪的世界正在撕裂。",
                        help="字幕 (下 1/3 居中 y=1336)")
    parser.add_argument("--palette", choices=list(PALETTES.keys()), default="blue",
                        help="5 色系 (blue=科技, gold=历史, purple=艺术, green=自然, mono=极简)")
    parser.add_argument("--reference", default=DEFAULT_REFERENCE,
                        help="i2i reference 图 (默认 v4_t100 优秀成果)")
    parser.add_argument("--output", "-o", default="/tmp/v6_layered_output.jpg",
                        help="输出 JPG 路径")
    parser.add_argument("--title-size", type=int, default=60, help="主标题字号 (默认 60pt)")
    parser.add_argument("--caption-size", type=int, default=26, help="字幕字号 (默认 26pt, 修 PIL bug)")
    parser.add_argument("--caption-max-chars", type=int, default=10, help="字幕换行字符数 (默认 10, 修 PIL bug)")
    parser.add_argument("--keep-layers", action="store_true", help="保留 3 个 layer 独立图到 /tmp/v6_layer_{palette}_*.jpg")
    args = parser.parse_args()

    pal = PALETTES[args.palette]
    print(f"=== v6 分层制作 v8.1: palette={args.palette} ({pal['label']}) ===")

    # 1. 加载 reference 图 (base64)
    print(f"\n[1/5] 加载 reference: {args.reference}")
    with open(args.reference, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode()
    print(f"  ✓ {len(ref_b64)//1024} KB base64")

    # 2. 3 层独立 i2i (串行 + retry)
    print(f"\n[2/5] 3 层 i2i (16:9, palette={args.palette})")
    layer_urls = {}
    for layer_name in ("top", "mid", "bot"):
        prompt_key = f"{layer_name}_prompt"
        url = call_i2i(pal[prompt_key], ref_b64, aspect_ratio="16:9")
        layer_urls[layer_name] = url
        print(f"  ✓ {layer_name} OK")

    # 3. 下载 3 张 layer
    print(f"\n[3/5] 下载 3 张 layer")
    canvas = Image.new("RGB", (1080, 1920), (10, 16, 28))
    for layer_name, y_offset in [("top", 0), ("mid", 640), ("bot", 1280)]:
        layer_path = f"/tmp/v6_layer_{args.palette}_{layer_name}.jpg"
        download_image(layer_urls[layer_name], layer_path)
        size_kb = os.path.getsize(layer_path) // 1024
        print(f"  ✓ {layer_path} ({size_kb} KB)")
        img = Image.open(layer_path).convert("RGB")
        img = img.resize((1080, 640), Image.LANCZOS)
        canvas.paste(img, (0, y_offset))
        if not args.keep_layers:
            os.remove(layer_path)

    # 4. 烧中文 (字幕修复: 26pt + 10 字符)
    print(f"\n[4/5] 烧中文标题/副标题/字幕 (字幕 {args.caption_size}pt + {args.caption_max_chars} 字符)")
    canvas = burn_chinese_text(
        canvas,
        title=args.title,
        subtitle=args.subtitle,
        caption=args.caption,
        title_size=args.title_size,
        caption_size=args.caption_size,
        caption_max_chars=args.caption_max_chars,
    )

    # 5. 保存
    print(f"\n[5/5] 保存: {args.output}")
    canvas.save(args.output, quality=92)
    size_kb = os.path.getsize(args.output) // 1024
    print(f"  ✓ {args.output} ({size_kb} KB, {canvas.size})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
