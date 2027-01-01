"""Hardened 3-stage video generation pipeline (Gemini blueprint -> safe HTML -> FFmpeg).

Security fixes applied:
- SEC-09: DuckDuckGo image retrieval is disabled by default (ENABLE_DDGS_IMAGE_SEARCH=False).
  When explicitly enabled, URLs are strictly validated (https only, no private/loopback/
  link-local/reserved IPs after DNS resolution, redirect re-checks, 5 MB streaming cap,
  Content-Type check, Image.MAX_IMAGE_PIXELS guard).
- SEC-10: All slide text is HTML-escaped with ``html.escape()``, templates include a strict
  CSP blocking scripts/remote loads, and Playwright aborts all non-file:// requests.
- BUG-04: Safe FFmpeg concat escaping and full cleanup of intermediate artifacts in ``finally``.
"""

import asyncio
import html
import ipaddress
import logging
import os
import shutil
import socket
import subprocess
import tempfile
import uuid
from io import BytesIO
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from django.conf import settings
from PIL import Image

from api.services.ai import invoke_structured
from api.services.ai.prompts import VIDEO_BLUEPRINT_PROMPT
from api.services.ai.schemas import VideoBlueprintOutput

logger = logging.getLogger(__name__)

SLIDE_W, SLIDE_H = 1920, 1080
TTS_VOICE = 'en-US-ChristopherNeural'
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_REDIRECTS = 3
Image.MAX_IMAGE_PIXELS = 25_000_000  # Protect against decompression bombs


def _is_public_ip(host: str) -> bool:
    """Resolve hostname and ensure EVERY address is globally routable."""
    if not host:
        return False
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False
    if not infos:
        return False
    for info in infos:
        ip_str = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
        except ValueError:
            return False
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            return False
    return True


def safe_download_image(image_url: str, output_path: str) -> bool:
    """SSRF-safe HTTPS-only image download with redirect validation and streaming size cap."""
    current_url = image_url
    for _ in range(MAX_IMAGE_REDIRECTS + 1):
        parsed = urlparse(current_url)
        if parsed.scheme != 'https' or not parsed.hostname:
            return False
        if not _is_public_ip(parsed.hostname):
            logger.warning('Blocked non-public image host during slide generation')
            return False

        with requests.get(
            current_url,
            timeout=15,
            stream=True,
            allow_redirects=False,
            headers={'User-Agent': 'LearnPathBot/1.0'},
        ) as resp:
            if resp.status_code in (301, 302, 303, 307, 308):
                location = resp.headers.get('Location')
                if not location:
                    return False
                current_url = urljoin(current_url, location)
                continue

            if resp.status_code != 200:
                return False

            ctype = (resp.headers.get('Content-Type') or '').split(';')[0].strip().lower()
            if not ctype.startswith('image/'):
                return False

            buf = BytesIO()
            total = 0
            for chunk in resp.iter_content(chunk_size=16384):
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    return False
                buf.write(chunk)

            buf.seek(0)
            img = Image.open(buf).convert('RGB')
            img.save(output_path, format='PNG')
            return True

    return False


class VideoGeneratorService:
    def __init__(self, task_id: str, *, user=None):
        self.task_id = str(uuid.UUID(str(task_id)))
        self.user = user
        self.output_dir = os.path.join(settings.MEDIA_ROOT, 'videos')
        os.makedirs(self.output_dir, exist_ok=True)

    def _update_task(self, **fields):
        from api.models import VideoTask
        VideoTask.objects.filter(pk=self.task_id).update(**fields)

    def stage1_generate_blueprint(self, topic: str, content: Optional[str] = None) -> dict:
        blueprint, _ = invoke_structured(
            VIDEO_BLUEPRINT_PROMPT,
            {
                'topic': topic[:200],
                'content': (content or topic)[:5000],
            },
            VideoBlueprintOutput,
            activity_type='video_generation',
            user=self.user,
            temperature=0.35,
            max_output_tokens=3072,
        )
        return blueprint.model_dump()

    def stage2_get_template(self, theme: str) -> str:
        palettes = {
            'modern_dark': ('linear-gradient(160deg,#0d1117 0%,#161b22 40%,#1a1a2e 100%)', '#ffffff', '#58a6ff', '#c9d1d9', 'rgba(88,166,255,0.10)'),
            'light_minimal': ('#fafbfc', '#1a1a2e', '#0969da', '#24292f', 'rgba(9,105,218,0.08)'),
            'gradient_academic': ('linear-gradient(135deg,#1a1a3e 0%,#2d1b4e 40%,#0f0c29 100%)', '#f5e6c8', '#d4a947', '#e8e0d0', 'rgba(212,169,71,0.10)'),
        }
        bg, title_col, accent, text_col, card_bg = palettes.get(theme, palettes['modern_dark'])
        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src file: data:; style-src 'unsafe-inline';">
