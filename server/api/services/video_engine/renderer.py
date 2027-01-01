"""Trusted HTML5/SVG/KaTeX/Pygments/Matplotlib 1920x1080 Scene Renderer (Phase C: PQA-04).

SECURITY:
- All LLM-provided text is strictly escaped with ``html.escape()``.
- All charts use AST-safe declarative specs via Matplotlib (no ``eval()``).
- Local KaTeX assets are loaded from ``frontend/node_modules/katex/dist/`` (zero CDN).
- Playwright enforces strict CSP and aborts all non-file:// / non-data: network requests.
"""

from __future__ import annotations

import html
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name

from .charts import render_chart_data_uri

logger = logging.getLogger(__name__)

FRAME_W, FRAME_H = 1920, 1080

PALETTES: dict[str, dict[str, str]] = {
    'editorial_warm': {
        'is_dark': '0',
        'bg': 'linear-gradient(145deg, #fbfaf7 0%, #f3efe7 100%)',
        'card_bg': '#ffffff',
        'card_border': '#e5dfd4',
        'text': '#18181b',
        'muted': '#57534e',
        'accent': '#0f766e',
        'accent_soft': 'rgba(15, 118, 110, 0.10)',
        'accent2': '#c2410c',
        'accent2_soft': 'rgba(194, 65, 12, 0.10)',
        'success': '#047857',
        'success_soft': '#ecfdf5',
        'code_bg': '#171717',
    },
    'academic_midnight': {
        'is_dark': '1',
        'bg': 'linear-gradient(145deg, #0f172a 0%, #172038 55%, #1e1b4b 100%)',
        'card_bg': '#1e293b',
        'card_border': '#334155',
        'text': '#f8fafc',
        'muted': '#94a3b8',
        'accent': '#38bdf8',
        'accent_soft': 'rgba(56, 189, 248, 0.14)',
        'accent2': '#fb923c',
        'accent2_soft': 'rgba(251, 146, 60, 0.14)',
        'success': '#34d399',
        'success_soft': 'rgba(52, 211, 153, 0.14)',
        'code_bg': '#0b1120',
    },
    'clean_slate': {
        'is_dark': '0',
        'bg': 'linear-gradient(145deg, #f8fafc 0%, #eef2f7 100%)',
        'card_bg': '#ffffff',
        'card_border': '#cbd5e1',
        'text': '#0f172a',
        'muted': '#475569',
        'accent': '#1d4ed8',
        'accent_soft': 'rgba(29, 78, 216, 0.09)',
        'accent2': '#7c3aed',
        'accent2_soft': 'rgba(124, 58, 237, 0.09)',
        'success': '#059669',
        'success_soft': '#ecfdf5',
        'code_bg': '#0f172a',
    },
}


def _find_katex_dist() -> Path | None:
    repo_root = Path(__file__).resolve().parents[4]
    candidate = repo_root / 'frontend' / 'node_modules' / 'katex' / 'dist'
    if (candidate / 'katex.min.css').exists() and (candidate / 'katex.min.js').exists():
        return candidate
    logger.warning('Local KaTeX dist not found at %s; equations will fall back to raw LaTeX text.', candidate)
    return None


_REDUNDANT_STEP_RE = re.compile(r'^\s*step\s+\d+\s*[:.\-–—]\s*', re.IGNORECASE)
_INLINE_MATH_RE = re.compile(
    r'\$([^$\n]{1,220})\$|'
    r'((?:[A-Za-z_][A-Za-z0-9_()|\s]*=\s*)?\\(?:frac|sqrt|sum|int|prod|lim|partial|nabla|alpha|beta|gamma|theta|sigma|mu|lambda|pi|mid|cdot|times|approx|leq|geq|neq)[^{}\n$]*(?:\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}[^{}\n$]*)*)'
)


