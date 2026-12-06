#!/usr/bin/env python3

import argparse
import math
from pathlib import Path
import re
import sys


COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
METADATA_TEXT_RE = re.compile(r"<(?:title|desc)(?:\s[^>]*)?>[\s\S]*?</(?:title|desc)>", re.IGNORECASE)
PATH_TAG_RE = re.compile(r"<path\b([^>]*)>", re.IGNORECASE)
PATH_D_RE = re.compile(r'''\bd\s*=\s*["']([^"']+)["']''', re.IGNORECASE)
CMD_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="校验对称极简几何线性 SVG 图标。")
    parser.add_argument(
        "--allow-asymmetric",
        action="store_true",
        help="允许非对称构图（仅当用户明确要求打破对称时使用）",
    )
    parser.add_argument("targets", nargs="+", help="SVG 文件或目录路径")
    return parser.parse_args(argv)


def collect_svg_files(target: Path) -> list[Path]:
    resolved = target.resolve()
    if not resolved.exists():
        raise ValueError(f"路径不存在：{resolved}")
    if resolved.is_file():
        return [resolved] if resolved.suffix.lower() == ".svg" else []
    return sorted(
        (item for item in resolved.rglob("*") if item.is_file() and item.suffix.lower() == ".svg"),
        key=lambda item: str(item).casefold(),
    )


def add_issue(issues: list[tuple[str, str]], level: str, message: str) -> None:
    issues.append((level, message))


def extract_reduced_motion_block(source: str) -> str | None:
    match = re.search(r"@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)\s*\{", source, re.IGNORECASE)
    if not match:
        return None
    depth = 1
    index = match.end()
    while index < len(source) and depth > 0:
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        index += 1
    return source[match.end() : index - 1] if depth == 0 else source[match.end() :]


def sample_line(p0: tuple[float, float], p1: tuple[float, float], step: float = 4.0) -> list[tuple[float, float]]:
    dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    count = max(1, min(64, int(math.ceil(dist / step))))
    return [
        (p0[0] + (p1[0] - p0[0]) * (i / count), p0[1] + (p1[1] - p0[1]) * (i / count))
        for i in range(count + 1)
    ]


def sample_quadratic(
    p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], step: float = 4.0
) -> list[tuple[float, float]]:
    approx = math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    count = max(8, min(64, int(math.ceil(approx / step))))
    pts: list[tuple[float, float]] = []
    for i in range(count + 1):
        t = i / count
        mt = 1.0 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def sample_cubic(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    step: float = 4.0,
) -> list[tuple[float, float]]:
    approx = (
        math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        + math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        + math.hypot(p3[0] - p2[0], p3[1] - p2[1])
    )
    count = max(10, min(64, int(math.ceil(approx / step))))
    pts: list[tuple[float, float]] = []
    for i in range(count + 1):
        t = i / count
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def sample_arc(
    p0: tuple[float, float],
    rx: float,
    ry: float,
    x_rot_deg: float,
    large_arc: int,
    sweep: int,
    p1: tuple[float, float],
    step: float = 4.0,
) -> list[tuple[float, float]]:
    rx, ry = abs(rx), abs(ry)
    if rx < 1e-6 or ry < 1e-6 or math.hypot(p1[0] - p0[0], p1[1] - p0[1]) < 1e-6:
        return sample_line(p0, p1, step)

    phi = math.radians(x_rot_deg)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    dx2 = (p0[0] - p1[0]) / 2.0
    dy2 = (p0[1] - p1[1]) / 2.0
    x1p = cos_phi * dx2 + sin_phi * dy2
    y1p = -sin_phi * dx2 + cos_phi * dy2

    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1.0:
        scale = math.sqrt(lam)
        rx *= scale
        ry *= scale

    num = max(0.0, rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p)
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(num / den) if den > 1e-12 else 0.0
    if large_arc == sweep:
        coef = -coef

    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)
    cx = cos_phi * cxp - sin_phi * cyp + (p0[0] + p1[0]) / 2.0
    cy = sin_phi * cxp + cos_phi * cyp + (p0[1] + p1[1]) / 2.0

    def vec_angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        mag = math.hypot(ux, uy) * math.hypot(vx, vy)
        cos_val = max(-1.0, min(1.0, dot / mag)) if mag > 1e-12 else 1.0
        angle = math.acos(cos_val)
        return -angle if (ux * vy - uy * vx) < 0 else angle

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = vec_angle(1.0, 0.0, ux, uy)
    dtheta = vec_angle(ux, uy, vx, vy)
    if sweep == 0 and dtheta > 0:
        dtheta -= 2.0 * math.pi
    elif sweep == 1 and dtheta < 0:
        dtheta += 2.0 * math.pi

    arc_len = abs(dtheta) * max(rx, ry)
    count = max(10, min(96, int(math.ceil(arc_len / step))))
    pts: list[tuple[float, float]] = []
    for i in range(count + 1):
        theta = theta1 + dtheta * (i / count)
        ct, st = math.cos(theta), math.sin(theta)
        x = cx + cos_phi * rx * ct - sin_phi * ry * st
        y = cy + sin_phi * rx * ct + cos_phi * ry * st
        pts.append((x, y))
    return pts


