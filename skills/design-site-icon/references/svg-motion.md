# 几何线性 SVG 动效与主题约束

## 目录

- 外链 SVG 与主题适配
- 描边绘制循环
- 多路径结构顺序
- 轻微悬浮呼吸
- 减少动态效果
- Favicon 静态规范
- 性能与无障碍

## 外链 SVG 与主题适配

网站经常通过 `<img src="/logo.svg">` 外链图标。外链 SVG 中的 `<style>` 和 CSS 动画可以运行，但**无法继承父页面的 CSS 变量、类名或 `currentColor`**，因此必须按站点主题策略输出：

- **单主题站点**（如固定深色页头）：在 `logo.svg` 中直接写入适合目标背景的明确单色（如 `#f5f5f5` 或 `#111827`）。
- **双主题切换站点**：
  - 若使用 `<img>` 外链且站点支持手动切换浅色/深色主题，产出两份文件：`logo-light.svg`（深色描边用于浅底）与 `logo-dark.svg`（浅色描边用于深底）；若站点主入口已固定引用 `logo.svg`，可保留 `logo.svg` 为主主题版本并仅补充另一主题变体；
  - 若仅跟随系统主题，可在单份 `logo.svg` 内使用 `@media (prefers-color-scheme: dark)` 切换描边颜色；
  - 若项目以组件形式内联 SVG，可使用 `stroke="currentColor"` 继承组件文字颜色。

所有生产 SVG 严禁包含 `<script>`、外部字体、远程图片或任何运行时网络请求。

## 描边绘制循环

默认总周期采用 **`4.5–6.0` 秒**（基准 **`4.8s`**），兼顾利落工程感与充足静止阅读时间：

- 约 `0%–42%`：逐笔描绘成型；
- 约 `42%–72%`：完整静态停留；
- 约 `72%–92%`：整体平滑淡出；
- 约 `92%–100%`：不可见状态下复位并衔接下一循环。

```css
.stroke {
  stroke-dasharray: 1;
  stroke-dashoffset: 1;
  opacity: 0;
  animation: draw-loop 4.8s cubic-bezier(.65, 0, .35, 1) infinite;
}

@keyframes draw-loop {
  0% {
    opacity: 0;
    stroke-dashoffset: 1;
  }

  8% {
    opacity: 1;
  }

  42%,
  72% {
    opacity: 1;
    stroke-dashoffset: 0;
  }

  92%,
  100% {
    opacity: 0;
    stroke-dashoffset: 0;
  }
}
```

每条动态 `<path>` 必须声明 `pathLength="1"`，避免手算和硬编码真实像素长度。

## 多路径结构顺序

按对称几何搭建逻辑编排延迟，每笔错峰 **`0.15–0.25` 秒**（基准 **`0.22s`**）：

1. `.stroke-1`（`0s`）：居中主外框或顶部对称主体（确立中心锚点）；
2. `.stroke-2` / `.stroke-3`（如 `.22s`、`.44s`）：成对的左右镜像翼部、立面或对称支撑结构（按左→右或上→下顺次展开，保持成对笔势长度一致）；
3. 末笔（如 `.66s`）：居中对称的次级线宽内部焦点细节（完成点睛）。

确保最后一条路径的总延迟显著短于淡出起始时间，保证所有路径在完整停留段有充分的同框展示时间（建议全图同框完整停留约 `0.8–1.2s`）。不要为了“看起来很忙”把简单图形拆成超过 6 条零碎路径。

不同路径数推荐节奏速查：

| 路径数 | 绘制总周期 | 单笔错峰 | 完整停留关键帧 |
| --- | --- | --- | --- |
| `1–4` 条 | `4.8s` | `0.20–0.22s` | `42%–72%` |
| `5–6` 条 | `5.0–5.4s` | `0.15–0.18s` | `36%–74%` |

## 轻微悬浮呼吸

在外层 `<g class="mark">` 上叠加一个独立周期的克制呼吸动效，让完整停留期不显得僵硬：

- 周期建议 `4.8–5.6s`（基准 `5s`），可加 `1.5–2s` 初始延迟与绘制阶段错开相位；
- `transform-origin` 设为画布中心 `256px 256px`；
- 垂直位移控制在 viewBox 高度的 `0.8%–1.2%`（`512` 画布下约 `-4px` 至 `-6px`）；
- 透明度仅允许轻微收敛（如 `1 → 0.76`），不得闪黑或完全消失。

```css
.mark {
  animation: breathe 5s ease-in-out 2s infinite;
  transform-origin: 256px 256px;
}

@keyframes breathe {
  0%,
  100% {
    opacity: 1;
    transform: translateY(0);
  }

  50% {
    opacity: .76;
    transform: translateY(-5px);
  }
}
```

禁止持续旋转、弹性弹跳、霓虹发光滤镜、剧烈缩放或模拟加载指示器。

## 减少动态效果

所有动态 SVG 必须提供完整静态降级，确保停用动效时所有笔画立即可见且完整：

```css
@media (prefers-reduced-motion: reduce) {
  .mark,
  .stroke {
    animation: none;
  }

  .stroke {
    stroke-dashoffset: 0;
    opacity: 1;
  }
}
```

## Favicon 静态规范

`favicon.svg` 必须保持完全静态（无 `@keyframes` 与 `animation`），沿用定稿 Logo 的几何构图并加粗描边，默认使用系统主题自适应单色：

```css
:root { color: #111827; }
@media (prefers-color-scheme: dark) { :root { color: #f5f5f5; } }
```

## 性能与无障碍

- 仅对 `stroke-dashoffset`、`opacity` 和极轻量 `transform` 做动画，不使用滤镜、模糊或复杂遮罩。
- 独立 SVG 根节点设置 `role="img" aria-labelledby="title desc"`，并包含语义清晰的 `<title>` 与 `<desc>`。
- 页面页头已有可见站点标题或可访问链接文本时，装饰性 `<img src="/logo.svg">` 的 `alt` 应留空（`alt=""`）。
- 无论是否支持动画，静态最终轮廓都必须完整、稳固、可辨认。