def _clean_step_label(val: Any) -> str:
    """Strip redundant 'Step 1:' prefixes since cards already display STEP N."""
    return _REDUNDANT_STEP_RE.sub('', str(val or '')).strip() or str(val or '').strip()


def _esc(val: Any) -> str:
    return html.escape(str(val or ''))


def _esc_with_inline_math(val: Any) -> str:
    """Escape text safely while marking inline `$...$` or bare LaTeX equations for local KaTeX."""
    text = str(val or '')
    if '$' not in text and '\\' not in text:
        return html.escape(text)
    out: list[str] = []
    pos = 0
    for m in _INLINE_MATH_RE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        tex = (m.group(1) or m.group(2) or '').strip()
        if tex:
            out.append(f'<span class="lp-inline-math" data-inline-latex="{html.escape(tex)}"></span>')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return ''.join(out)


def _highlight_code_with_lines(code: str, language: str, active_lines: set[int]) -> str:
    """Render deterministic Pygments syntax highlighting with progressive line spotlight."""
    try:
        lexer = get_lexer_by_name(language or 'python', stripall=False)
    except Exception:
        lexer = get_lexer_by_name('python', stripall=False)
    formatter = HtmlFormatter(nowrap=True, noclasses=True, style='monokai')
    lines = (code or '').rstrip('\n').splitlines()
    rendered_rows = []
    has_spotlight = bool(active_lines)
    for idx, line in enumerate(lines, start=1):
        hl = highlight(line, lexer, formatter).rstrip('\n')
        if not hl:
            hl = '&nbsp;'
        is_active = idx in active_lines
        bg = 'rgba(56, 189, 248, 0.20)' if is_active else 'transparent'
        border = '4px solid #38bdf8' if is_active else '4px solid transparent'
        opacity = '1' if (not has_spotlight or is_active) else '0.45'
        rendered_rows.append(
            f'<div style="display:flex;align-items:baseline;background:{bg};border-left:{border};'
            f'opacity:{opacity};padding:4px 18px 4px 14px;min-height:36px;">'
            f'<span style="width:46px;flex:0 0 46px;color:#64748b;font-size:21px;user-select:none;">{idx}</span>'
            f'<span style="white-space:pre;font-family:\'Cascadia Code\',\'Consolas\',monospace;font-size:24px;line-height:1.45;">{hl}</span>'
            f'</div>'
        )
    return ''.join(rendered_rows)


