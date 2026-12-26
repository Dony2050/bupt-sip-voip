#!/usr/bin/env python3
"""Generate the bundled test animation, or transcode a local movie to MJPEG.

Example: python scripts/make_studio_video.py --input movie.mp4 --output custom.mjpg
"""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT_MP4 = ROOT / "demo/bupt_studio_cam.mp4"
OUT_MJPG = ROOT / "client/resources/video/studio_loop.mjpg"
PREVIEW_DIR = ROOT / "demo/studio_preview"

W, H = 640, 480
SW, SH = W * 2, H * 2  # 2x supersampling for silky anti-aliased ribbons & text
FPS = 24
NUM_FRAMES = 120  # 5.0 seconds seamless periodic loop


def find_font(size: int, bold: bool = False):
    candidates = [
        os.path.join(os.getenv("WINDIR", "C:/Windows"), "Fonts", "msyhbd.ttc" if bold else "msyh.ttc"),
        "/usr/share/fonts/opentype/noto/NotoSansCJK-" + ("Bold" if bold else "Regular") + ".ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                idx = 2 if (bold and path.endswith("PingFang.ttc")) else 0
                return ImageFont.truetype(path, size=size, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(path, size=size)
                except Exception:
                    pass
    raise SystemExit("Install a CJK font such as Noto Sans CJK before rendering the bundled loop")


def build_static_title_layer() -> Image.Image:
    """Clean, minimal centered typography (edges stay completely clear of Qt HUD pills)."""
    overlay = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    font_brand = find_font(58, bold=True)
    font_sub = find_font(24, bold=False)
    font_tag = find_font(18, bold=False)

    # Soft translucent dark glass card behind title for crisp readability
    card_w, card_h = 560, 174
    cx0 = (SW - card_w) // 2
    cy0 = 210
    draw.rounded_rectangle(
        [cx0, cy0, cx0 + card_w, cy0 + card_h],
        radius=28,
        fill=(6, 15, 32, 118),
        outline=(147, 197, 253, 56),
        width=2,
    )

    title_text = "BUPT-SipPhone"
    tb = draw.textbbox((0, 0), title_text, font=font_brand)
    tw = tb[2] - tb[0]
    tx = (SW - tw) // 2
    ty = cy0 + 22
    draw.text((tx, ty + 3), title_text, font=font_brand, fill=(2, 8, 22, 180))
    draw.text((tx, ty), title_text, font=font_brand, fill=(248, 251, 255, 250))

    sub_text = "北京邮电大学 · 实时音视频通信测试通道"
    sb = draw.textbbox((0, 0), sub_text, font=font_sub)
    sub_w = sb[2] - sb[0]
    sx = (SW - sub_w) // 2
    sy = ty + 78
    draw.text((sx, sy + 2), sub_text, font=font_sub, fill=(2, 8, 22, 160))
    draw.text((sx, sy), sub_text, font=font_sub, fill=(196, 224, 252, 238))

    tag_text = "BUPT STUDIO CAM  ·  H.264 / VP8  ·  640×480"
    gb = draw.textbbox((0, 0), tag_text, font=font_tag)
    gw = gb[2] - gb[0]
    gx = (SW - gw) // 2
    gy = sy + 36
    draw.text((gx, gy), tag_text, font=font_tag, fill=(125, 211, 252, 195))

    return overlay.resize((W, H), Image.Resampling.LANCZOS)


def generate_procedural_frames() -> list[Image.Image]:
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)

    # Deep cinema vignette so center-lower waves pop dramatically
    dx = (X - 0.5) * 1.25
    dy = (Y - 0.48) * 1.25
    vignette = np.clip(1.0 - 0.48 * (dx * dx + dy * dy), 0.48, 1.0)

    # Subtle radial ambient glow behind center card
    center_halo = np.exp(-(((X - 0.5) * 1.35) ** 2 + ((Y - 0.34) * 1.65) ** 2) / 0.14)

    # Deterministic bokeh particles & gentle starlight dust (periodic loop)
    rng = np.random.default_rng(2026)
    n_bokeh = 34
    bk_x0 = rng.uniform(0.04, 0.96, n_bokeh)
    bk_y0 = rng.uniform(0.0, 1.0, n_bokeh)
    bk_r = rng.uniform(4.0, 28.0, n_bokeh)
    bk_speed = rng.choice([1.0, 2.0], size=n_bokeh, p=[0.72, 0.28])
    bk_sway = rng.uniform(0.010, 0.028, n_bokeh)
    bk_phase = rng.uniform(0.0, 2.0 * math.pi, n_bokeh)
    bk_alpha = rng.uniform(0.08, 0.24, n_bokeh)
    bk_tint = rng.choice([0, 1, 2, 3], size=n_bokeh)
    bk_colors = [
        (56, 189, 248),   # sky cyan
        (96, 165, 250),   # cobalt
        (45, 212, 191),   # soft teal
        (165, 180, 252),  # pearl indigo
    ]

    title_layer = build_static_title_layer()

    # 2x supersampled wave grid
    wave_xs = np.linspace(56.0, SW - 56.0, 280, dtype=np.float32)
    wave_u = (wave_xs - 56.0) / (SW - 112.0)
    envelope = np.maximum(0.0, np.sin(math.pi * wave_u)) ** 1.85

    frames: list[Image.Image] = []
    for fi in range(NUM_FRAMES):
        tau = 2.0 * math.pi * fi / NUM_FRAMES

        # 1. Moody, sculpted velvety sapphire-obsidian silk aurora (Apple Sequoia dark silk vibe)
        u = X * 2.5 + 0.28 * np.sin(Y * 3.4 + tau)
        v = Y * 2.2 + 0.24 * np.cos(X * 2.9 - tau)

        # Sculpted narrow diagonal silk folds (rich dark troughs + luminous silk ridges!)
        fold1 = np.exp(-((Y - (0.28 + 0.14 * np.sin(u * 1.25 + tau) + 0.05 * np.cos(u * 2.5 - tau))) ** 2) / 0.022)
        fold2 = np.exp(-((Y - (0.64 + 0.12 * np.cos(u * 1.10 - tau) + 0.05 * np.sin(v * 2.1 + tau))) ** 2) / 0.028)
        fold3 = np.exp(-((Y - (0.46 + 0.11 * np.sin(X * 3.6 - tau + 1.1))) ** 2) / 0.018)

        shimmer = 0.5 + 0.5 * np.sin(X * 3.2 + Y * 2.2 + tau)
        shimmer2 = 0.5 + 0.5 * np.cos(X * 2.4 - Y * 3.0 - tau)

        # Deep obsidian-navy base (velvety dark so glow pops!)
        r = 4.0 + 6.0 * (1.0 - Y)
        g = 10.0 + 14.0 * (1.0 - Y)
        b = 24.0 + 26.0 * (1.0 - Y)

        # Fold 1: Deep royal cobalt -> luminous sky ridge
        r += fold1 * (12.0 + 24.0 * shimmer)
        g += fold1 * (44.0 + 58.0 * shimmer)
        b += fold1 * (112.0 + 82.0 * shimmer)

        # Fold 2: Deep ocean teal -> glacial aqua
        r += fold2 * (10.0 + 16.0 * shimmer2)
        g += fold2 * (56.0 + 52.0 * shimmer2)
        b += fold2 * (88.0 + 62.0 * shimmer2)

        # Fold 3: Refined amethyst-indigo silk highlight
        r += fold3 * (34.0 + 26.0 * shimmer)
        g += fold3 * (32.0 + 28.0 * shimmer)
        b += fold3 * (96.0 + 54.0 * shimmer)

        # Gentle breathing aura behind center branding
        breath = 0.78 + 0.22 * math.sin(tau)
        r += center_halo * 10.0 * breath
        g += center_halo * 26.0 * breath
        b += center_halo * 52.0 * breath

        r = np.clip(r * vignette, 0, 255).astype(np.uint8)
        g = np.clip(g * vignette, 0, 255).astype(np.uint8)
        b = np.clip(b * vignette, 0, 255).astype(np.uint8)
        canvas = Image.fromarray(np.stack([r, g, b], axis=-1), mode="RGB").convert("RGBA")

        # 2. Creamy floating bokeh + fine luminous specks
        bokeh_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        bdraw = ImageDraw.Draw(bokeh_layer)
        frac = fi / NUM_FRAMES
        for k in range(n_bokeh):
            bx = bk_x0[k] + bk_sway[k] * math.sin(tau + bk_phase[k])
            by = (bk_y0[k] - bk_speed[k] * frac) % 1.0
            edge_fade = math.sin(math.pi * by) ** 0.85
            a = int(255 * bk_alpha[k] * edge_fade * (0.72 + 0.28 * math.sin(tau * 2 + bk_phase[k])))
            if a <= 3:
                continue
            cx, cy = bx * W, by * H
            rad = bk_r[k]
            bdraw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=bk_colors[bk_tint[k]] + (a,))
        bokeh_layer = bokeh_layer.filter(ImageFilter.GaussianBlur(radius=7.5))
        canvas = Image.alpha_composite(canvas, bokeh_layer)

        # 3. 2x SUPERSAMPLED silky glowing fluid soundwaves + subtle breathing concentric rings
        wave_glow_2x = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        wave_core_2x = Image.new("RGBA", (SW, SH), (0, 0, 0, 0))
        wg = ImageDraw.Draw(wave_glow_2x)
        wc = ImageDraw.Draw(wave_core_2x)

        # Delicate breathing circular acoustic pulse rings centered behind the studio badge
        ring_cx, ring_cy = SW // 2, 297
        for ri in range(3):
            p = (frac + ri / 3.0) % 1.0
            rad_x = 180 + p * 300
            rad_y = 78 + p * 145
            ring_alpha = int(52 * (math.sin(math.pi * p) ** 1.4))
            if ring_alpha > 2:
                wg.ellipse(
                    [ring_cx - rad_x, ring_cy - rad_y, ring_cx + rad_x, ring_cy + rad_y],
                    outline=(125, 211, 252, ring_alpha),
                    width=3,
                )

        base_y = 696.0
        # Soft luminous axis line
        wg.line([(96, int(base_y)), (SW - 96, int(base_y))], fill=(96, 165, 250, 75), width=4)

        ribbon_specs = [
            # (amp1, f1, dir1, amp2, f2, dir2, phase, glow_col, core_col, fill_col, core_w)
            (74.0, 2.0,  1.0, 30.0, 4.0, -1.0, 0.0, (56, 189, 248, 200),  (224, 247, 255, 250), (56, 189, 248, 34), 5),
            (58.0, 3.0, -1.0, 24.0, 2.0,  1.0, 1.3, (45, 212, 191, 185),  (204, 251, 241, 235), (45, 212, 191, 28), 4),
            (46.0, 2.0,  1.0, 20.0, 5.0,  1.0, 2.5, (129, 140, 248, 175), (224, 231, 255, 225), (99, 102, 241, 24), 4),
            (32.0, 4.0, -1.0, 14.0, 3.0,  1.0, 3.8, (96, 165, 250, 150),  (219, 234, 254, 195), (59, 130, 246, 18), 3),
        ]

        for amp1, f1, d1, amp2, f2, d2, ph, gcol, ccol, fcol, cw in ribbon_specs:
            mod = 0.80 + 0.20 * math.sin(tau + ph)
            wy = base_y - mod * envelope * (
                amp1 * np.sin(wave_u * 2.0 * math.pi * f1 + d1 * tau + ph)
                + amp2 * np.sin(wave_u * 2.0 * math.pi * f2 + d2 * tau * 2.0 + ph * 0.7)
            )
            pts = list(zip(wave_xs.tolist(), wy.tolist()))
            poly = [(float(wave_xs[0]), base_y)] + pts + [(float(wave_xs[-1]), base_y)]
            wg.polygon(poly, fill=fcol)
            wg.line(pts, fill=gcol, width=cw + 9, joint="curve")
            wc.line(pts, fill=ccol, width=cw, joint="curve")

            # Subtle mirror reflection shimmer below baseline for primary wave
            if ph == 0.0:
                wy_ref = base_y + 0.36 * (base_y - wy)
                pts_ref = list(zip(wave_xs.tolist(), wy_ref.tolist()))
                wg.line(pts_ref, fill=(56, 189, 248, 52), width=5, joint="curve")

        # Luminous rider orb gliding along the primary wave
        rider_idx = int((0.14 + 0.72 * (0.5 - 0.5 * math.cos(tau))) * (len(wave_xs) - 1))
        rx = float(wave_xs[rider_idx])
        rmod = 0.80 + 0.20 * math.sin(tau)
        ry = float(
            base_y
            - rmod
            * envelope[rider_idx]
            * (74.0 * math.sin(wave_u[rider_idx] * 4.0 * math.pi + tau)
               + 30.0 * math.sin(wave_u[rider_idx] * 8.0 * math.pi - 2.0 * tau))
        )
        wg.ellipse([rx - 28, ry - 28, rx + 28, ry + 28], fill=(56, 189, 248, 210))
        wc.ellipse([rx - 8, ry - 8, rx + 8, ry + 8], fill=(255, 255, 255, 255))

        # Blur glow & downsample both 2x layers via Lanczos -> zero aliasing!
        wave_glow_1x = wave_glow_2x.filter(ImageFilter.GaussianBlur(radius=9.5)).resize((W, H), Image.Resampling.LANCZOS)
        wave_core_1x = wave_core_2x.resize((W, H), Image.Resampling.LANCZOS)

        canvas = Image.alpha_composite(canvas, wave_glow_1x)
        canvas = Image.alpha_composite(canvas, wave_core_1x)

        # 4. Crisp 2x supersampled centered glassmorphism title card
        canvas = Image.alpha_composite(canvas, title_layer)

        frames.append(canvas.convert("RGB"))
    return frames


