#!/usr/bin/env python3
"""
Text-to-Video Pipeline (度加剪辑风格)
Usage: python text_to_video.py --text "你的文案" --output output.mp4
"""

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
import urllib.parse
from pathlib import Path

import edge_tts

FFMPEG = "ffmpeg"

DEFAULT_VOICE = "zh-CN-YunxiNeural"
FEMALE_VOICES = ["zh-CN-XiaoxiaoNeural", "zh-CN-XiaoyiNeural"]
MALE_VOICES = ["zh-CN-YunxiNeural", "zh-CN-YunjianNeural"]

RESOLUTIONS = {
    "landscape": (1920, 1080),
    "vertical": (1080, 1920),
    "square": (1080, 1080),
}
DEFAULT_FPS = 30

# === v4 真实 3 段比例 (26 视频行扫描中位, 9/86/4, 2026-06-05) ===
TOP_Y0, TOP_Y1 = 0, 178
MID_Y0, MID_Y1 = 178, 1840
BOT_Y0, BOT_Y1 = 1840, 1920
TITLE_Y1, TITLE_Y2 = 80, 140
CAPTION_Y_CENTER = 1600
GRID_SPACING = 120
GRID_ALPHA = 0.10

# 4 模板库 (v4 spec, 26 案例 + 4 桌面参考图)
TEMPLATES = {
    "sphere_formula": {
        "top_top": (47, 50, 57), "top_bot": (8, 8, 10),
        "bot_top": (54, 55, 58), "bot_bot": (8, 8, 10),
        "decor_color": (200, 200, 220),
        "label": "T1 哲学/历史/马克思 (60%)",
    },
    "coin_set": {
        "top_top": (27, 25, 21), "top_bot": (10, 8, 6),
        "bot_top": (50, 50, 40), "bot_bot": (15, 12, 10),
        "decor_color": (220, 200, 160),
        "label": "T2 经济/金融/资本 (25%)",
    },
    "horizon_glow": {
        "top_top": (5, 12, 15), "top_bot": (2, 4, 6),
        "bot_top": (5, 12, 15), "bot_bot": (2, 4, 6),
        "decor_color": (60, 130, 200),
        "label": "T3 科技/未来/全息 (10%)",
    },
    "silk_warm": {
        "top_top": (34, 20, 10), "top_bot": (15, 10, 5),
        "bot_top": (50, 30, 15), "bot_bot": (20, 12, 8),
        "decor_color": (255, 200, 120),
        "label": "T4 情感/人/异化 (5%)",
    },
}

# 5 色系调色板 (v4 spec, 5×4=20 笛卡尔积正交维度)
# - 当 --template X 不传 --palette 时, 用模板自带色 (default)
# - 当 --template X --palette Y 时, 渐变+网格+文字用 Y 色, 模板装饰保留 X 自带色
# - 当 --palette Y (无 template) 时, template 隐式走 "none", 只画 Y 渐变+网格+标题
PALETTES = {
    "gold":  {"top_top": (58, 46, 31),  "top_bot": (13, 10, 7),
              "bot_top": (36, 48, 66),  "bot_bot": (10, 14, 22),
              "decor":   (180, 195, 220),  # 蓝灰
              "text":    (255, 255, 255), "stroke": (0, 0, 0)},
    "blue":  {"top_top": (34, 48, 78),  "top_bot": (8, 14, 28),
              "bot_top": (22, 36, 58),  "bot_bot": (6, 10, 22),
              "decor":   (180, 210, 240),
              "text":    (255, 255, 255), "stroke": (0, 0, 0)},
    "purple":{"top_top": (46, 30, 60),  "top_bot": (14, 8, 22),
              "bot_top": (34, 24, 50),  "bot_bot": (10, 6, 18),
              "decor":   (200, 180, 220),
              "text":    (255, 255, 255), "stroke": (0, 0, 0)},
    "green": {"top_top": (30, 48, 38),  "top_bot": (8, 16, 12),
              "bot_top": (24, 40, 32),  "bot_bot": (6, 12, 10),
              "decor":   (170, 210, 190),
              "text":    (255, 255, 255), "stroke": (0, 0, 0)},
    "mono":  {"top_top": (38, 38, 42),  "top_bot": (8, 8, 10),
              "bot_top": (28, 28, 32),  "bot_bot": (6, 6, 8),
              "decor":   (200, 200, 210),
              "text":    (255, 255, 255), "stroke": (0, 0, 0)},
}