def tokenize_path_data(d: str) -> list[str]:
    return CMD_TOKEN_RE.findall(d)


def read_flag(tokens: list[str], idx: int) -> tuple[int, int]:
    tok = tokens[idx]
    if tok in ("0", "1"):
        return int(tok), idx + 1
    if len(tok) > 1 and tok[0] in ("0", "1"):
        tokens[idx] = tok[1:]
        return int(tok[0]), idx
    return (1 if float(tok) != 0 else 0), idx + 1


def sample_path_d(d: str, step: float = 4.0) -> list[tuple[float, float]]:
    tokens = tokenize_path_data(d)
    idx = 0
    cmd = ""
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    last_cubic_ctrl: tuple[float, float] | None = None
    last_quad_ctrl: tuple[float, float] | None = None
    points: list[tuple[float, float]] = []

    def is_number(i: int) -> bool:
        return i < len(tokens) and not tokens[i].isalpha()

    while idx < len(tokens):
        if tokens[idx].isalpha():
            cmd = tokens[idx]
            idx += 1
        elif not cmd:
            break

        if cmd in ("M", "m"):
            x, y = float(tokens[idx]), float(tokens[idx + 1])
            idx += 2
            cur = (cur[0] + x, cur[1] + y) if cmd == "m" else (x, y)
            start = cur
            points.append(cur)
            last_cubic_ctrl = None
            last_quad_ctrl = None
            cmd = "l" if cmd == "m" else "L"
        elif cmd in ("L", "l"):
            x, y = float(tokens[idx]), float(tokens[idx + 1])
            idx += 2
            nxt = (cur[0] + x, cur[1] + y) if cmd == "l" else (x, y)
            points.extend(sample_line(cur, nxt, step))
            cur = nxt
            last_cubic_ctrl = None
            last_quad_ctrl = None
        elif cmd in ("H", "h"):
            x = float(tokens[idx])
            idx += 1
            nxt = (cur[0] + x, cur[1]) if cmd == "h" else (x, cur[1])
            points.extend(sample_line(cur, nxt, step))
            cur = nxt
            last_cubic_ctrl = None
            last_quad_ctrl = None
        elif cmd in ("V", "v"):
            y = float(tokens[idx])
            idx += 1
            nxt = (cur[0], cur[1] + y) if cmd == "v" else (cur[0], y)
            points.extend(sample_line(cur, nxt, step))
            cur = nxt
            last_cubic_ctrl = None
            last_quad_ctrl = None
        elif cmd in ("C", "c"):
            vals = [float(tokens[idx + k]) for k in range(6)]
            idx += 6
            if cmd == "c":
                p1 = (cur[0] + vals[0], cur[1] + vals[1])
                p2 = (cur[0] + vals[2], cur[1] + vals[3])
                p3 = (cur[0] + vals[4], cur[1] + vals[5])
            else:
                p1, p2, p3 = (vals[0], vals[1]), (vals[2], vals[3]), (vals[4], vals[5])
            points.extend(sample_cubic(cur, p1, p2, p3, step))
            cur = p3
            last_cubic_ctrl = p2
            last_quad_ctrl = None
        elif cmd in ("S", "s"):
            vals = [float(tokens[idx + k]) for k in range(4)]
            idx += 4
            p1 = (
                (2 * cur[0] - last_cubic_ctrl[0], 2 * cur[1] - last_cubic_ctrl[1])
                if last_cubic_ctrl
                else cur
            )
            if cmd == "s":
                p2 = (cur[0] + vals[0], cur[1] + vals[1])
                p3 = (cur[0] + vals[2], cur[1] + vals[3])
            else:
                p2, p3 = (vals[0], vals[1]), (vals[2], vals[3])
            points.extend(sample_cubic(cur, p1, p2, p3, step))
            cur = p3
            last_cubic_ctrl = p2
            last_quad_ctrl = None
        elif cmd in ("Q", "q"):
            vals = [float(tokens[idx + k]) for k in range(4)]
            idx += 4
            if cmd == "q":
                p1 = (cur[0] + vals[0], cur[1] + vals[1])
                p2 = (cur[0] + vals[2], cur[1] + vals[3])
            else:
                p1, p2 = (vals[0], vals[1]), (vals[2], vals[3])
            points.extend(sample_quadratic(cur, p1, p2, step))
            cur = p2
            last_quad_ctrl = p1
            last_cubic_ctrl = None
        elif cmd in ("T", "t"):
            vals = [float(tokens[idx + k]) for k in range(2)]
            idx += 2
            p1 = (
                (2 * cur[0] - last_quad_ctrl[0], 2 * cur[1] - last_quad_ctrl[1])
                if last_quad_ctrl
                else cur
            )
            p2 = (cur[0] + vals[0], cur[1] + vals[1]) if cmd == "t" else (vals[0], vals[1])
            points.extend(sample_quadratic(cur, p1, p2, step))
            cur = p2
            last_quad_ctrl = p1
            last_cubic_ctrl = None
        elif cmd in ("A", "a"):
            rx = float(tokens[idx])
            ry = float(tokens[idx + 1])
            x_rot = float(tokens[idx + 2])
            idx += 3
            large_arc, idx = read_flag(tokens, idx)
            sweep, idx = read_flag(tokens, idx)
            x, y = float(tokens[idx]), float(tokens[idx + 1])
            idx += 2
            nxt = (cur[0] + x, cur[1] + y) if cmd == "a" else (x, y)
            points.extend(sample_arc(cur, rx, ry, x_rot, large_arc, sweep, nxt, step))
            cur = nxt
            last_cubic_ctrl = None
            last_quad_ctrl = None
        elif cmd in ("Z", "z"):
            points.extend(sample_line(cur, start, step))
            cur = start
            last_cubic_ctrl = None
            last_quad_ctrl = None
            cmd = ""
        else:
            break

        if cmd and not is_number(idx):
            cmd = ""

    return points