def _render_scene_body(scene: dict[str, Any], p: dict[str, str], reveal_step: int) -> str:
    st = scene.get('scene_type', 'concept_definition')
    title = _esc(scene.get('title', ''))

    if st == 'title_intro':
        prereqs = ''.join(
            f'<span style="display:inline-block;padding:10px 22px;border-radius:999px;'
            f'background:{p["card_bg"]};border:1.5px solid {p["card_border"]};color:{p["muted"]};font-size:24px;margin-right:12px;">{_esc(pr)}</span>'
            for pr in (scene.get('prerequisites') or [])[:4]
        )
        obj_op = '1' if reveal_step >= 0 else '0.2'
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;height:100%;padding:0 40px;">
          <div style="display:inline-flex;align-self:flex-start;padding:10px 24px;border-radius:999px;background:{p['accent_soft']};color:{p['accent']};font-weight:700;font-size:22px;letter-spacing:0.06em;text-transform:uppercase;margin-bottom:32px;">{_esc(scene.get('domain_badge', 'LearnPath'))}</div>
          <div style="font-size:78px;font-weight:800;color:{p['text']};line-height:1.12;letter-spacing:-0.02em;max-width:1420px;margin-bottom:28px;">{title}</div>
          <div style="font-size:34px;color:{p['muted']};line-height:1.4;max-width:1280px;margin-bottom:52px;">{_esc(scene.get('subtitle', ''))}</div>
          <div style="opacity:{obj_op};background:{p['card_bg']};border:1.5px solid {p['card_border']};border-left:8px solid {p['accent']};border-radius:20px;padding:28px 36px;max-width:1300px;margin-bottom:36px;">
            <div style="font-size:19px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:{p['accent']};margin-bottom:10px;">Learning Objective</div>
            <div style="font-size:30px;color:{p['text']};line-height:1.4;">{_esc(scene.get('learning_objective', ''))}</div>
          </div>
          {f'<div style="display:flex;flex-wrap:wrap;align-items:center;"><span style="font-size:20px;color:{p["muted"]};font-weight:700;margin-right:16px;text-transform:uppercase;letter-spacing:0.05em;">Builds on:</span>{prereqs}</div>' if prereqs else ''}
        </div>"""

    if st == 'concept_definition':
        analogy_show = reveal_step >= 1
        terms = ''.join(
            f'<div style="padding:18px 24px;border-radius:16px;background:{p["card_bg"]};border:1.5px solid {p["card_border"]};font-size:25px;font-weight:600;color:{p["text"]};">{_esc(t)}</div>'
            for t in (scene.get('key_terms') or [])[:4]
        )
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:34px;height:100%;">
          <div style="font-size:50px;font-weight:800;color:{p['text']};letter-spacing:-0.015em;">{title}</div>
          <div style="background:{p['card_bg']};border:1.5px solid {p['card_border']};border-top:6px solid {p['accent']};border-radius:24px;padding:42px 48px;box-shadow:0 12px 30px rgba(0,0,0,0.04);">
            <div style="font-size:21px;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:{p['accent']};margin-bottom:14px;">{_esc(scene.get('term', ''))}</div>
            <div style="font-size:36px;color:{p['text']};line-height:1.45;font-weight:500;">{_esc_with_inline_math(scene.get('formal_statement', ''))}</div>
          </div>
          {f'<div style="opacity:{"1" if analogy_show else "0.18"};background:{p["accent2_soft"]};border:1.5px solid {p["accent2"]};border-radius:20px;padding:28px 36px;"><div style="font-size:19px;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:{p["accent2"]};margin-bottom:8px;">Intuition / Analogy</div><div style="font-size:28px;color:{p["text"]};line-height:1.4;">{_esc_with_inline_math(scene.get("analogy", ""))}</div></div>' if scene.get('analogy') else ''}
          {f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px;opacity:{"1" if reveal_step >= 1 else "0.28"};">{terms}</div>' if terms else ''}
        </div>"""

    if st == 'equation_derivation':
        steps = scene.get('steps') or []
        cards = []
        for idx, step in enumerate(steps):
            visible = idx <= reveal_step
            active = idx == min(reveal_step, len(steps) - 1)
            op = '1' if visible else '0.14'
            border = f'2.5px solid {p["accent"]}' if active else f'1.5px solid {p["card_border"]}'
            shadow = '0 14px 32px rgba(15,118,110,0.12)' if active else 'none'
            cards.append(
                f'<div style="opacity:{op};background:{p["card_bg"]};border:{border};box-shadow:{shadow};'
                f'border-radius:20px;padding:24px 34px;display:flex;align-items:center;gap:30px;">'
                f'<div style="flex:0 0 250px;">'
                f'<div style="font-size:19px;font-weight:800;color:{p["accent"]};text-transform:uppercase;letter-spacing:0.06em;">Step {idx + 1}</div>'
                f'<div style="font-size:26px;font-weight:700;color:{p["text"]};margin-top:4px;">{_esc(_clean_step_label(step.get("label", "")))}</div>'
                f'</div>'
                f'<div style="flex:1;font-size:38px;color:{p["text"]};text-align:center;" data-latex="{_esc(step.get("latex", ""))}"></div>'
                f'<div style="flex:0 0 340px;font-size:22px;color:{p["muted"]};line-height:1.35;">{_esc_with_inline_math(step.get("note", ""))}</div>'
                f'</div>'
            )
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:24px;height:100%;">
          <div>
            <div style="font-size:48px;font-weight:800;color:{p['text']};">{title}</div>
            {f'<div style="font-size:26px;color:{p["muted"]};margin-top:8px;">{_esc(scene.get("context_line", ""))}</div>' if scene.get('context_line') else ''}
          </div>
          <div style="display:flex;flex-direction:column;gap:20px;">{''.join(cards)}</div>
        </div>"""

    if st == 'math_plot':
        uri = render_chart_data_uri(scene, p, reveal_step=reveal_step)
        callout = scene.get('callout', '')
        return f"""
        <div style="display:flex;flex-direction:column;gap:22px;height:100%;justify-content:center;">
          <div style="font-size:48px;font-weight:800;color:{p['text']};">{title}</div>
          <div style="display:flex;gap:32px;align-items:stretch;">
            <div style="flex:1;background:{p['card_bg']};border:1.5px solid {p['card_border']};border-radius:24px;padding:24px;display:flex;align-items:center;justify-content:center;">
              <img src="{uri}" style="max-width:100%;max-height:610px;border-radius:12px;" />
            </div>
            <div style="flex:0 0 430px;display:flex;flex-direction:column;justify-content:center;gap:22px;">
              {f'<div style="background:{p["card_bg"]};border:1.5px solid {p["card_border"]};border-radius:20px;padding:28px;font-size:26px;color:{p["text"]};line-height:1.45;">{_esc(scene.get("caption", ""))}</div>' if scene.get('caption') else ''}
              {f'<div style="background:{p["accent_soft"]};border-left:6px solid {p["accent"]};border-radius:16px;padding:24px 26px;font-size:24px;font-weight:600;color:{p["text"]};line-height:1.4;opacity:{"1" if reveal_step >= 1 else "0.25"};">{_esc(callout)}</div>' if callout else ''}
            </div>
          </div>
        </div>"""

    if st == 'process_flow':
        nodes = scene.get('nodes') or []
        cols = []
        for idx, node in enumerate(nodes):
            visible = idx <= reveal_step
            active = idx == min(reveal_step, len(nodes) - 1)
            op = '1' if visible else '0.18'
            border = f'3px solid {p["accent"]}' if active else f'1.5px solid {p["card_border"]}'
            bg_badge = p['accent'] if active else p['muted']
            tag_val = node.get('tag', '')
            tag_html = (
                f'<div style="align-self:flex-start;padding:6px 14px;border-radius:999px;'
                f'background:{p["accent_soft"]};color:{p["accent"]};font-size:18px;font-weight:700;">'
                f'{_esc(tag_val)}</div>'
                if tag_val
                else ''
            )
            cols.append(
                f'<div style="flex:1;opacity:{op};background:{p["card_bg"]};border:{border};border-radius:22px;padding:30px 26px;display:flex;flex-direction:column;gap:14px;min-height:330px;">'
                f'<div style="width:52px;height:52px;border-radius:50%;background:{bg_badge};color:#ffffff;font-size:25px;font-weight:800;display:flex;align-items:center;justify-content:center;">{idx + 1}</div>'
                f'<div style="font-size:28px;font-weight:800;color:{p["text"]};line-height:1.25;">{_esc(node.get("label", ""))}</div>'
                f'<div style="font-size:23px;color:{p["muted"]};line-height:1.4;flex:1;">{_esc(node.get("detail", ""))}</div>'
                f'{tag_html}'
                f'</div>'
            )
            if idx < len(nodes) - 1:
                arrow_col = p['accent'] if idx < reveal_step else p['card_border']
                cols.append(
                    f'<div style="flex:0 0 42px;display:flex;align-items:center;justify-content:center;">'
                    f'<svg width="42" height="32" viewBox="0 0 42 32"><path d="M2 16 H36 M26 6 L37 16 L26 26" fill="none" stroke="{arrow_col}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>'
                    f'</div>'
                )
        outcome = scene.get('outcome_note', '')
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:34px;height:100%;">
          <div>
            <div style="font-size:48px;font-weight:800;color:{p['text']};">{title}</div>
            {f'<div style="font-size:26px;color:{p["muted"]};margin-top:8px;">{_esc(scene.get("subtitle", ""))}</div>' if scene.get('subtitle') else ''}
          </div>
          <div style="display:flex;align-items:stretch;gap:8px;">{''.join(cols)}</div>
          {f'<div style="opacity:{"1" if reveal_step >= len(nodes) - 1 else "0.22"};background:{p["accent_soft"]};border-left:6px solid {p["accent"]};border-radius:16px;padding:22px 30px;font-size:25px;color:{p["text"]};font-weight:600;">{_esc(outcome)}</div>' if outcome else ''}
        </div>"""

    if st == 'comparison_split':
        left_items = ''.join(f'<li style="font-size:27px;line-height:1.45;margin-bottom:18px;color:{p["text"]};">{_esc(x)}</li>' for x in (scene.get('left_points') or [])[:4])
        right_items = ''.join(f'<li style="font-size:27px;line-height:1.45;margin-bottom:18px;color:{p["text"]};">{_esc(x)}</li>' for x in (scene.get('right_points') or [])[:4])
        right_op = '1' if reveal_step >= 1 else '0.18'
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:30px;height:100%;">
          <div style="font-size:48px;font-weight:800;color:{p['text']};">{title}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:36px;">
            <div style="background:{p['card_bg']};border:1.5px solid {p['card_border']};border-top:8px solid {p['accent']};border-radius:24px;padding:38px 42px;">
              <div style="font-size:32px;font-weight:800;color:{p['accent']};margin-bottom:24px;">{_esc(scene.get('left_heading', ''))}</div>
              <ul style="padding-left:28px;margin:0;">{left_items}</ul>
            </div>
            <div style="opacity:{right_op};background:{p['card_bg']};border:1.5px solid {p['card_border']};border-top:8px solid {p['accent2']};border-radius:24px;padding:38px 42px;">
              <div style="font-size:32px;font-weight:800;color:{p['accent2']};margin-bottom:24px;">{_esc(scene.get('right_heading', ''))}</div>
              <ul style="padding-left:28px;margin:0;">{right_items}</ul>
            </div>
          </div>
          {f'<div style="opacity:{"1" if reveal_step >= 1 else "0.22"};background:{p["accent_soft"]};border-radius:16px;padding:22px 30px;font-size:25px;font-weight:600;color:{p["text"]};">Takeaway: {_esc(scene.get("takeaway", ""))}</div>' if scene.get('takeaway') else ''}
        </div>"""

    if st == 'code_walkthrough':
        highlights = scene.get('highlights') or []
        step_idx = min(reveal_step, len(highlights) - 1) if highlights else -1
        active_lines = set(highlights[step_idx].get('lines', [])) if step_idx >= 0 else set()
        note_text = highlights[step_idx].get('note', '') if step_idx >= 0 else ''
        code_html = _highlight_code_with_lines(scene.get('code', ''), scene.get('language', 'python'), active_lines)
        out_prev = scene.get('output_preview', '')
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:24px;height:100%;">
          <div style="font-size:46px;font-weight:800;color:{p['text']};">{title}</div>
          <div style="display:flex;gap:30px;align-items:stretch;">
            <div style="flex:1.55;background:{p['code_bg']};border-radius:22px;overflow:hidden;border:1.5px solid #334155;">
              <div style="display:flex;align-items:center;justify-content:space-between;padding:14px 22px;background:rgba(255,255,255,0.06);border-bottom:1px solid rgba(255,255,255,0.08);">
                <div style="display:flex;gap:8px;"><span style="width:12px;height:12px;border-radius:50%;background:#ef4444;"></span><span style="width:12px;height:12px;border-radius:50%;background:#f59e0b;"></span><span style="width:12px;height:12px;border-radius:50%;background:#22c55e;"></span></div>
                <div style="font-size:18px;color:#94a3b8;font-family:monospace;text-transform:uppercase;">{_esc(scene.get('language', 'python'))}</div>
              </div>
              <div style="padding:18px 0;">{code_html}</div>
            </div>
            <div style="flex:0.85;display:flex;flex-direction:column;gap:20px;justify-content:center;">
              <div style="background:{p['card_bg']};border:1.5px solid {p['card_border']};border-left:7px solid {p['accent']};border-radius:20px;padding:28px 30px;">
                <div style="font-size:18px;font-weight:800;text-transform:uppercase;letter-spacing:0.06em;color:{p['accent']};margin-bottom:10px;">Focus • Beat {max(1, step_idx + 1)}/{max(1, len(highlights))}</div>
                <div style="font-size:26px;color:{p['text']};line-height:1.45;">{_esc(note_text)}</div>
              </div>
              {f'<div style="background:{p["code_bg"]};border-radius:18px;padding:22px 26px;color:#e2e8f0;font-family:monospace;font-size:21px;opacity:{"1" if reveal_step >= max(0, len(highlights) - 1) else "0.28"};"><div style="font-size:16px;color:#64748b;text-transform:uppercase;margin-bottom:8px;">Output</div>{_esc(out_prev)}</div>' if out_prev else ''}
            </div>
          </div>
        </div>"""

    if st == 'worked_example':
        steps = scene.get('worked_steps') or scene.get('steps') or []
        cards = []
        for idx, s in enumerate(steps):
            vis = idx <= reveal_step
            cards.append(
                f'<div style="opacity:{"1" if vis else "0.14"};background:{p["card_bg"]};border:1.5px solid {p["card_border"]};border-radius:18px;padding:22px 30px;display:flex;gap:22px;align-items:baseline;">'
                f'<span style="flex:0 0 42px;height:42px;border-radius:12px;background:{p["accent_soft"]};color:{p["accent"]};font-size:22px;font-weight:800;display:inline-flex;align-items:center;justify-content:center;">{idx + 1}</span>'
                f'<div><div style="font-size:24px;font-weight:800;color:{p["text"]};">{_esc(s.get("heading", ""))}</div>'
                f'<div style="font-size:24px;color:{p["muted"]};margin-top:4px;line-height:1.38;">{_esc(s.get("detail", ""))}</div></div>'
                f'</div>'
            )
        show_ans = reveal_step >= max(1, len(steps) - 1)
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:22px;height:100%;">
          <div style="font-size:46px;font-weight:800;color:{p['text']};">{title}</div>
          <div style="background:{p['accent2_soft']};border-left:7px solid {p['accent2']};border-radius:16px;padding:20px 28px;font-size:27px;font-weight:600;color:{p['text']};">{_esc(scene.get('problem_statement', ''))}</div>
          <div style="display:flex;flex-direction:column;gap:14px;">{''.join(cards)}</div>
          <div style="opacity:{"1" if show_ans else "0.16"};background:{p['success_soft']};border:2px solid {p['success']};border-radius:18px;padding:22px 30px;font-size:29px;font-weight:800;color:{p['success']};">Result: {_esc(scene.get('final_answer', ''))}</div>
        </div>"""

    if st == 'knowledge_check':
        reveal_answer = reveal_step >= 1
        correct_idx = int(scene.get('correct_index', 0))
        opts = []
        for idx, opt in enumerate(scene.get('options') or []):
            is_c = idx == correct_idx and reveal_answer
            bg = p['success_soft'] if is_c else p['card_bg']
            bd = f'3px solid {p["success"]}' if is_c else f'1.5px solid {p["card_border"]}'
            tc = p['success'] if is_c else p['text']
            letter = chr(65 + idx)
            opts.append(
                f'<div style="background:{bg};border:{bd};border-radius:18px;padding:22px 28px;font-size:27px;font-weight:{"800" if is_c else "500"};color:{tc};display:flex;align-items:center;gap:18px;">'
                f'<span style="width:42px;height:42px;border-radius:12px;background:{p["success"] if is_c else p["accent_soft"]};color:{"#fff" if is_c else p["accent"]};font-weight:800;display:inline-flex;align-items:center;justify-content:center;">{letter}</span>'
                f'<span>{_esc(opt)}</span>'
                f'</div>'
            )
        return f"""
        <div style="display:flex;flex-direction:column;justify-content:center;gap:26px;height:100%;">
          <div style="display:inline-flex;align-self:flex-start;padding:8px 20px;border-radius:999px;background:{p['accent2_soft']};color:{p['accent2']};font-weight:800;font-size:20px;text-transform:uppercase;letter-spacing:0.06em;">Quick Check</div>
          <div style="font-size:44px;font-weight:800;color:{p['text']};line-height:1.25;">{_esc(scene.get('question', ''))}</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:20px;">{''.join(opts)}</div>
          <div style="opacity:{"1" if reveal_answer else "0"};background:{p['success_soft']};border-left:7px solid {p['success']};border-radius:16px;padding:22px 28px;font-size:25px;color:{p['text']};line-height:1.4;"><strong>Explanation:</strong> {_esc(scene.get('explanation', ''))}</div>
        </div>"""

    # summary_takeaways
    rows = ''.join(
        f'<div style="opacity:{"1" if i <= reveal_step + 1 else "0.22"};display:flex;gap:22px;align-items:center;background:{p["card_bg"]};border:1.5px solid {p["card_border"]};border-radius:20px;padding:26px 32px;">'
        f'<span style="width:48px;height:48px;border-radius:50%;background:{p["accent"]};color:#fff;font-size:24px;font-weight:800;display:inline-flex;align-items:center;justify-content:center;flex:0 0 48px;">{i + 1}</span>'
        f'<span style="font-size:30px;color:{p["text"]};font-weight:600;line-height:1.35;">{_esc(t)}</span></div>'
        for i, t in enumerate((scene.get('takeaways') or [])[:4])
    )
    return f"""
    <div style="display:flex;flex-direction:column;justify-content:center;gap:26px;height:100%;">
      <div style="font-size:52px;font-weight:800;color:{p['text']};">{title}</div>
      <div style="display:flex;flex-direction:column;gap:18px;">{rows}</div>
      {f'<div style="font-size:25px;color:{p["muted"]};font-weight:600;margin-top:8px;">Next step: {_esc(scene.get("next_step", ""))}</div>' if scene.get('next_step') else ''}
    </div>"""


def build_scene_html(
    scene: dict[str, Any],
    *,
    theme: str,
    scene_index: int,
    total_scenes: int,
    reveal_step: int,
    course_topic: str,
) -> str:
    """Wrap trusted scene markup with offline KaTeX, strict CSP, and LearnPath progress chrome."""
    palette = PALETTES.get(theme, PALETTES['editorial_warm'])
    katex_dir = _find_katex_dist()
    katex_head = ''
    katex_script = ''
    if katex_dir:
        css_uri = (katex_dir / 'katex.min.css').resolve().as_uri()
        js_uri = (katex_dir / 'katex.min.js').resolve().as_uri()
        katex_head = f'<link rel="stylesheet" href="{_esc(css_uri)}"><script src="{_esc(js_uri)}"></script>'
        katex_script = """<script>
