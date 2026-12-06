#!/usr/bin/env python3

import argparse
import html
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote


HEX_COLOR = re.compile(r"^#[0-9a-f]{3,8}$", re.IGNORECASE)
COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
METADATA_TEXT_RE = re.compile(r"<(?:title|desc)(?:\s[^>]*)?>[\s\S]*?</(?:title|desc)>", re.IGNORECASE)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="为几何线性动态 SVG 图标候选生成深浅背景与小尺寸对比页面。")
    parser.add_argument("--input", required=True, type=Path, help="候选 SVG 所在目录")
    parser.add_argument("--output", required=True, type=Path, help="输出 HTML 文件")
    parser.add_argument("--title", default="几何线性图标候选", help="预览页面标题")
    parser.add_argument("--theme", choices=("both", "dark", "light"), default="both")
    parser.add_argument("--dark-background", default="#050505", help="深色预览背景，使用十六进制颜色")
    parser.add_argument("--light-background", default="#fafafa", help="浅色预览背景，使用十六进制颜色")
    args = parser.parse_args()

    for option, value in (
        ("--dark-background", args.dark_background),
        ("--light-background", args.light_background),
    ):
        if not HEX_COLOR.fullmatch(value):
            parser.error(f"{option} 必须是十六进制颜色")

    return args


def strip_comments(source: str) -> str:
    return COMMENT_RE.sub("", source)


def extract_title(source: str, fallback: str) -> str:
    match = re.search(r"<title(?:\s[^>]*)?>([\s\S]*?)</title>", source, re.IGNORECASE)
    if not match:
        return fallback
    return re.sub(r"<[^>]+>", "", match.group(1)).strip() or fallback


def hex_to_rgb(value: str) -> tuple[int, int, int] | None:
    cleaned = value.strip().lstrip("#")
    if len(cleaned) in (3, 4):
        cleaned = "".join(ch * 2 for ch in cleaned[:3])
    elif len(cleaned) in (6, 8):
        cleaned = cleaned[:6]
    else:
        return None
    try:
        return int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16)
    except ValueError:
        return None