def max_symmetry_error(points: list[tuple[float, float]], transform) -> float:
    max_dist_sq = 0.0
    for px, py in points:
        tx, ty = transform(px, py)
        best_sq = min((tx - qx) ** 2 + (ty - qy) ** 2 for qx, qy in points)
        if best_sq > max_dist_sq:
            max_dist_sq = best_sq
    return math.sqrt(max_dist_sq)


def inspect_geometry_and_symmetry(
    without_metadata_text: str,
    viewbox: tuple[float, float, float, float],
    max_stroke_width: float,
    allow_asymmetric: bool,
) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    vb_x, vb_y, vb_w, vb_h = viewbox
    step = max(2.0, min(vb_w, vb_h) / 128.0)

    if re.search(r"<(?:g|path)\b[^>]*\btransform\s*=", without_metadata_text, re.IGNORECASE):
        add_issue(
            issues,
            "warning",
            "检测到 <g>/<path> 上的静态 transform 属性；建议直接将对称坐标展开写入 <path d=...> 以保证校验准确",
        )

    all_points: list[tuple[float, float]] = []
    for match in PATH_TAG_RE.finditer(without_metadata_text):
        d_match = PATH_D_RE.search(match.group(1))
        if not d_match:
            continue
        try:
            all_points.extend(sample_path_d(d_match.group(1), step=step))
        except (IndexError, ValueError):
            add_issue(issues, "warning", "部分 <path> 的 d 属性解析失败，跳过几何对称检测")
            return issues

    if not all_points:
        return issues

    xs = [pt[0] for pt in all_points]
    ys = [pt[1] for pt in all_points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    if min_x < vb_x - 0.5 or max_x > vb_x + vb_w + 0.5 or min_y < vb_y - 0.5 or max_y > vb_y + vb_h + 0.5:
        add_issue(issues, "error", "部分路径坐标超出 viewBox 边界")
    else:
        half_stroke = max_stroke_width / 2.0
        safe_x = vb_w * 0.04
        safe_y = vb_h * 0.04
        if (
            min_x - half_stroke < vb_x + safe_x
            or max_x + half_stroke > vb_x + vb_w - safe_x
            or min_y - half_stroke < vb_y + safe_y
            or max_y + half_stroke > vb_y + vb_h - safe_y
        ):
            add_issue(
                issues,
                "warning",
                "路径叠加线宽后过于贴近画布边缘；建议主体保留在安全区内以避免圆帽或呼吸位移被裁切",
            )

    cx = vb_x + vb_w / 2.0
    cy = vb_y + vb_h / 2.0
    bbox_cx = (min_x + max_x) / 2.0
    bbox_cy = (min_y + max_y) / 2.0

    matched_symmetry: str | None = None
    if not allow_asymmetric:
        cos120 = math.cos(2.0 * math.pi / 3.0)
        sin120 = math.sin(2.0 * math.pi / 3.0)
        transforms = (
            ("垂直镜像", lambda x, y: (2.0 * cx - x, y)),
            ("水平镜像", lambda x, y: (x, 2.0 * cy - y)),
            ("180°中心对称", lambda x, y: (2.0 * cx - x, 2.0 * cy - y)),
            ("90°旋转对称", lambda x, y: (cx - (y - cy), cy + (x - cx))),
            (
                "120°旋转对称",
                lambda x, y: (
                    cx + (x - cx) * cos120 - (y - cy) * sin120,
                    cy + (x - cx) * sin120 + (y - cy) * cos120,
                ),
            ),
        )

        threshold = max(6.0, min(vb_w, vb_h) * 0.016)
        best_name = ""
        best_err = float("inf")
        for name, fn in transforms:
            err = max_symmetry_error(all_points, fn)
            if err < best_err:
                best_err = err
                best_name = name
            if err <= threshold:
                matched_symmetry = name
                break

        if matched_symmetry is None:
            add_issue(
                issues,
                "error",
                f"图形未满足几何对称约束（最接近为{best_name}，最大偏差 {best_err:.1f} > 阈值 {threshold:.1f}）；默认仅输出对称几何图形，若确需非对称请加 --allow-asymmetric",
            )

    y_tol = vb_h * (0.10 if matched_symmetry == "120°旋转对称" else 0.08)
    if abs(bbox_cx - cx) > vb_w * 0.04 or abs(bbox_cy - cy) > y_tol:
        add_issue(
            issues,
            "warning",
            f"图形包围盒中心 ({bbox_cx:.1f}, {bbox_cy:.1f}) 偏离画布中心 ({cx:.1f}, {cy:.1f})",
        )

    return issues


def inspect_svg(file_name: Path, source: str, allow_asymmetric: bool = False) -> list[tuple[str, str]]:
    issues: list[tuple[str, str]] = []
    clean = COMMENT_RE.sub("", source)
    favicon = "favicon" in file_name.name.lower()
    svg_tag = re.search(r"<svg\b([^>]*)>", clean, re.IGNORECASE)

    if not svg_tag:
        add_issue(issues, "error", "缺少 <svg> 根元素")
        return issues

    viewbox_tuple: tuple[float, float, float, float] | None = None
    viewbox_size: float | None = None
    view_box = re.search(r'''\bviewBox\s*=\s*["']([^"']+)["']''', svg_tag.group(1), re.IGNORECASE)
    if not view_box:
        add_issue(issues, "error", "缺少 viewBox")
    else:
        try:
            values = [float(value) for value in re.split(r"[\s,]+", view_box.group(1).strip())]
        except ValueError:
            values = []
        if len(values) != 4 or values[2] <= 0 or values[3] <= 0:
            add_issue(issues, "error", f"viewBox 无效：{view_box.group(1)}")
        else:
            viewbox_tuple = (values[0], values[1], values[2], values[3])
            viewbox_size = values[2]
            if abs(values[2] - values[3]) > 0.001:
                add_issue(issues, "warning", "图标 viewBox 不是正方形")

    if not re.search(r"<title(?:\s[^>]*)?>[\s\S]*?</title>", clean, re.IGNORECASE):
        add_issue(issues, "error", "缺少 <title>")
    if not re.search(r"<desc(?:\s[^>]*)?>[\s\S]*?</desc>", clean, re.IGNORECASE):
        add_issue(issues, "warning", "缺少 <desc>")
    if not re.search(r'''\brole\s*=\s*["']img["']''', svg_tag.group(1), re.IGNORECASE):
        add_issue(issues, "warning", '根 <svg> 建议声明 role="img"')
    if not re.search(r'''\baria-labelledby\s*=\s*["'][^"']+["']''', svg_tag.group(1), re.IGNORECASE):
        add_issue(issues, "warning", "根 <svg> 建议通过 aria-labelledby 关联 <title> 与 <desc>")
    if re.search(r"<script\b", clean, re.IGNORECASE):
        add_issue(issues, "error", "包含脚本；生产图标必须自包含且无脚本")
    if re.search(r'''\b(?:href|xlink:href)\s*=\s*["'](?:https?:|//)''', clean, re.IGNORECASE):
        add_issue(issues, "error", "包含外部网络资源")

    without_metadata_text = METADATA_TEXT_RE.sub("", clean)

    path_count = len(re.findall(r"<path\b", without_metadata_text, re.IGNORECASE))
    max_paths = 4 if favicon else 6
    if path_count < 1:
        add_issue(issues, "error", "对称几何线性图标至少需要 1 条 <path>")
    elif path_count > max_paths:
        if favicon:
            add_issue(issues, "error", f"包含 {path_count} 条 <path>；favicon 最多允许 4 条路径以确保 16px 清晰度")
        else:
            add_issue(issues, "error", f"包含 {path_count} 条 <path>；对称几何线性图标最多允许 6 条路径")

    if re.search(r"<(?:rect|circle|ellipse|polygon|polyline|line)\b", without_metadata_text, re.IGNORECASE):
        add_issue(issues, "error", '包含基础几何图元；请全部使用 <path> 以统一控制 pathLength="1" 与描边绘制顺序')
    if re.search(r"<(?:linearGradient|radialGradient|filter|mask|clipPath)\b", without_metadata_text, re.IGNORECASE):
        add_issue(issues, "error", "包含渐变、滤镜或遮罩；几何线性图标应保持纯粹单色描边")
    if not re.search(r'''stroke-linecap(?:\s*=\s*["']round["']|\s*:\s*round\b)''', without_metadata_text, re.IGNORECASE):
        add_issue(issues, "error", '缺少 stroke-linecap="round"')
    if not re.search(r'''stroke-linejoin(?:\s*=\s*["']round["']|\s*:\s*round\b)''', without_metadata_text, re.IGNORECASE):
        add_issue(issues, "error", '缺少 stroke-linejoin="round"')

    fill_attr_values = re.findall(r'''\bfill\s*=\s*["']([^"']+)["']''', without_metadata_text, re.IGNORECASE)
    fill_css_values = re.findall(r'''\bfill\s*:\s*([^;}"']+)''', without_metadata_text, re.IGNORECASE)
    fill_values = [value.strip().lower() for value in (*fill_attr_values, *fill_css_values)]
    if not any(value == "none" for value in fill_values):
        add_issue(issues, "error", '缺少 fill="none"；图标必须以纯描边为主体')
    if any(value != "none" for value in fill_values):
        add_issue(issues, "error", "包含非 none 的填充；默认单色线性风格禁止填充块")

    stroke_width_raw = [
        *re.findall(r'''\bstroke-width\s*=\s*["']([0-9.]+)(?:px)?["']''', without_metadata_text, re.IGNORECASE),
        *re.findall(r'''\bstroke-width\s*:\s*([0-9.]+)(?:px)?\b''', without_metadata_text, re.IGNORECASE),
    ]
    stroke_widths: list[float] = []
    for raw in stroke_width_raw:
        try:
            width = float(raw)
        except ValueError:
            continue
        if width > 0:
            stroke_widths.append(width)
    if not stroke_widths:
        add_issue(issues, "error", "缺少有效的 stroke-width 定义")
    else:
        distinct_widths = {round(width, 2) for width in stroke_widths}
        if len(distinct_widths) > 2:
            add_issue(issues, "warning", f"使用了 {len(distinct_widths)} 级线宽；建议收敛为主/次最多 2 级线宽")
        if viewbox_size and viewbox_size >= 400 and max(stroke_widths) < 12:
            add_issue(issues, "warning", "以 512 画布计主线宽偏细（< 12），在 16–24px 下可能不清晰")
        if favicon and viewbox_size and viewbox_size >= 400 and max(stroke_widths) < 24:
            add_issue(issues, "warning", "以 512 画布计 favicon 主线宽偏细（< 24），建议加粗至 26–34 以确保 16px 清晰度")

    colors = {color.lower() for color in re.findall(r"#[0-9a-f]{3,8}\b", without_metadata_text, re.IGNORECASE)}
    if len(colors) > 2:
        add_issue(issues, "error", f"包含 {len(colors)} 个十六进制颜色；默认只允许单色或明暗主题双色")
    if (
        not favicon
        and re.search(r'''\bstroke\s*=\s*["']currentColor["']''', without_metadata_text, re.IGNORECASE)
        and not re.search(r":root\s*\{[^}]*\bcolor\s*:|prefers-color-scheme", without_metadata_text, re.IGNORECASE)
    ):
        add_issue(
            issues,
            "warning",
            "使用了裸 currentColor 且未内置 :root/prefers-color-scheme；通过 <img> 外链时无法继承页面文字颜色",
        )

    animated = bool(
        re.search(r"@keyframes|\banimation\s*:|<animate(?:Transform|Motion)?\b", without_metadata_text, re.IGNORECASE)
    )
    uses_dash = bool(re.search(r"stroke-dash(?:array|offset)", without_metadata_text, re.IGNORECASE))
    if animated:
        reduced_block = extract_reduced_motion_block(without_metadata_text)
        if reduced_block is None:
            add_issue(issues, "error", "包含动画但缺少 prefers-reduced-motion 静态降级")
        else:
            if not re.search(r"animation\s*:\s*none", reduced_block, re.IGNORECASE):
                add_issue(issues, "error", "prefers-reduced-motion 块中未通过 animation: none 停止动画")
            if uses_dash and not re.search(r"stroke-dashoffset\s*:\s*0\b", reduced_block, re.IGNORECASE):
                add_issue(issues, "warning", "prefers-reduced-motion 块中建议重置 stroke-dashoffset: 0 确保完整静态轮廓")
    if favicon and animated:
        add_issue(issues, "error", "favicon 必须保持静态")
    if favicon and not re.search(r"prefers-color-scheme|currentColor|#[0-9a-f]{3,8}", without_metadata_text, re.IGNORECASE):
        add_issue(issues, "warning", "favicon 没有可识别的主题或颜色设置")

    if uses_dash:
        path_length_count = len(re.findall(r'''pathLength\s*=\s*["']1["']''', without_metadata_text, re.IGNORECASE))
        if path_length_count == 0:
            add_issue(issues, "error", '描边动画必须使用 pathLength="1" 统一路径长度')
        elif path_length_count < path_count:
            add_issue(issues, "warning", f"仅有 {path_length_count}/{path_count} 条 <path> 声明了 pathLength=\"1\"")

    if viewbox_tuple is not None:
        max_stroke = max(stroke_widths) if stroke_widths else 0.0
        issues.extend(
            inspect_geometry_and_symmetry(without_metadata_text, viewbox_tuple, max_stroke, allow_asymmetric)
        )

    return issues


def validate(targets: list[str], allow_asymmetric: bool = False) -> int:
    files = sorted(
        {file for target in targets for file in collect_svg_files(Path(target))},
        key=lambda item: str(item).casefold(),
    )
    if not files:
        print("没有找到 SVG 文件", file=sys.stderr)
        return 1

    error_count = 0
    warning_count = 0
    for file in files:
        source = file.read_text(encoding="utf-8")
        issues = inspect_svg(file, source, allow_asymmetric=allow_asymmetric)
        try:
            display_name = file.relative_to(Path.cwd())
        except ValueError:
            display_name = file

        if not issues:
            print(f"PASS {display_name}")
            continue

        print(f"CHECK {display_name}")
        for level, message in issues:
            if level == "error":
                error_count += 1
            if level == "warning":
                warning_count += 1
            print(f"  {level.upper()}: {message}")

    print(f"检查完成：{len(files)} 个文件，{error_count} 个错误，{warning_count} 个警告")
    return 1 if error_count else 0


def main() -> int:
    try:
        args = parse_args(sys.argv[1:])
        return validate(args.targets, allow_asymmetric=args.allow_asymmetric)
    except (OSError, UnicodeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
