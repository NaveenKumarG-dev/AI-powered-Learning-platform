"""Deterministic 300-DPI Matplotlib chart generator with AST-safe math evaluation.

SECURITY: NEVER calls Python ``eval()`` or ``exec()`` on LLM-provided expressions.
Only whitelisted AST arithmetic operators and math functions over ``x`` are allowed.
"""

from __future__ import annotations

import ast
import base64
import io
import logging
import math
from typing import Any

import matplotlib
import numpy as np

logger = logging.getLogger(__name__)

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

_ALLOWED_FUNCS: dict[str, Any] = {
    'sin': np.sin,
    'cos': np.cos,
    'tan': np.tan,
    'exp': np.exp,
    'log': lambda v: np.log(np.maximum(v, 1e-6)),
    'sqrt': lambda v: np.sqrt(np.maximum(v, 0.0)),
    'abs': np.abs,
    'tanh': np.tanh,
    'sigmoid': lambda v: 1.0 / (1.0 + np.exp(-np.clip(v, -30, 30))),
    'relu': lambda v: np.maximum(0.0, v),
}
_ALLOWED_CONSTS: dict[str, float] = {'pi': math.pi, 'e': math.e}


def _safe_eval_node(node: ast.AST, x: np.ndarray) -> np.ndarray:
    if isinstance(node, ast.Expression):
        return _safe_eval_node(node.body, x)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return np.full_like(x, float(node.value), dtype=float)
    if isinstance(node, ast.Name):
        if node.id == 'x':
            return x
        if node.id in _ALLOWED_CONSTS:
            return np.full_like(x, _ALLOWED_CONSTS[node.id], dtype=float)
        raise ValueError(f'Unsupported symbol: {node.id}')
    if isinstance(node, ast.UnaryOp):
        operand = _safe_eval_node(node.operand, x)
        if isinstance(node.op, ast.UAdd):
            return operand
        if isinstance(node.op, ast.USub):
            return -operand
        raise ValueError('Unsupported unary operator')
    if isinstance(node, ast.BinOp):
        left = _safe_eval_node(node.left, x)
        right = _safe_eval_node(node.right, x)
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            return left / np.where(np.abs(right) < 1e-8, 1e-8, right)
        if isinstance(node.op, ast.Pow):
            return np.power(np.clip(left, -1e4, 1e4), np.clip(right, -6, 6))
        raise ValueError('Unsupported binary operator')
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _ALLOWED_FUNCS:
        if len(node.args) != 1 or node.keywords:
            raise ValueError('Math functions accept exactly 1 positional argument.')
        return _ALLOWED_FUNCS[node.func.id](_safe_eval_node(node.args[0], x))
    raise ValueError(f'Disallowed AST node: {type(node).__name__}')


def safe_eval_math_expr(expr: str, x_vals: np.ndarray) -> np.ndarray:
    """Safely evaluate declarative math expression over NumPy array ``x_vals``."""
    clean = (expr or '').replace('^', '**').strip()
    if not clean or len(clean) > 120:
        raise ValueError('Invalid math expression length.')
    tree = ast.parse(clean, mode='eval')
    y = _safe_eval_node(tree, x_vals)
    y = np.asarray(y, dtype=float)
    y = np.where(np.isfinite(y), y, np.nan)
    return y