def validate_output(clip: Path):
    if not 0 < clip.stat().st_size <= 64 * 1024 * 1024:
        raise ValueError("Expected a non-empty MJPEG clip no larger than 64 MiB")
    data = clip.read_bytes()
    count = data.count(b"\xff\xd8")
    if not 1 <= count <= 12 * FPS or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("No complete MJPEG loop in the output")
    return count


def encode(ffmpeg: str, source: Path | None, output: Path, seconds: float):
    output.parent.mkdir(exist_ok=True, parents=True)
    command = [ffmpeg, "-nostdin", "-v", "error", "-y"]
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="studio-") as tmp:
        clip = Path(tmp) / "clip.mjpg"
        if source:
            subprocess.run(command + ["-i", str(source), "-t", str(seconds), "-map", "0:v:0", "-an",
                "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1",
                "-q:v", "5", "-f", "mjpeg", str(clip)], check=True)
        else:
            frames = generate_procedural_frames()
            with clip.open("wb") as f:
                for frame in frames:
                    frame.save(f, format="JPEG", quality=86, subsampling=1, optimize=True)
            PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
            for idx in (0, len(frames) // 3, 2 * len(frames) // 3):
                frames[idx].save(PREVIEW_DIR / f"frame_{idx:03d}.png")
            OUT_MP4.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=OUT_MP4.parent, prefix="studio-") as mp4_tmp:
                mp4 = Path(mp4_tmp) / OUT_MP4.name
                subprocess.run(command + ["-f", "mjpeg", "-framerate", str(FPS), "-i", str(clip),
                    "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(mp4)], check=True)
                mp4.replace(OUT_MP4)
        count = validate_output(clip)
        clip.replace(output)
        print(f"{output} ({output.stat().st_size:,} bytes, {count} frames at {FPS} fps)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="Optional local movie with a video stream")
    parser.add_argument("--output", type=Path, default=OUT_MJPG, help="Destination .mjpg (default Qt resource)")
    parser.add_argument("--seconds", type=float, default=6.0, help="Clip duration with --input, up to 12 s")
    args = parser.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        parser.error("ffmpeg must be on PATH")
    if args.output.suffix.lower() not in (".mjpg", ".mjpeg"):
        parser.error("Expected a .mjpg or .mjpeg output path")
    if args.input and (not args.input.is_file() or args.input.resolve() == args.output.resolve()):
        parser.error("Input must be an existing movie distinct from the output")
    if not 1 / FPS <= args.seconds <= 12:
        parser.error(f"--seconds must be between {1 / FPS:g} and 12")
    try:
        encode(ffmpeg, args.input.resolve() if args.input else None, args.output.resolve(), args.seconds)
    except (OSError, subprocess.CalledProcessError, ValueError) as exc:
        parser.exit(1, f"Could not create Studio Cam clip: {exc}\n")


if __name__ == "__main__":
    main()