</head>
<body style="margin:0;padding:0;width:{SLIDE_W}px;height:{SLIDE_H}px;background:{bg};font-family:'Segoe UI',Helvetica,Arial,sans-serif;overflow:hidden;">
  <div style="display:flex;width:{SLIDE_W}px;height:{SLIDE_H}px;box-sizing:border-box;padding:70px 80px;">
    <div style="flex:0 0 60%;display:flex;flex-direction:column;justify-content:center;padding-right:60px;">
      <div style="border-left:6px solid {accent};padding-left:28px;margin-bottom:44px;">
        <div style="font-size:52px;font-weight:800;color:{title_col};line-height:1.25;">{{{{TITLE}}}}</div>
      </div>
      <div style="padding-left:34px;color:{text_col};">{{{{CONTENT}}}}</div>
    </div>
    <div style="flex:0 0 40%;display:flex;align-items:center;justify-content:center;background:{card_bg};border-radius:24px;padding:30px;">
      {{{{IMAGE}}}}
    </div>
  </div>
</body>
</html>"""

    def populate_template(self, template_html: str, slide: dict, image_path: Optional[str]) -> str:
        safe_title = html.escape(str(slide.get('title', '')))
        items = []
        for bullet in slide.get('sub_points', [])[:5]:
            safe_bullet = html.escape(str(bullet))
            items.append(
                f'<div style="font-size:34px;line-height:1.45;margin-bottom:24px;">• {safe_bullet}</div>'
            )
        content_html = ''.join(items)

        if image_path and os.path.exists(image_path):
            safe_uri = html.escape(Path(image_path).resolve().as_uri(), quote=True)
            image_html = f'<img src="{safe_uri}" style="max-width:100%;max-height:100%;border-radius:16px;object-fit:contain;" />'
        else:
            image_html = '<div style="width:220px;height:220px;border-radius:50%;background:rgba(128,128,128,0.18);"></div>'

        return (
            template_html
            .replace('{{TITLE}}', safe_title)
            .replace('{{CONTENT}}', content_html)
            .replace('{{IMAGE}}', image_html)
        )

    def _screenshot_html(self, html_content: str, output_png: str, workdir: str) -> str:
        try:
            from playwright.sync_api import sync_playwright

            html_path = os.path.join(workdir, f'slide_{uuid.uuid4().hex[:8]}.html')
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(html_content)

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    page = browser.new_page(viewport={'width': SLIDE_W, 'height': SLIDE_H})
                    # Block all outbound network requests from headless browser
                    page.route(
                        '**/*',
                        lambda route: route.continue_() if route.request.url.startswith(('file:', 'data:')) else route.abort(),
                    )
                    page.goto(Path(html_path).resolve().as_uri(), wait_until='load', timeout=15000)
                    page.screenshot(path=output_png)
                finally:
                    browser.close()
            return output_png
        except Exception as exc:
            logger.warning('Playwright unavailable (%s); rendering clean PIL fallback slide', exc.__class__.__name__)
            img = Image.new('RGB', (SLIDE_W, SLIDE_H), color='#0d1117')
            img.save(output_png, format='PNG')
            return output_png

    def _fetch_slide_image(self, image_prompt: str, output_path: str) -> Optional[str]:
        if not getattr(settings, 'ENABLE_DDGS_IMAGE_SEARCH', False):
            return None
        try:
            from duckduckgo_search import DDGS
            with DDGS() as ddgs:
                for res in ddgs.images(f'{image_prompt[:120]} educational diagram', max_results=5):
                    url = res.get('image') or res.get('thumbnail')
                    if url and safe_download_image(url, output_path):
                        return output_path
        except Exception as exc:
            logger.warning('Slide image lookup failed (%s)', exc.__class__.__name__)
        return None

    def _generate_tts_sync(self, text: str, output_mp3: str) -> bool:
        import edge_tts

        async def _run():
            await edge_tts.Communicate(text, TTS_VOICE).save(output_mp3)

        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(_run())
            return os.path.exists(output_mp3) and os.path.getsize(output_mp3) > 0
        finally:
            loop.close()

    def _probe_duration(self, audio_path: str) -> float:
        ffprobe = shutil.which('ffprobe')
        if not ffprobe:
            return 10.0
        try:
            res = subprocess.run(  # noqa: S603 - resolved ffprobe path, arg list
                [ffprobe, '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', audio_path],
                capture_output=True, text=True, timeout=30, check=True,
            )
            return float(res.stdout.strip())
        except Exception:
            return 10.0

    def _render_clip(self, slide_png: str, audio_mp3: str, output_mp4: str) -> bool:
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg:
            raise RuntimeError('FFmpeg is required to render video clips.')
        duration = self._probe_duration(audio_mp3)
        cmd = [
            ffmpeg, '-y',
            '-loop', '1', '-i', slide_png,
            '-i', audio_mp3,
            '-c:v', 'libx264', '-tune', 'stillimage',
            '-c:a', 'aac', '-b:a', '192k',
            '-pix_fmt', 'yuv420p',
            '-t', str(duration),
            '-shortest',
            '-vf', f'scale={SLIDE_W}:{SLIDE_H}:force_original_aspect_ratio=decrease,pad={SLIDE_W}:{SLIDE_H}:(ow-iw)/2:(oh-ih)/2',
            output_mp4,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)  # noqa: S603 - resolved ffmpeg path, arg list
        return res.returncode == 0

    def _concat_clips(self, clip_paths: list[str], output_mp4: str, workdir: str) -> bool:
        ffmpeg = shutil.which('ffmpeg')
        if not ffmpeg or not clip_paths:
            return False
        list_file = os.path.join(workdir, 'clips.txt')
        with open(list_file, 'w', encoding='utf-8') as f:
            for p in clip_paths:
                escaped = os.path.abspath(p).replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")
        cmd = [ffmpeg, '-y', '-f', 'concat', '-safe', '0', '-i', list_file, '-c', 'copy', output_mp4]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)  # noqa: S603 - resolved ffmpeg path, arg list
        return res.returncode == 0

    def run(self, topic: str, content: Optional[str] = None) -> tuple[str, dict, int]:
        """Run full pipeline inside a temp workdir; write ONLY final MP4 to MEDIA_ROOT."""
        self._update_task(status='processing', progress_message='Stage 1: Generating video blueprint...')
        blueprint = self.stage1_generate_blueprint(topic, content=content)
        slides = blueprint.get('slides', [])
        if not slides:
            raise RuntimeError('Blueprint contains no slides.')

        self._update_task(script_data=blueprint, progress_message='Stage 2: Building slide templates...')
        template = self.stage2_get_template(blueprint.get('theme', 'modern_dark'))

        workdir = tempfile.mkdtemp(prefix=f'video_{self.task_id[:8]}_')
        final_path = os.path.join(self.output_dir, f'video_{self.task_id}.mp4')
        clips: list[str] = []

        try:
            for idx, slide in enumerate(slides, start=1):
                self._update_task(progress_message=f'Stage 3: Rendering slide {idx}/{len(slides)}')
                img_path = self._fetch_slide_image(
                    slide.get('image_prompt', ''),
                    os.path.join(workdir, f'img_{idx:02d}.png'),
                )
                populated = self.populate_template(template, slide, img_path)
                png_path = os.path.join(workdir, f'slide_{idx:02d}.png')
                self._screenshot_html(populated, png_path, workdir)

                mp3_path = os.path.join(workdir, f'narration_{idx:02d}.mp3')
                if not self._generate_tts_sync(slide['narration'], mp3_path):
                    continue

                mp4_path = os.path.join(workdir, f'clip_{idx:02d}.mp4')
                if self._render_clip(png_path, mp3_path, mp4_path):
                    clips.append(mp4_path)

            if not clips or not self._concat_clips(clips, final_path, workdir):
                raise RuntimeError('Failed to render and merge video clips.')

            duration = int(self._probe_duration(final_path))
            return final_path, blueprint, duration
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
