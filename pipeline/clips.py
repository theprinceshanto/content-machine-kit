"""Export the animated scenes of a visuals.html as one MP4 per scene.

    python pipeline/clips.py content/videos/<slug>            all scenes
    python pipeline/clips.py content/videos/<slug> 03 06      only these

Each scene is <section class="clip" id="03-name" data-seconds="10">. Animations must be
CSS animations: they are paused and stepped frame by frame, so the output is exact.
Needs Playwright (see docs/setup.md), and `pip install imageio-ffmpeg` (or ffmpeg on PATH).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import content

FPS = 30
WIDTH, HEIGHT = 1080, 1920


def ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def main(argv):
    if not argv:
        sys.exit(__doc__)
    folder = Path(argv[0]).resolve()
    source = folder / "visuals.html"
    if not source.is_file():
        sys.exit(f"No visuals.html in {folder}")
    clips, stills = folder / "clips", folder / "stills"
    clips.mkdir(exist_ok=True)
    stills.mkdir(exist_ok=True)
    from playwright.sync_api import sync_playwright

    content.write_brand_css()
    exe = ffmpeg()
    fonts = content.BRAND["fonts"]

    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.environ.get("PIPELINE_BROWSER") or content.config()["browser"] or None)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        page.goto(source.as_uri())
        page.wait_for_load_state("networkidle")
        # Hidden scenes request no fonts, so ask for them before the first frame.
        loaded = page.evaluate(
            "async wanted => (await Promise.all(wanted.map(f => document.fonts.load(f)))).every(f => f.length > 0)",
            [f"400 40px '{fonts['sans']}'", f"500 40px '{fonts['sans']}'", f"400 40px '{fonts['mono']}'"])
        if fonts.get("stylesheet") and not loaded:
            sys.exit("The brand fonts did not load; check brand.json and the internet connection.")
        scenes = page.evaluate(
            "[...document.querySelectorAll('section.clip')].map(s => [s.id, Number(s.dataset.seconds)])")
        wanted = [s for s in scenes if len(argv) == 1 or s[0].split("-")[0] in argv[1:]]
        if not wanted:
            sys.exit("No matching scenes.")
        for name, seconds in wanted:
            page.evaluate(
                """id => {
                    document.querySelectorAll('section.clip').forEach(s => s.classList.toggle('on', s.id === id));
                    document.body.offsetHeight;
                    document.getAnimations().forEach(a => a.pause());
                }""", name)
            target = clips / f"{name}.mp4"
            encoder = subprocess.Popen(
                [exe, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(target)],
                stdin=subprocess.PIPE)
            frames = round(seconds * FPS)
            for frame in range(frames):
                page.evaluate("t => document.getAnimations().forEach(a => a.currentTime = t)", frame * 1000 / FPS)
                encoder.stdin.write(page.screenshot(type="jpeg", quality=95))
            encoder.stdin.close()
            if encoder.wait():
                sys.exit(f"ffmpeg failed on {name}")
            page.screenshot(path=str(stills / f"{name}.png"))
            print(f"wrote {target.name}  {seconds}s", flush=True)
        browser.close()


if __name__ == "__main__":
    main(sys.argv[1:])