def relative_luminance(value: str) -> float:
    rgb = hex_to_rgb(value)
    if not rgb:
        return 0.5

    def channel(val: int) -> float:
        srgb = val / 255.0
        return srgb / 12.92 if srgb <= 0.03928 else ((srgb + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(first: str, second: str) -> float:
    lum1 = relative_luminance(first)
    lum2 = relative_luminance(second)
    lighter, darker = max(lum1, lum2), min(lum1, lum2)
    return (lighter + 0.05) / (darker + 0.05)


def detect_stroke_profile(source: str) -> tuple[str | None, bool]:
    clean = METADATA_TEXT_RE.sub("", strip_comments(source))
    explicit_strokes = [
        *re.findall(r'''\bstroke\s*=\s*["'](#[0-9a-f]{3,8})["']''', clean, re.IGNORECASE),
        *re.findall(r'''\bstroke\s*:\s*(#[0-9a-f]{3,8})\b''', clean, re.IGNORECASE),
    ]
    if explicit_strokes:
        return explicit_strokes[0].lower(), False
    uses_current_color = bool(
        re.search(r'''\bstroke(?:\s*=\s*["']currentColor["']|\s*:\s*currentColor\b)''', clean, re.IGNORECASE)
    )
    if uses_current_color:
        return None, True
    hex_colors = re.findall(r"#[0-9a-f]{3,8}\b", clean, re.IGNORECASE)
    return (hex_colors[0].lower() if hex_colors else None), False


def inject_style(source: str, css: str) -> str:
    override = f"<style>\n{css}\n  </style>"
    if "</svg>" in source:
        return source.replace("</svg>", f"{override}\n</svg>", 1)
    return source + override


def to_svg_data_uri(svg_markup: str) -> str:
    return f"data:image/svg+xml;charset=utf-8,{quote(svg_markup)}"


def recolor_css(stroke_color: str) -> str:
    return (
        f"    :root {{ color: {stroke_color} !important; }}\n"
        f'    svg[stroke]:not([stroke="none"]), g[stroke]:not([stroke="none"]), path:not([stroke="none"]) '
        f"{{ stroke: {stroke_color} !important; }}"
    )


def build_frame_asset(
    source: str,
    relative_source: str,
    tone: str,
    bg_hex: str,
    primary_stroke: str | None,
    uses_current_color: bool,
) -> tuple[str, str]:
    base_label = "深色背景" if tone == "dark" else "浅色背景"
    target_stroke = "#f5f5f5" if tone == "dark" else "#111827"

    if uses_current_color:
        themed = inject_style(source, recolor_css(target_stroke))
        return to_svg_data_uri(themed), f"{base_label}（主题适配）"

    if primary_stroke and contrast_ratio(primary_stroke, bg_hex) < 3.0:
        inverted = inject_style(source, recolor_css(target_stroke))
        return to_svg_data_uri(inverted), f"{base_label}（反色预览）"

    return relative_source, base_label


def static_svg_data_uri(source: str, force_stroke: str | None = None) -> str:
    rules = [
        "    * { animation: none !important; }",
        "    g, .mark { opacity: 1 !important; transform: none !important; }",
        "    path, .stroke { opacity: 1 !important; stroke-dasharray: none !important; stroke-dashoffset: 0 !important; }",
    ]
    if force_stroke:
        rules.append(recolor_css(force_stroke))
    static_source = inject_style(source, "\n".join(rules))
    return to_svg_data_uri(static_source)


def render_frame(asset_source: str, tone: str, label: str) -> str:
    source = html.escape(asset_source, quote=True)
    safe_label = html.escape(label)
    return f'''<figure class="frame {tone}">
    <img src="{source}" alt="" />
    <figcaption>{safe_label}</figcaption>
  </figure>'''


def render_size_strip(static_source: str, strip_tone: str) -> str:
    source = html.escape(static_source, quote=True)
    samples = "\n".join(
        f'''<figure class="size-sample">
      <img src="{source}" width="{size}" height="{size}" alt="" />
      <figcaption>{size}px</figcaption>
    </figure>'''
        for size in (16, 24, 28, 32, 48)
    )
    return f'''<div class="size-strip {strip_tone}" aria-label="小尺寸静态检查">
    {samples}
  </div>'''


def render_silhouette_strip(candidates: list[dict[str, str]]) -> str:
    items = "\n".join(
        f'''<figure class="silhouette-item">
      <img src="{html.escape(candidate["silhouette_source"], quote=True)}" width="128" height="128" alt="" />
      <figcaption>{html.escape(candidate["title"])}</figcaption>
    </figure>'''
        for candidate in candidates
    )
    return f'''<section class="silhouette-panel" aria-label="128px 静态纯色剪影并排比较">
      <h2>128px 静态纯色剪影对比</h2>
      <div class="silhouette-row">{items}</div>
    </section>'''


def render_card(candidate: dict[str, object], theme: str) -> str:
    frames: list[str] = []
    if theme != "light":
        frames.append(render_frame(str(candidate["dark_source"]), "dark", str(candidate["dark_label"])))
    if theme != "dark":
        frames.append(render_frame(str(candidate["light_source"]), "light", str(candidate["light_label"])))

    strips = "\n    ".join(
        render_size_strip(static_source, strip_tone)
        for static_source, strip_tone in candidate["size_strips"]  # type: ignore[union-attr]
    )
    title = html.escape(str(candidate["title"]))
    file_name = html.escape(str(candidate["file_name"]))
    return f'''<article class="card">
    <h2>{title}</h2>
    <div class="frames">{chr(10).join(frames)}</div>
    {strips}
    <code>{file_name}</code>
  </article>'''


def build_preview(args: argparse.Namespace) -> int:
    input_directory = args.input.resolve()
    output_file = args.output.resolve()
    if not input_directory.is_dir():
        raise ValueError(f"候选目录不存在：{input_directory}")

    svg_files = sorted(
        (
            item
            for item in input_directory.iterdir()
            if item.is_file()
            and item.suffix.lower() == ".svg"
            and "preview" not in item.name.lower()
        ),
        key=lambda item: item.name.casefold(),
    )
    if not svg_files:
        raise ValueError(f"目录中没有 SVG：{input_directory}")

    candidates: list[dict[str, object]] = []
    for svg_file in svg_files:
        source = svg_file.read_text(encoding="utf-8")
        try:
            relative_source = Path(
                os.path.relpath(svg_file, output_file.parent)
            ).as_posix()
        except ValueError:
            relative_source = svg_file.as_uri()

        primary_stroke, uses_current_color = detect_stroke_profile(source)
        dark_source, dark_label = build_frame_asset(
            source, relative_source, "dark", args.dark_background, primary_stroke, uses_current_color
        )
        light_source, light_label = build_frame_asset(
            source, relative_source, "light", args.light_background, primary_stroke, uses_current_color
        )

        size_strips: list[tuple[str, str]] = []
        if args.theme == "light":
            needs_invert = uses_current_color or (
                bool(primary_stroke) and contrast_ratio(primary_stroke, args.light_background) < 3.0
            )
            size_strips.append(
                (static_svg_data_uri(source, force_stroke="#111827" if needs_invert else None), "light")
            )
        elif args.theme == "dark":
            needs_invert = uses_current_color or (
                bool(primary_stroke) and contrast_ratio(primary_stroke, args.dark_background) < 3.0
            )
            size_strips.append(
                (static_svg_data_uri(source, force_stroke="#f5f5f5" if needs_invert else None), "dark")
            )
        elif uses_current_color:
            size_strips.append((static_svg_data_uri(source, force_stroke="#f5f5f5"), "dark"))
            size_strips.append((static_svg_data_uri(source, force_stroke="#111827"), "light"))
        elif primary_stroke:
            dark_c = contrast_ratio(primary_stroke, args.dark_background)
            light_c = contrast_ratio(primary_stroke, args.light_background)
            strip_tone = "dark" if dark_c >= light_c else "light"
            size_strips.append((static_svg_data_uri(source), strip_tone))
        else:
            size_strips.append((static_svg_data_uri(source), "dark"))

        candidates.append(
            {
                "file_name": svg_file.name,
                "title": extract_title(source, svg_file.stem),
                "dark_source": dark_source,
                "dark_label": dark_label,
                "light_source": light_source,
                "light_label": light_label,
                "size_strips": size_strips,
                "silhouette_source": static_svg_data_uri(source, force_stroke="#111827"),
            }
        )

    cards = "\n".join(render_card(candidate, args.theme) for candidate in candidates)
    silhouette_panel = render_silhouette_strip(candidates) if len(candidates) > 1 else ""
    page_title = html.escape(args.title)
    document = f'''<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{page_title}</title>
  <style>
    :root {{ color-scheme: dark; font-family: Inter, ui-sans-serif, system-ui, sans-serif; background: #09090b; color: #f4f4f5; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; padding: 40px; }}
    main {{ width: min(1180px, 100%); margin: 0 auto; }}
    h1 {{ margin: 0 0 28px; font-size: clamp(24px, 4vw, 42px); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }}
    .card {{ padding: 18px; border: 1px solid #27272a; border-radius: 18px; background: #111113; }}
    h2 {{ margin: 0 0 14px; font-size: 18px; }}
    .frames {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(116px, 1fr)); gap: 10px; }}
    .frame {{ position: relative; display: grid; place-items: center; aspect-ratio: 1; margin: 0; border-radius: 12px; overflow: hidden; }}
    .frame.dark {{ background: {args.dark_background}; }}
    .frame.light {{ background: {args.light_background}; }}
    .frame img {{ width: 58%; height: 58%; object-fit: contain; }}
    .frame figcaption {{ position: absolute; right: 8px; bottom: 7px; padding: 3px 6px; border-radius: 999px; background: rgb(0 0 0 / .62); color: #fff; font-size: 10px; }}
    .size-strip {{ display: flex; align-items: end; justify-content: center; gap: 20px; min-height: 92px; margin-top: 10px; padding: 12px; border-radius: 12px; }}
    .size-strip.dark {{ background: {args.dark_background}; }}
    .size-strip.light {{ background: {args.light_background}; }}
    .size-sample {{ display: grid; place-items: center; gap: 6px; margin: 0; }}
    .size-sample img {{ display: block; object-fit: contain; }}
    .size-strip.dark .size-sample figcaption {{ color: #a1a1aa; font-size: 10px; }}
    .size-strip.light .size-sample figcaption {{ color: #52525b; font-size: 10px; }}
    .silhouette-panel {{ margin-top: 24px; padding: 18px; border: 1px solid #27272a; border-radius: 18px; background: #111113; }}
    .silhouette-row {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 24px; padding: 18px; border-radius: 12px; background: {args.light_background}; }}
    .silhouette-item {{ display: grid; place-items: center; gap: 10px; margin: 0; }}
    .silhouette-item img {{ display: block; object-fit: contain; }}
    .silhouette-item figcaption {{ color: #27272a; font-size: 12px; }}
    code {{ display: block; margin-top: 12px; color: #a1a1aa; overflow-wrap: anywhere; }}
    @media (max-width: 600px) {{ body {{ padding: 20px; }} }}
  </style>
</head>
<body>
  <main>
    <h1>{page_title}</h1>
    <section class="grid">{cards}</section>
    {silhouette_panel}
  </main>
</body>
</html>
'''

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(document, encoding="utf-8")
    print(f"已生成 {len(candidates)} 个图标的预览：{output_file}")
    return 0


def main() -> int:
    try:
        return build_preview(parse_args())
    except (OSError, UnicodeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