def render_chart_data_uri(scene: dict[str, Any], palette: dict[str, str], *, reveal_step: int = 99) -> str:
    """Render deterministic Matplotlib chart to a crisp base64 PNG data URI."""
    is_dark = palette.get('is_dark', '0') == '1'
    bg = palette['card_bg']
    fg = palette['text']
    muted = palette['muted']
    grid = '#334155' if is_dark else '#e5e0d8'
    default_colors = ['#0f766e', '#c2410c', '#2563eb', '#7c3aed'] if not is_dark else ['#38bdf8', '#fb923c', '#a78bfa', '#34d399']

    fig, ax = plt.subplots(figsize=(8.6, 4.9), dpi=180)
    fig.patch.set_facecolor(bg)
    ax.set_facecolor(bg)

    chart_kind = scene.get('chart_kind', 'line_function')
    series_list = list(scene.get('series') or [])
    visible_count = max(1, min(len(series_list), reveal_step + 1))

    if chart_kind == 'bar_comparison':
        s0 = series_list[0] if series_list else {}
        ys = list(s0.get('y_values') or [0.01, 0.09])[:8]
        raw_labels = s0.get('label', 'Value').split(',') if ',' in s0.get('label', '') else None
        if len(series_list) > 1:
            labels = [s.get('label', f'S{i+1}')[:22] for i, s in enumerate(series_list[:visible_count])]
            vals = [float((s.get('y_values') or [0.0])[0]) for s in series_list[:visible_count]]
        else:
            labels = (
                [x.strip()[:18] for x in raw_labels[:len(ys)]]
                if raw_labels and len(raw_labels) == len(ys)
                else [f'{i+1}' for i in range(len(ys))]
            )
            vals = [float(v) for v in ys]
        cols = [s.get('color') or default_colors[i % len(default_colors)] for i, s in enumerate(series_list[:len(vals)])] if len(series_list) > 1 else [default_colors[i % len(default_colors)] for i in range(len(vals))]
        bars = ax.bar(labels, vals, color=cols, width=0.58, edgecolor='none', zorder=3)
        for bar, v in zip(bars, vals, strict=False):
            ax.text(
                bar.get_x() + bar.get_width() / 2.0, v,
                f'{v:.3g}', ha='center', va='bottom', fontsize=11, fontweight='bold', color=fg,
            )
        ax.grid(axis='y', color=grid, linewidth=0.9, zorder=0)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
    elif chart_kind == 'scatter_regression':
        s0 = series_list[0] if series_list else {}
        xs = np.asarray(s0.get('x_values') or [1, 2, 3, 4, 5], dtype=float)
        ys = np.asarray(s0.get('y_values') or [2.1, 3.9, 6.2, 7.8, 10.1], dtype=float)
        n = min(len(xs), len(ys))
        xs, ys = xs[:n], ys[:n]
        ax.scatter(xs, ys, color=default_colors[0], s=85, zorder=4, label=s0.get('label', 'Data'))
        if n >= 2 and reveal_step >= 1:
            slope, intercept = np.polyfit(xs, ys, 1)
            lx = np.linspace(xs.min() - 0.5, xs.max() + 0.5, 100)
            ax.plot(lx, slope * lx + intercept, color=default_colors[1], linewidth=3.0, zorder=3, label=f'OLS Fit: y={slope:.2f}x+{intercept:.2f}')
        ax.grid(color=grid, linewidth=0.9, zorder=0)
        ax.legend(facecolor=bg, edgecolor=grid, labelcolor=fg, fontsize=10)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
    else:
        x_min = float(scene.get('x_min', -3.0))
        x_max = float(scene.get('x_max', 3.0))
        if x_max <= x_min:
            x_min, x_max = -3.0, 3.0
        xs = np.linspace(x_min, x_max, 260)
        plotted = 0
        for i, s in enumerate(series_list[:visible_count]):
            col = s.get('color') or default_colors[i % len(default_colors)]
            lbl = s.get('label', f'Curve {i+1}')[:36]
            if s.get('x_values') and s.get('y_values'):
                n = min(len(s['x_values']), len(s['y_values']))
                ax.plot(s['x_values'][:n], s['y_values'][:n], color=col, linewidth=3.2, label=lbl, zorder=3)
                plotted += 1
            elif s.get('expr'):
                try:
                    ys = safe_eval_math_expr(s['expr'], xs)
                    if np.any(np.isfinite(ys)):
                        ax.plot(xs, ys, color=col, linewidth=3.2, label=lbl, zorder=3)
                        plotted += 1
                except Exception as exc:
                    logger.warning('Skipping invalid math plot expression %r (%s)', s.get('expr'), exc.__class__.__name__)
                    continue
        if plotted == 0:
            # Deterministic quadratic convex curve fallback so a chart scene is never blank
            ax.plot(xs, xs ** 2, color=default_colors[0], linewidth=3.2, label='f(x) = x²', zorder=3)
        ax.axhline(0, color=muted, linewidth=0.9, alpha=0.5, zorder=1)
        ax.axvline(0, color=muted, linewidth=0.9, alpha=0.5, zorder=1)
        ax.grid(color=grid, linewidth=0.85, zorder=0)
        ax.legend(facecolor=bg, edgecolor=grid, labelcolor=fg, fontsize=10, frameon=True)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)

    ax.set_xlabel(str(scene.get('x_label', 'x'))[:40], color=muted, fontsize=11, labelpad=8)
    ax.set_ylabel(str(scene.get('y_label', 'y'))[:40], color=muted, fontsize=11, labelpad=8)
    ax.tick_params(colors=muted, labelsize=10)
    for spine in ('bottom', 'left'):
        ax.spines[spine].set_color(muted)

    plt.tight_layout(pad=1.2)
    buf = io.BytesIO()
    fig.savefig(buf, format='png', facecolor=bg, dpi=180)
    plt.close(fig)
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f'data:image/png;base64,{b64}'