# 字体 fallback 链 (实测命中 Hiragino Sans GB.ttc)
_FONT_FALLBACK = [
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/PingFangUI.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/System/Library/Fonts/STHeiti Light.ttc",
]

def split_text_to_segments(text: str, max_chars: int = 60) -> list[str]:
    """Split text into segments by sentences."""
    sentences = re.split(r"(?<=[。！？；\n])", text)
    sentences = [s.strip() for s in sentences if s.strip()]
    segments: list[str] = []
    current = ""
    for s in sentences:
        if len(current) + len(s) <= max_chars:
            current += s
        else:
            if current:
                segments.append(current)
            current = s
    if current:
        segments.append(current)
    if not segments:
        segments = [text]
    return segments


def fmt_srt_time(seconds: float) -> str:
    """Format seconds to SRT time format."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def get_audio_duration(path: str) -> float:
    """Get audio/video duration in seconds."""
    result = subprocess.run(
        ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True,
    )
    return float(result.stdout.strip())


async def tts_generate(text: str, voice: str, output_path: str) -> None:
    """Generate TTS audio file (simple save)."""
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_path)


async def tts_with_boundaries(text: str, voice: str, output_path: str) -> list[dict]:
    """Generate TTS audio and capture word boundary timing."""
    communicate = edge_tts.Communicate(text, voice)
    boundaries: list[dict] = []
    audio_data = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_data.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            boundaries.append(chunk)
    with open(output_path, "wb") as f:
        f.write(audio_data)
    return boundaries


def create_text_card(
    output_path: str, text: str,
    width: int = 1920, height: int = 1080,
    bg_color: str = "#1a1a2e", text_color: str = "#ffffff",
) -> str:
    """Create a styled text-on-background image."""
    from PIL import Image, ImageDraw, ImageFont

    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Subtle gradient overlay
    for y in range(height):
        r, g, b = int(bg_color[1:3], 16), int(bg_color[3:5], 16), int(bg_color[5:7], 16)
        factor = y / height
        draw.line([(0, y), (width, y)], fill=(r + int(factor * 15), g + int(factor * 15), b + int(factor * 25)))

    # Font
    font_size = min(width, height) // 15
    font = None
    for fp in [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
    ]:
        if os.path.exists(fp):
            try:
                font = ImageFont.truetype(fp, font_size)
                break
            except Exception:
                continue
    if font is None:
        font = ImageFont.load_default()

    # Word wrap
    max_width = int(width * 0.8)
    lines: list[str] = []
    current_line = ""
    for char in text:
        test_line = current_line + char
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if bbox[2] - bbox[0] > max_width:
            if current_line:
                lines.append(current_line)
            current_line = char
        else:
            current_line = test_line
    if current_line:
        lines.append(current_line)

    # Center
    line_height = font_size * 1.5
    total_height = len(lines) * line_height
    y_start = (height - total_height) // 2

    for i, line in enumerate(lines):
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        x = (width - tw) // 2
        y = y_start + i * line_height
        draw.text((x + 2, y + 2), line, fill="#000000", font=font)
    draw.text((x, y), line, fill=text_color, font=font)

    img.save(output_path)
    return output_path

# === v4 4 模板装饰 + create_template_canvas (增量加) ===
def _tpl_load_font(size: int):
    from PIL import ImageFont
    for fp in _FONT_FALLBACK:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size=size, index=0)
            except Exception:
                continue
    return ImageFont.load_default()


def _tpl_lerp(a, b, t): return int(round(a + (b - a) * t))


def _tpl_lerp_rgb(c1, c2, t):
    return tuple(_tpl_lerp(c1[i], c2[i], t) for i in range(3))


def _tpl_make_gradient(width, height, top_rgb, bot_rgb):
    from PIL import Image
    if height <= 0:
        return Image.new("RGB", (width, 1), top_rgb)
    col = Image.new("RGB", (1, height))
    px = col.load()
    for y in range(height):
        t = y / (height - 1) if height > 1 else 0
        px[0, y] = _tpl_lerp_rgb(top_rgb, bot_rgb, t)
    return col.resize((width, height), Image.BILINEAR)


def _tpl_draw_grid(rgba, color, alpha=GRID_ALPHA, spacing=GRID_SPACING):
    from PIL import Image, ImageDraw
    w, h = rgba.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    c = color + (int(255 * alpha),)
    y = 0
    while y < h:
        od.line([(0, y), (w, y)], fill=c, width=1)
        y += spacing
    x = 0
    while x < w:
        od.line([(x, 0), (x, h)], fill=c, width=1)
        x += spacing
    rgba.alpha_composite(overlay)


def _tpl_draw_sphere(rgba, cx, cy, r, color, alpha=0.05):
    from PIL import Image, ImageDraw
    overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    c = color + (int(255 * alpha),)
    od.ellipse([cx-r, cy-r, cx+r, cy+r], outline=c, width=1)
    od.ellipse([cx-r, cy-r//3, cx+r, cy+r//3], outline=c, width=1)
    od.ellipse([cx-r//3, cy-r, cx+r//3, cy+r], outline=c, width=1)
    rgba.alpha_composite(overlay)


def _tpl_draw_formula(rgba, x, y, text, color, alpha=0.05, font=None):
    from PIL import Image, ImageDraw
    overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    c = color + (int(255 * alpha),)
    if font is None:
        font = _tpl_load_font(20)
    od.text((x, y), text, font=font, fill=c)
    rgba.alpha_composite(overlay)


def _tpl_draw_coins(rgba, x, y, count=4, color=(220, 200, 160), alpha=0.08):
    from PIL import Image, ImageDraw
    overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    c = color + (int(255 * alpha),)
    coin_r = 18
    for i in range(count):
        cx = x + i * 10
        cy = y - i * 4
        od.ellipse([cx-coin_r, cy-coin_r, cx+coin_r, cy+coin_r], outline=c, width=1)
        od.ellipse([cx-coin_r+3, cy-coin_r+3, cx+coin_r-3, cy+coin_r-3], outline=c, width=1)
    tx, ty = x + count * 10 + 20, y - 10
    od.polygon([(tx, ty), (tx+70, ty), (tx, ty-70)], outline=c)
    rgba.alpha_composite(overlay)


def _tpl_draw_horizon_band(rgba, y_start, y_end, color, peak_alpha=0.8):
    from PIL import Image
    h = y_end - y_start
    if h <= 0:
        return
    overlay = Image.new("RGBA", (rgba.size[0], h), (0, 0, 0, 0))
    px = overlay.load()
    half_w = rgba.size[0] / 2
    for x in range(rgba.size[0]):
        d = abs(x - half_w) / half_w
        if d <= 0.6:
            a = int(255 * peak_alpha)
        else:
            a = max(0, int(255 * peak_alpha * (1 - (d - 0.6) / 0.4)))
        for y in range(h):
            px[x, y] = color + (a,)
    rgba.alpha_composite(overlay, (0, y_start))


def _tpl_draw_silk_diagonal(rgba, color, alpha=0.05):
    from PIL import Image, ImageDraw
    h = rgba.size[1]
    overlay = Image.new("RGBA", rgba.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    c = color + (int(255 * alpha),)
    for k in range(3):
        offset = rgba.size[0] * (0.2 + 0.3 * k)
        od.line([(offset, 0), (offset - h, h)], fill=c, width=2)
    rgba.alpha_composite(overlay)


def _tpl_wrap_cjk(text, font, max_width):
    from PIL import ImageDraw
    lines = []
    for para in text.split("\n"):
        if not para:
            lines.append("")
            continue
        cur = ""
        for ch in para:
            test = cur + ch
            bbox = font.getbbox(test)
            if bbox[2] - bbox[0] <= max_width:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = ch
        if cur:
            lines.append(cur)
    return lines


def _tpl_draw_text_block(canvas, y_center, text, font, fill, stroke, stroke_width,
                         max_width=None, line_gap=6):
    if not text:
        return
    from PIL import ImageDraw
    if max_width is None:
        max_width = canvas.size[0] - 80
    draw = ImageDraw.Draw(canvas)
    lines = _tpl_wrap_cjk(text, font, max_width)
    line_heights = []
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
        line_heights.append(bbox[3] - bbox[1])
    total_h = sum(line_heights) + (len(lines) - 1) * line_gap
    y = y_center - total_h // 2
    for line, lh in zip(lines, line_heights):
        bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke_width)
        w = bbox[2] - bbox[0]
        x = (canvas.size[0] - w) // 2
        draw.text((x, y), line, font=font, fill=fill,
                  stroke_width=stroke_width, stroke_fill=stroke)
        y += lh + line_gap


def create_template_canvas(
    output_path: str, template: str, title: str = "", subtitle: str = "",
    width: int = 1080, height: int = 1920, palette: str = "default",
) -> str:
    """v4: 生成 4 模板 / 5 色系之一的完整画布 (top + bot + 装饰 + 标题).
    中段 (MID_Y0..MID_Y1) 留空给视频/图填充.
    palette: "default"=用模板自带色, "gold"/"blue"/"green"/"purple"/"mono"=覆盖渐变+网格+文字.
    模板特有装饰 (sphere/coin/horizon/silk/formula) 颜色保留模板自带, 不被 palette 覆盖.
    template="none" 时只画渐变+网格+标题 (palette-only 模式), 默认 gold.
    """
    from PIL import Image
    if template not in TEMPLATES and template != "none":
        raise ValueError(f"未知模板: {template}, 必须是 ['none'] + {list(TEMPLATES.keys())}")
    t = TEMPLATES.get(template, {"label": "palette-only", "decor_color": (200, 200, 220)})

    # 调色板解析: default=保留模板色, 其他=用 PALETTES 覆盖
    if palette and palette != "default" and palette in PALETTES:
        pal = PALETTES[palette]
        top_top, top_bot = pal["top_top"], pal["top_bot"]
        bot_top, bot_bot = pal["bot_top"], pal["bot_bot"]
        grid_color = pal["decor"]
        text_fill, text_stroke = pal["text"], pal["stroke"]
    else:
        top_top, top_bot = t["top_top"], t["top_bot"]
        bot_top, bot_bot = t["bot_top"], t["bot_bot"]
        grid_color = t["decor_color"]
        text_fill, text_stroke = (255, 255, 255), (0, 0, 0)

    # template="none" + 无 palette 时, 默认 fallback 到 gold 渐变
    if template == "none":
        if palette == "default" or palette not in PALETTES:
            pal = PALETTES["gold"]
            top_top, top_bot = pal["top_top"], pal["top_bot"]
            bot_top, bot_bot = pal["bot_top"], pal["bot_bot"]
            grid_color = pal["decor"]

    top = _tpl_make_gradient(width, TOP_Y1 - TOP_Y0, top_top, top_bot).convert("RGBA")
    if template == "sphere_formula":
        _tpl_draw_sphere(top, cx=int(width*0.15), cy=int((TOP_Y1-TOP_Y0)*0.5),
                         r=55, color=grid_color)
    elif template == "horizon_glow":
        _tpl_draw_horizon_band(top, 0, 60, color=grid_color, peak_alpha=0.8)
    elif template == "silk_warm":
        _tpl_draw_silk_diagonal(top, color=grid_color)
    _tpl_draw_grid(top, grid_color)

    bot = _tpl_make_gradient(width, BOT_Y1 - BOT_Y0, bot_top, bot_bot).convert("RGBA")
    if template == "sphere_formula":
        f_font = _tpl_load_font(20)
        _tpl_draw_formula(bot, x=int(width*0.55), y=int((BOT_Y1-BOT_Y0)*0.4),
                          text="S-αRL/2R", color=grid_color, font=f_font)
        _tpl_draw_sphere(bot, cx=int(width*0.85), cy=int((BOT_Y1-BOT_Y0)*0.5),
                         r=45, color=grid_color)
    elif template == "coin_set":
        _tpl_draw_coins(bot, x=int(width*0.55), y=int((BOT_Y1-BOT_Y0)*0.55))
    elif template == "horizon_glow":
        _tpl_draw_horizon_band(bot, (BOT_Y1-BOT_Y0)-60, BOT_Y1-BOT_Y0,
                               color=grid_color, peak_alpha=0.8)
    elif template == "silk_warm":
        _tpl_draw_silk_diagonal(bot, color=grid_color)
    _tpl_draw_grid(bot, grid_color)

    canvas = Image.new("RGB", (width, height), top_bot)
    canvas.paste(top.convert("RGB"), (0, TOP_Y0))
    canvas.paste(bot.convert("RGB"), (0, BOT_Y0))

    if title:
        main_font = _tpl_load_font(32)
        _tpl_draw_text_block(canvas, y_center=TITLE_Y1, text=title, font=main_font,
                             fill=text_fill, stroke=text_stroke, stroke_width=3)
    if subtitle:
        sub_font = _tpl_load_font(22)
        _tpl_draw_text_block(canvas, y_center=TITLE_Y2, text=subtitle, font=sub_font,
                             fill=text_fill, stroke=text_stroke, stroke_width=3)

    canvas.save(output_path)
    return output_path


async def _run_template_mode(config: dict) -> str:
    """模板模式: 生成 4 模板之一的固定时长视频 (canvas loop + TTS audio).
    不走原 TTS→Pexels→segments→concat 流程, 直接 canvas + audio.
    """
    template = config["template"]
    title = config.get("title", "")
    subtitle = config.get("subtitle", "")
    palette = config.get("palette", "default")
    duration = float(config.get("duration") or 30.0)
    text = config.get("text", "")
    voice = config.get("voice", DEFAULT_VOICE)
    output_path = os.path.abspath(config.get("output", "output.mp4"))

    work_dir = tempfile.mkdtemp(prefix="tpl_")
    pal_label = f" palette={palette}" if palette and palette != "default" else " palette=default"
    tpl_label = TEMPLATES[template]["label"] if template in TEMPLATES else "palette-only"
    print(f"[Template Mode] {template} ({tpl_label}){pal_label}")
    print(f"  title={title!r} subtitle={subtitle!r} duration={duration}s")

    audio_path = os.path.join(work_dir, "audio.mp3")
    if text:
        try:
            await tts_generate(text, voice, audio_path)
        except Exception as e:
            print(f"  [warn] TTS failed: {e}, falling back to silent audio", file=sys.stderr)
            audio_path = None
    else:
        audio_path = None

    canvas_path = os.path.join(work_dir, "canvas.png")
    create_template_canvas(canvas_path, template, title, subtitle, 1080, 1920, palette)

    cmd = [
        FFMPEG, "-y",
        "-loop", "1", "-framerate", str(DEFAULT_FPS), "-t", str(duration),
        "-i", canvas_path,
    ]
    if audio_path and os.path.exists(audio_path):
        cmd += ["-i", audio_path]
        af = f"apad,atrim=0:{duration},asetpts=PTS-STARTPTS"
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
        af = f"atrim=0:{duration},asetpts=PTS-STARTPTS"
    cmd += [
        "-vf", f"fps={DEFAULT_FPS}",
        "-af", af,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-pix_fmt", "yuv420p",
        "-shortest",
        output_path,
    ]
    print("  · ffmpeg 合成 ...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"  [error] ffmpeg: {r.stderr[-300:]}", file=sys.stderr)
        raise RuntimeError(f"ffmpeg 失败 (rc={r.returncode})")

    final_dur = get_audio_duration(output_path)
    final_size = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\n{'='*50}")
    print(f"Output: {output_path}")
    print(f"Duration: {final_dur:.1f}s | Size: {final_size:.1f}MB | 1080x1920")
    print(f"{'='*50}")

    import shutil as _sh
    _sh.rmtree(work_dir, ignore_errors=True)
    return output_path

def download_pexels_image(query: str, output_path: str, api_key: str) -> str | None:
    """Download stock image from Pexels."""
    try:
        url = f"https://api.pexels.com/v1/search?query={urllib.parse.quote(query)}&per_page=3&orientation=landscape"
        req = urllib.request.Request(url, headers={"Authorization": api_key})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        if not data.get("photos"):
            return None
        photo = data["photos"][0]
        urllib.request.urlretrieve(photo["src"]["large"], output_path)
        return output_path
    except Exception as e:
        print(f"  [warn] Pexels image failed for '{query}': {e}", file=sys.stderr)
        return None


def make_segment_video(
    audio_path: str, visual_path: str | None, output_path: str,
    width: int = 1920, height: int = 1080, fps: int = 30,
) -> str:
    """Create a video segment from audio + visual."""
    duration = get_audio_duration(audio_path) + 0.3

    # Common audio settings to ensure concat compatibility
    audio_args = ["-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2"]

    if visual_path and os.path.exists(visual_path):
        ext = Path(visual_path).suffix.lower()
        if ext in (".mp4", ".mov", ".webm"):
            cmd = [
                FFMPEG, "-y", "-stream_loop", "-1", "-i", visual_path, "-i", audio_path,
                "-t", str(duration),
                "-vf", f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                *audio_args, "-shortest", "-pix_fmt", "yuv420p",
                output_path,
            ]
        else:
            total_frames = int(duration * fps)
            cmd = [
                FFMPEG, "-y", "-loop", "1", "-i", visual_path, "-i", audio_path,
                "-t", str(duration),
                "-vf", f"zoompan=z='min(zoom+0.0008,1.3)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps}",
                "-c:v", "libx264", "-preset", "fast", "-crf", "23",
                *audio_args, "-shortest", "-pix_fmt", "yuv420p",
                output_path,
            ]
    else:
        # Fallback: black background + audio
        cmd = [
            FFMPEG, "-y",
            "-f", "lavfi", "-i", f"color=c=0x1a1a2e:s={width}x{height}:d={duration}:r={fps}",
            "-i", audio_path,
            "-vf", f"fps={fps},fade=in:0:{fps},fade=out={int((duration-0.5)*fps)}:{fps//2}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            *audio_args, "-shortest", "-pix_fmt", "yuv420p",
            output_path,
        ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  [warn] FFmpeg segment failed: {result.stderr[-200:]}", file=sys.stderr)
    return output_path


def concat_videos(segment_paths: list[str], output_path: str) -> str:
    """Concatenate video segments."""
    concat_file = output_path + ".concat.txt"
    with open(concat_file, "w") as f:
        for p in segment_paths:
            f.write(f"file '{p}'\n")
    cmd = [
        FFMPEG, "-y", "-f", "concat", "-safe", "0", "-i", concat_file,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
        "-pix_fmt", "yuv420p",
        output_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"  [error] Concat failed: {result.stderr[-300:]}", file=sys.stderr)
    os.remove(concat_file)
    return output_path


def burn_subtitles(input_path: str, srt_path: str, output_path: str, font_size: int = 42) -> str:
    """Burn SRT subtitles into video."""
    srt_escaped = srt_path.replace("'", "'\\''").replace(":", "\\:")
    cmd = [
        FFMPEG, "-y", "-i", input_path,
        "-vf", (
            f"subtitles='{srt_escaped}'"
            f":force_style='FontName=PingFang SC,FontSize={font_size},"
            f"PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            f"Outline=2,Shadow=1,MarginV=60'"
        ),
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-c:a", "copy", output_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        subprocess.run(["cp", input_path, output_path], capture_output=True)
    return output_path


def mix_bgm(video_path: str, music_path: str, output_path: str, volume: float = 0.15) -> str:
    """Mix background music."""
    cmd = [
        FFMPEG, "-y", "-i", video_path, "-stream_loop", "-1", "-i", music_path,
        "-filter_complex", f"[1:a]volume={volume}[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=3[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest",
        output_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        subprocess.run(["cp", video_path, output_path], capture_output=True)
    return output_path


async def run_pipeline(config: dict) -> str:
    """Full text-to-video pipeline."""
    # v4 模板/色系模式: 跳过 TTS→Pexels→segments 流程, 直接 canvas + audio
    # dispatch 条件: template != "none" 或 palette != "default" (任一激活就走模板模式)
    template = config.get("template")
    palette = config.get("palette", "default")
    if (template and template != "none") or (palette and palette != "default"):
        return await _run_template_mode(config)

    work_dir = tempfile.mkdtemp(prefix="dujia_")
    print(f"[Pipeline] Working dir: {work_dir}")

    text = config["text"]
    voice = config.get("voice", DEFAULT_VOICE)
    orientation = config.get("orientation", "landscape")
    output_path = os.path.abspath(config.get("output", "output.mp4"))
    bgm_path = config.get("bgm")
    bgm_volume = config.get("bgm_volume", 0.15)
    pexels_key = config.get("pexels_api_key") or os.environ.get("PEXELS_API_KEY")
    visual_source = config.get("visual_source", "text_only")
    image_dir = config.get("image_dir")
    title = config.get("title", "")
    add_intro_flag = config.get("add_intro", False)
    add_outro_flag = config.get("add_outro", False)
    width, height = RESOLUTIONS.get(orientation, RESOLUTIONS["landscape"])
    fps = DEFAULT_FPS

    # Step 1: Split text
    print("[Step 1/6] Splitting text...")
    segments = split_text_to_segments(text)
    print(f"  → {len(segments)} segments")

    # Step 2: Generate TTS per segment (separate instances, reliable)
    print("[Step 2/6] Generating TTS audio...")
    seg_audios: list[str] = []
    seg_durations: list[float] = []
    for i, seg in enumerate(segments):
        seg_audio = os.path.join(work_dir, f"seg_{i:03d}.mp3")
        try:
            await tts_generate(seg, voice, seg_audio)
        except Exception:
            # Retry with slight modification if empty segment fails
            await tts_generate(seg + " ", voice, seg_audio)
        dur = get_audio_duration(seg_audio)
        seg_durations.append(dur)
        seg_audios.append(seg_audio)
        print(f"  → Seg {i+1}: {dur:.1f}s — {seg[:30]}...")

    total_duration = sum(seg_durations)
    print(f"  → Total audio: {total_duration:.1f}s")

    # Step 3: Prepare visuals per segment
    print("[Step 3/6] Generating content-aware visuals...")
    # Import visual generator
    sys.path.insert(0, os.path.dirname(__file__))
    from visual_generator import generate_visual_for_segment

    seg_visuals: list[str | None] = []
    if image_dir and os.path.isdir(image_dir):
        images = sorted(Path(image_dir).glob("*"))
        for i in range(len(segments)):
            seg_visuals.append(str(images[i]) if i < len(images) else None)
    else:
        for i, seg in enumerate(segments):
            img_path = os.path.join(work_dir, f"seg_{i:03d}_visual.png")
            generate_visual_for_segment(seg, i, img_path, width, height)
            seg_visuals.append(img_path)

    # Step 4: Create video segments
    print("[Step 4/6] Compositing video segments...")
    seg_videos: list[str] = []
    for i in range(len(segments)):
        seg_video = os.path.join(work_dir, f"seg_{i:03d}.mp4")
        make_segment_video(seg_audios[i], seg_visuals[i], seg_video, width, height, fps)
        seg_videos.append(seg_video)
        print(f"  → {i+1}/{len(segments)} done")

    # Step 5: Assemble + subtitles
    print("[Step 5/6] Assembling final video...")
    all_parts: list[str] = []

    # Intro card (with silent audio track so concat doesn't lose audio)
    if add_intro_flag and title:
        intro_bg = os.path.join(work_dir, "intro_card.png")
        create_text_card(intro_bg, title, width, height, "#0f0f23", "#ffffff")
        intro_video = os.path.join(work_dir, "intro.mp4")
        subprocess.run([
            FFMPEG, "-y", "-loop", "1", "-i", intro_bg, "-t", "3",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "3",
            "-vf", f"fps={fps},fade=in:0:{fps},fade=out:{fps*2}:{fps//2}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-pix_fmt", "yuv420p", "-shortest", intro_video,
        ], capture_output=True, text=True)
        all_parts.append(intro_video)

    all_parts.extend(seg_videos)

    # Outro card (with silent audio)
    if add_outro_flag:
        outro_bg = os.path.join(work_dir, "outro_card.png")
        create_text_card(outro_bg, "感谢观看", width, height, "#0f0f23", "#ffffff")
        outro_video = os.path.join(work_dir, "outro.mp4")
        subprocess.run([
            FFMPEG, "-y", "-loop", "1", "-i", outro_bg, "-t", "2",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "2",
            "-vf", f"fps={fps},fade=in:0:{fps},fade=out={fps}:{fps//2}",
            "-c:v", "libx264", "-preset", "fast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-pix_fmt", "yuv420p", "-shortest", outro_video,
        ], capture_output=True, text=True)
        all_parts.append(outro_video)

    concat_path = os.path.join(work_dir, "concat.mp4")
    concat_videos(all_parts, concat_path)

    # Generate SRT from segment durations
    srt_path = os.path.join(work_dir, "subtitles.srt")
    offset = 3.0 if (add_intro_flag and title) else 0.0
    srt_entries: list[str] = []
    for i, seg in enumerate(segments):
        start = offset
        end = offset + seg_durations[i]
        srt_entries.append(f"{i+1}\n{fmt_srt_time(start)} --> {fmt_srt_time(end)}\n{seg}\n")
        offset = end
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_entries))

    subtitled = os.path.join(work_dir, "subtitled.mp4")
    burn_subtitles(concat_path, srt_path, subtitled)

    # Step 6: BGM + export
    print("[Step 6/6] Exporting...")
    if bgm_path and os.path.exists(bgm_path):
        mix_bgm(subtitled, bgm_path, output_path, bgm_volume)
    else:
        subprocess.run(["cp", subtitled, output_path], capture_output=True)

    final_dur = get_audio_duration(output_path)
    final_size = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\n{'='*50}")
    print(f"Output: {output_path}")
    print(f"Duration: {final_dur:.1f}s | Size: {final_size:.1f}MB | {width}x{height}")
    print(f"{'='*50}")

    import shutil
    shutil.rmtree(work_dir, ignore_errors=True)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Text-to-Video Pipeline")
    parser.add_argument("--text", "-t", help="Input text")
    parser.add_argument("--script", "-s", help="JSON config file")
    parser.add_argument("--output", "-o", default="output.mp4")
    parser.add_argument("--voice", "-v", default=DEFAULT_VOICE)
    parser.add_argument("--orientation", choices=["landscape", "vertical", "square"], default="vertical")
    parser.add_argument("--bgm", help="Background music file")
    parser.add_argument("--bgm-volume", type=float, default=0.15)
    parser.add_argument("--title", help="Intro title")
    parser.add_argument("--add-intro", action="store_true")
    parser.add_argument("--add-outro", action="store_true")
    parser.add_argument("--visual-source", choices=["auto", "pexels", "text_only", "images"], default="text_only")
    parser.add_argument("--image-dir", help="Directory of images")
    parser.add_argument("--pexels-key", help="Pexels API key")
    # v4 4 模板 + 副标题 + 固定时长
    parser.add_argument("--template", choices=["none"] + list(TEMPLATES.keys()),
                        default="none", help="v4 4 度加深色模板 (默认 none)")
    parser.add_argument("--palette", choices=["default", "gold", "blue", "green", "purple", "mono"],
                        default="default",
                        help="v4 5 色系 (default=用模板自带色, 其它覆盖渐变+网格+文字)")
    parser.add_argument("--subtitle", help="副标题 (放上 1/3 窄边)")
    parser.add_argument("--duration", type=float, default=None,
                        help="视频时长 (秒); 模板模式下使用")
    parser.add_argument("--list-voices", action="store_true")

    args = parser.parse_args()

    if args.list_voices:
        print("Male:", ", ".join(MALE_VOICES))
        print("Female:", ", ".join(FEMALE_VOICES))
        return

    if args.script:
        with open(args.script, encoding="utf-8") as f:
            config = json.load(f)
    elif args.text:
        config = {
            "text": args.text, "voice": args.voice, "orientation": args.orientation,
            "output": args.output, "bgm": args.bgm, "bgm_volume": args.bgm_volume,
            "title": args.title, "add_intro": args.add_intro, "add_outro": args.add_outro,
            "visual_source": args.visual_source, "image_dir": args.image_dir,
            "pexels_api_key": args.pexels_key,
            "template": args.template, "subtitle": args.subtitle, "duration": args.duration,
            "palette": args.palette,
        }
    else:
        parser.print_help()
        sys.exit(1)

    asyncio.run(run_pipeline(config))


if __name__ == "__main__":
    main()