document.querySelectorAll('[data-latex]').forEach(el => {
  const tex = el.getAttribute('data-latex') || '';
  if (window.katex && tex) {
    try { window.katex.render(tex, el, { displayMode: true, throwOnError: false }); }
    catch (e) { el.textContent = tex; }
  } else { el.textContent = tex; }
});
document.querySelectorAll('[data-inline-latex]').forEach(el => {
  const tex = el.getAttribute('data-inline-latex') || '';
  if (window.katex && tex) {
    try { window.katex.render(tex, el, { displayMode: false, throwOnError: false }); }
    catch (e) { el.textContent = tex; }
  } else { el.textContent = tex; }
});
</script>"""

    body = _render_scene_body(scene, palette, reveal_step)
    pct = round((scene_index / max(1, total_scenes)) * 100)
    chapter = _esc(scene.get('chapter_title', ''))
    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src file: 'unsafe-inline'; style-src file: 'unsafe-inline'; font-src file:; img-src file: data:;">
{katex_head}
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0; width: {FRAME_W}px; height: {FRAME_H}px; overflow: hidden;
    background: {palette['bg']};
    font-family: 'Segoe UI', 'Inter', Helvetica, Arial, sans-serif;
    color: {palette['text']};
  }}
</style>
</head>
<body>
  <div id="scene-root" style="width:{FRAME_W}px;height:{FRAME_H}px;padding:44px 86px 54px 86px;display:flex;flex-direction:column;overflow:hidden;">
    <div style="display:flex;align-items:center;justify-content:space-between;height:44px;margin-bottom:14px;flex:0 0 44px;">
      <div style="display:flex;align-items:center;gap:14px;">
        <span style="width:12px;height:12px;border-radius:3px;background:{palette['accent']};display:inline-block;"></span>
        <span style="font-size:20px;font-weight:700;color:{palette['muted']};letter-spacing:0.03em;">{_esc(course_topic)}</span>
        <span style="color:{palette['card_border']};">•</span>
        <span style="font-size:20px;font-weight:600;color:{palette['accent']};">{chapter}</span>
      </div>
      <div style="font-size:19px;font-weight:700;color:{palette['muted']};">Scene {scene_index} / {total_scenes}</div>
    </div>
    <div id="scene-content" style="flex:1;min-height:0;overflow:hidden;">
      {body}
    </div>
    <div style="height:8px;margin-top:18px;background:{palette['card_border']};border-radius:999px;overflow:hidden;flex:0 0 8px;">
      <div style="width:{pct}%;height:100%;background:{palette['accent']};border-radius:999px;"></div>
    </div>
  </div>
  {katex_script}
</body>
</html>"""


