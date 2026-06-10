#!/usr/bin/env python3
"""v6_layered_video — 5 层独立 i2i + TTS + ffmpeg → 1080x1920 mp4 竖版视频

v6 v9 5 层架构:
  Layer 1: 底片 (1080x1920 全画布, 最深底色)
  Layer 2: 主题上 1/3 (top, 1080x640, 装饰/标题区)
  Layer 3: 视频中 1/3 (mid, 1080x640, 主视觉内容)
  Layer 4: 主题下 1/3 (bot, 1080x640, 装饰/字幕区)
  Layer 5: 烧字 (PIL 独立层, 标题/副标题/字幕)
+ TTS (edge-tts → mp3)
+ ffmpeg: 静态图 loop 9s + TTS 音频 + 字幕烧 → mp4

5 palette: blue / gold / purple / green / mono
字幕修复: 26pt + 10 字符换行 (v6 v8.1 验证过)

Usage:
  # 1 段 blue + 1 句文案
  python v6_layered_video.py \\
    --text "今天我们用一本书的时间,重新理解现代性究竟是什么。21世纪的世界正在撕裂。" \\
    --title "今天我们用一本书的时间,重新理解现代性究竟是什么" \\
    --subtitle "21世纪的世界正在撕裂" \\
    --palette blue \\
    --output /tmp/v6_layered_blue.mp4

  # 5 套批量
  for p in blue gold purple green mono; do
    python v6_layered_video.py --text "..." --palette $p --output /tmp/v6_${p}.mp4
  done

  # 跳过 TTS (用静音视频, 测试 i2i + 烧字)
  python v6_layered_video.py --text "" --palette blue --output /tmp/v6_silent.mp4
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# 复用 v6_layered_i2i 的核心 (call_i2i / download_image / burn_chinese_text / PALETTES)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from v6_layered_i2i import (
    PALETTES, call_i2i, download_image,
    burn_chinese_text, DEFAULT_REFERENCE, DEFAULT_FONT_PATH,
)


def make_background_layer(palette: str, width: int = 1080, height: int = 1920) -> Image.Image:
    """Layer 1: 底片 (按 palette 调色板的最深色, 整张 1080x1920)."""
    bg_rgb = {
        "blue":   (6, 10, 22),    # bot_bot
        "gold":   (10, 14, 22),    # bot_bot (暖金用更深的暖色调)
        "purple": (10, 6, 18),
        "green":  (6, 12, 10),
        "mono":   (6, 6, 8),
    }
    rgb = bg_rgb.get(palette, (6, 10, 22))
    return Image.new("RGB", (width, height), rgb)


def tts_generate(text: str, output_mp3: str, voice: str = "zh-CN-YunxiNeural",
                 max_retries: int = 3) -> str:
    """调 edge-tts 生成中文 TTS 音频. 失败返回 None."""
    try:
        import edge_tts
    except ImportError:
        print(f"  [warn] edge_tts not installed, 跳过 TTS (用静音视频)", file=sys.stderr)
        return None

    for attempt in range(max_retries):
        try:
            async def _gen():
                communicate = edge_tts.Communicate(text, voice)
                await communicate.save(output_mp3)
            import asyncio
            asyncio.run(_gen())
            if os.path.exists(output_mp3) and os.path.getsize(output_mp3) > 1024:
                return output_mp3
            raise RuntimeError(f"TTS output too small: {output_mp3}")
        except Exception as e:
            if attempt < max_retries - 1:
                wait = 3 * (attempt + 1)
                print(f"  [retry {attempt+1}/{max_retries}] TTS: {type(e).__name__}: {e}, wait {wait}s", file=sys.stderr)
                time.sleep(wait)
            else:
                print(f"  [warn] TTS 失败 {max_retries} 次: {e}", file=sys.stderr)
                return None
    return None


def get_audio_duration(mp3_path: str) -> float:
    """用 ffprobe 获取音频时长 (秒)."""
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", mp3_path],
            capture_output=True, text=True, timeout=10,
        )
        return float(result.stdout.strip())
    except Exception as e:
        print(f"  [warn] ffprobe 失败: {e}", file=sys.stderr)
        return 9.0  # fallback 9s


def ffmpeg_assemble(static_jpg: str, audio_mp3: str | None, output_mp4: str,
                    duration: float = 9.0) -> str:
    """ffmpeg 拼装: 静态图 loop + 音频 → mp4 (CBR 6M 码率, h264 + aac)."""
    # 准备音频 (TTS 失败用静音)
    if audio_mp3 and os.path.exists(audio_mp3):
        # 用 anullsrc 兜底补足时长
        audio_input = ["-i", audio_mp3]
        # TTS 短于 9s 时, 用 -t 9 截断或 -shortest 用最短
    else:
        # 用 lavfi anullsrc 静音 + duration 9s
        audio_input = ["-f", "lavfi", "-i", f"anullsrc=channel_layout=stereo:sample_rate=44100:duration={duration}"]

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", static_jpg,
        *audio_input,
        "-t", str(duration),
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-b:v", "6M",
        "-minrate", "5M",
        "-maxrate", "8M",
        "-bufsize", "12M",
        "-x264-params", "nal-hrd=cbr:force-cfr=1",
        "-strict", "unofficial",
        "-fflags", "+genpts",
        "-shortest",
        output_mp4,
    ]
    print(f"  ffmpeg cmd: {' '.join(cmd[:6])}...")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(f"  [error] ffmpeg 失败: {result.stderr[-500:]}", file=sys.stderr)
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-200:]}")
    return output_mp4


def main() -> int:
    parser = argparse.ArgumentParser(description="v6 v9 5 层独立 i2i + TTS + ffmpeg → 1080x1920 mp4")
    parser.add_argument("--text", default="",
                        help="TTS 文本 (留空=用静音视频)")
    parser.add_argument("--title", default="今天我们用一本书的时间,重新理解现代性究竟是什么",
                        help="主标题 (上 1/3 顶部)")
    parser.add_argument("--subtitle", default="21世纪的世界正在撕裂",
                        help="副标题 (主标题下方)")
    parser.add_argument("--caption", default="",
                        help="字幕 (下 1/3 居中 y=1336, 留空=默认用 title+subtitle 拼接)")
    parser.add_argument("--palette", choices=list(PALETTES.keys()), default="blue",
                        help="5 色系")
    parser.add_argument("--reference", default=DEFAULT_REFERENCE,
                        help="i2i reference 图 (默认 v4_t100)")
    parser.add_argument("--output", "-o", required=True, help="输出 mp4 路径")
    parser.add_argument("--voice", default="zh-CN-YunxiNeural",
                        help="TTS 音色 (默认 zh-CN-YunxiNeural 男声)")
    parser.add_argument("--duration", type=float, default=9.0,
                        help="视频时长 (秒, 默认 9)")
    parser.add_argument("--keep-temp", action="store_true", help="保留临时文件")
    args = parser.parse_args()

    pal = PALETTES[args.palette]
    print(f"=== v6 v9 5 层独立 i2i + TTS + ffmpeg: palette={args.palette} ({pal['label']}) ===")

    work_dir = tempfile.mkdtemp(prefix=f"v6_v9_{args.palette}_")
    print(f"  work_dir: {work_dir}")

    # 0. 默认 caption = title + subtitle (如果 caption 空)
    if not args.caption:
        args.caption = args.title + "。" + args.subtitle + "。"

    # 1. 加载 reference
    print(f"\n[1/7] 加载 reference: {args.reference}")
    with open(args.reference, "rb") as f:
        ref_b64 = base64.b64encode(f.read()).decode()
    print(f"  ✓ {len(ref_b64)//1024} KB base64")

    # 2. 3 层独立 i2i (top/mid/bot, 16:9)
    print(f"\n[2/7] 3 层 i2i (16:9, palette={args.palette})")
    layer_urls = {}
    for layer_name in ("top", "mid", "bot"):
        prompt_key = f"{layer_name}_prompt"
        url = call_i2i(pal[prompt_key], ref_b64, aspect_ratio="16:9")
        layer_urls[layer_name] = url
        print(f"  ✓ {layer_name} OK")

    # 3. 下载 3 张 layer
    print(f"\n[3/7] 下载 3 张 layer")
    layer_imgs = {}
    for layer_name in ("top", "mid", "bot"):
        layer_path = f"{work_dir}/layer_{layer_name}.jpg"
        download_image(layer_urls[layer_name], layer_path)
        layer_imgs[layer_name] = Image.open(layer_path).convert("RGB").resize((1080, 640), Image.LANCZOS)
        print(f"  ✓ {layer_name} ({os.path.getsize(layer_path)//1024} KB)")

    # 4. 合成 5 层画布: 底片 + top + mid + bot = 1080x1920
    print(f"\n[4/7] PIL 合成 5 层 (底片 + 3 layer + 烧字)")
    canvas = make_background_layer(args.palette, 1080, 1920)  # Layer 1: 底片
    canvas.paste(layer_imgs["top"], (0, 0))      # Layer 2: top y=0
    canvas.paste(layer_imgs["mid"], (0, 640))     # Layer 3: mid y=640
    canvas.paste(layer_imgs["bot"], (0, 1280))    # Layer 4: bot y=1280
    # Layer 5: 烧字 (独立 layer)
    canvas = burn_chinese_text(
        canvas, title=args.title, subtitle=args.subtitle, caption=args.caption,
        title_size=60, caption_size=44, caption_max_chars=10,
    )
    static_jpg = f"{work_dir}/static.jpg"
    canvas.save(static_jpg, quality=92)
    print(f"  ✓ {static_jpg} ({os.path.getsize(static_jpg)//1024} KB)")

    # 5. TTS 生成
    print(f"\n[5/7] TTS: {args.text[:40]}...")
    tts_mp3 = None
    if args.text:
        tts_mp3 = tts_generate(args.text, f"{work_dir}/tts.mp3", voice=args.voice)
        if tts_mp3:
            tts_dur = get_audio_duration(tts_mp3)
            print(f"  ✓ TTS OK ({tts_dur:.1f}s)")
        else:
            print(f"  [warn] TTS 失败, 用静音视频 ({args.duration}s)")
    else:
        print(f"  [info] 跳过 TTS (text 为空), 用静音视频 ({args.duration}s)")

    # 6. ffmpeg 拼装
    print(f"\n[6/7] ffmpeg 拼装 ({args.duration}s mp4)")
    output_mp4 = os.path.abspath(args.output)
    ffmpeg_assemble(static_jpg, tts_mp3, output_mp4, duration=args.duration)
    size_mb = os.path.getsize(output_mp4) / (1024 * 1024)
    print(f"  ✓ {output_mp4} ({size_mb:.1f} MB)")

    # 7. 清理
    if not args.keep_temp:
        import shutil
        shutil.rmtree(work_dir, ignore_errors=True)
    print(f"\n=== 完成: {output_mp4} ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