def render_frames_batch(
    jobs: list[dict[str, Any]],
    workdir: str,
) -> list[dict[str, Any]]:
    """Render all progressive beat PNGs in a single Chromium browser session & check DOM overflow."""
    from playwright.sync_api import sync_playwright

    overflow_checks: list[dict[str, Any]] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={'width': FRAME_W, 'height': FRAME_H})
            page.route(
                '**/*',
                lambda route: route.continue_()
                if route.request.url.startswith(('file:', 'data:'))
                else route.abort(),
            )
            for item in jobs:
                html_path = os.path.join(workdir, f'frame_{uuid.uuid4().hex[:8]}.html')
                with open(html_path, 'w', encoding='utf-8') as f:
                    f.write(item['html'])
                page.goto(Path(html_path).resolve().as_uri(), wait_until='load', timeout=20000)
                page.wait_for_timeout(120)
                dims = page.evaluate("""() => {
                  const c = document.getElementById('scene-content');
                  return c ? { sw: c.scrollWidth, cw: c.clientWidth, sh: c.scrollHeight, ch: c.clientHeight } : { sw: 0, cw: 0, sh: 0, ch: 0 };
                }""")
                overflow = (dims['sw'] > dims['cw'] + 6) or (dims['sh'] > dims['ch'] + 6)
                overflow_checks.append({
                    'scene_id': item['scene_id'],
                    'reveal_step': item['reveal_step'],
                    'overflow': overflow,
                    'dims': dims,
                })
                page.screenshot(path=item['output_png'])
        finally:
            browser.close()
    return overflow_checks
