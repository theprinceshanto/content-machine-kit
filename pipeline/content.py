"""Content Machine Kit pipeline: script note -> web note -> website + carousel -> social posts.

Claude and Codex both run this file, so the rules for publishing live in one place.
The writing and fact-checking are done by the agent (see ../AGENTS.md); everything
that changes the website goes through here.

    python pipeline/content.py list-new              scripts waiting for conversion
    python pipeline/content.py preview "<web note>"  check a web note, render its carousel
    python pipeline/content.py mark-converted "<script note>" "<web note>"
    python pipeline/content.py publish-due [--dry-run]
    python pipeline/content.py task-done "<web note>"
    python pipeline/content.py rebuild-all           re-render every carousel (after changing the look)
    python pipeline/content.py dry-run "<web note>"     show what publishing and posting would do; no Buffer, no website
    python pipeline/content.py check                    verify the setup: tools, settings, vault, Clarity, website
    python pipeline/content.py post-prepare [--dry-run] put due carousels online, list posts for Buffer
    python pipeline/content.py post-record "<web note>" linkedin=<id> instagram=<id>
    python pipeline/content.py post-plan "<web note>"   choose posting times for posts that already exist
    python pipeline/content.py post-cleanup [--statuses file.json]   remove files once posts are sent

Settings come from `config.json` and `brand.json` in the repository root. Until you create them, the
`.example.json` files are used, which allows previews and dry runs but not publishing or posting.

Every command prints JSON. Exit code 0 = no problems, 1 = something needs attention.
"""
import argparse
import datetime as dt
import html
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import figures

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ.get("PIPELINE_CONFIG", ROOT / "config.json"))
CONFIG_EXAMPLE = ROOT / "config.example.json"
BRAND_FILE = Path(os.environ.get("PIPELINE_BRAND", ROOT / "brand.json"))
BRAND_EXAMPLE = ROOT / "brand.example.json"


def load_json(path, fallback):
    source = path if path.is_file() else fallback
    try:
        return json.loads(source.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise SystemExit(f"{source} is not valid JSON: {error}")


def config():
    base = {"vault": "vault-template", "website": "website", "content_dir": "src/content/writing",
            "url_path": "writing", "build": "npm run build", "browser": "", "site_url": "https://example.com",
            "mode": "draft", "grace_days": 2, "stray_days": 14, "channels": {}}
    base.update(load_json(CONFIG, CONFIG_EXAMPLE))
    return base


def setting_path(env, value):
    """A folder from the environment, else from the config; relative paths start at the repository root."""
    path = Path(os.environ.get(env) or value).expanduser()
    return path if path.is_absolute() else ROOT / path


_cfg = config()
VAULT = setting_path("PIPELINE_VAULT", _cfg["vault"])
WEBSITE = setting_path("PIPELINE_WEBSITE", _cfg["website"])
CAROUSELS = setting_path("PIPELINE_CAROUSELS", "content/carousels")
BUILD = os.environ.get("PIPELINE_BUILD") or _cfg["build"]
RENDER = os.environ.get("PIPELINE_RENDER", "1") == "1"
LOCK = setting_path("PIPELINE_LOCK", "pipeline/.lock")
BRAND = load_json(BRAND_FILE, BRAND_EXAMPLE)


def series_label(key):
    return BRAND["series"][key].get("label", "")


MAX_TITLE_WORDS, MAX_BODY_WORDS, MAX_CAPTION_WORDS = 14, 32, 10


class Problem(Exception):
    pass


def today():
    value = os.environ.get("PIPELINE_TODAY")
    return dt.date.fromisoformat(value) if value else dt.date.today()


# ---------- notes ----------
def read(path):
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def split_note(text):
    """(properties, body). Only flat `key: value` properties are needed."""
    match = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not match:
        return {}, text
    props = {}
    for line in match.group(1).split("\n"):
        pair = re.match(r"([A-Za-z_][\w-]*):(.*)$", line)
        if pair:
            value = pair.group(2).strip()
            if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            props[pair.group(1)] = value
    return props, text[match.end():]


def set_prop(path, key, value):
    text = read(path)
    match = re.match(r"---\n(.*?)\n---\n?", text, re.S)
    if not match:
        text = f"---\n{key}: {value}\n---\n{text}"
    else:
        lines = match.group(1).split("\n")
        for i, line in enumerate(lines):
            if re.match(rf"{re.escape(key)}:", line):
                lines[i] = f"{key}: {value}"
                break
        else:
            lines.append(f"{key}: {value}")
        text = "---\n" + "\n".join(lines) + "\n---\n" + text[match.end():]
    path.write_text(text, encoding="utf-8", newline="\n")


def notes():
    # Notes live at the top level of the vault; trash and plugin folders are never read.
    for path in sorted(VAULT.glob("*.md")):
        try:
            yield path, *split_note(read(path))
        except (OSError, UnicodeDecodeError):
            continue


def find_note(name):
    path = VAULT / (name if name.endswith(".md") else f"{name}.md")
    if not path.is_file() or path.parent.resolve() != VAULT.resolve():
        raise Problem(f"No note called '{name}' at the top level of the vault.")
    return path


def section(body, heading):
    match = re.search(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    return match.group(1).strip() if match else ""


def parse_slides(block):
    slides = []
    for chunk in re.split(r"^### Slide \d+[ \t]*$", block, flags=re.M)[1:]:
        slide = {}
        for line in chunk.strip().split("\n"):
            pair = re.match(r"(label|title|text|visual|caption):\s*(.*)$", line.strip())
            if pair:
                slide[pair.group(1)] = pair.group(2).strip()
        slides.append(slide)
    return slides


def load_web(path):
    """Validate a web note and return everything needed to publish it."""
    props, body = split_note(read(path))
    errors = []
    if props.get("kind") != "web":
        errors.append("property `kind` must be `web`")
    for key in ("title", "description", "slug"):
        if not props.get(key):
            errors.append(f"property `{key}` is empty")
    slug = props.get("slug", "")
    if slug and not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        errors.append("`slug` may use only lower-case letters, digits and single hyphens")
    series = props.get("series", "")
    if series not in BRAND["series"]:
        errors.append(f"`series` must be one of: {', '.join(BRAND['series'])}")
    if props.get("type") not in BRAND["types"]:
        errors.append(f"`type` must be one of: {', '.join(BRAND['types'])}")
    text = section(body, "Website text")
    if not text:
        errors.append("section `## Website text` is empty or missing")
    slides = parse_slides(section(body, "Carousel"))
    if not 6 <= len(slides) <= 14:
        errors.append(f"section `## Carousel` needs 6 to 14 slides, found {len(slides)}")
    for n, slide in enumerate(slides, 1):
        last = n == len(slides)
        if slide.get("visual") and slide.get("title"):
            errors.append(f"slide {n} has both `title:` and `visual:`; put the picture on its own slide after the text")
        elif slide.get("visual"):
            if n == 1 or last:
                errors.append(f"slide {n}: the first and last slides must be text slides")
            if slide.get("text"):
                errors.append(f"slide {n}: a visual slide takes `caption:`, not `text:`")
            if len(slide.get("caption", "").split()) > MAX_CAPTION_WORDS:
                errors.append(f"slide {n}: caption has more than {MAX_CAPTION_WORDS} words")
            try:
                figures.figure(slide["visual"], BRAND["colours"]["paper"])
            except figures.FigureError as error:
                errors.append(f"slide {n}: {error}")
        elif slide.get("title"):
            if len(slide["title"].split()) > MAX_TITLE_WORDS:
                errors.append(f"slide {n}: title has more than {MAX_TITLE_WORDS} words")
            if len(slide.get("text", "").split()) > MAX_BODY_WORDS:
                errors.append(f"slide {n}: text has more than {MAX_BODY_WORDS} words")
        else:
            errors.append(f"slide {n} needs a `title:` (text slide) or a `visual:` (picture slide)")
    open_checks = re.findall(r"^\s*- \[ \] (.*)$", section(body, "Checks"), re.M)
    if errors:
        raise Problem("; ".join(errors))
    return {"path": path, "props": props, "title": props["title"], "slug": slug, "series": series,
            "text": text, "slides": slides, "open_checks": open_checks}


# ---------- carousel ----------
# A carousel is read at about 245 px wide in the LinkedIn feed (a quarter of its 1080 px), so type is
# set large. Ideas are told in text slides; a picture slide follows only where a picture really helps,
# drawn lightly. The label sits lower because LinkedIn lays the document title over the top edge.
FEED_TYPE = """<style>
.post .tag { font-size: 38px; margin-top: 48px; }
.post .body { gap: 44px; min-height: 0; }
.post .tslide { justify-content: center; }
.post .tslide .title { font-size: 108px; }
.post .tslide .title.short { font-size: 128px; }
.post .tslide .title.long { font-size: 92px; }
.post .text { font-size: 58px; line-height: 1.32; max-width: 900px; }
.post .vslide { justify-content: center; }
.post .vslide .fig { flex: 0 1 auto; min-height: 0; display: flex; align-items: center; justify-content: center; }
.post .vslide svg.dg { width: 100%; height: auto; max-height: 100%; }
.post .vslide svg.dg * { stroke-width: 3px; }
.post .caption { font-size: 52px; line-height: 1.3; color: var(--soft); margin: 0; text-align: center; }
.post .sig { font-size: 48px; }
.post .sig svg { width: 60px; height: 60px; }
.post .count { font-size: 34px; }
</style>
"""


def mark_svg():
    path = setting_path("PIPELINE_MARK", BRAND.get("mark") or "brand/mark.svg")
    return path.read_text(encoding="utf-8").strip() if path.is_file() else ""


def brand_css():
    """CSS variables for the colours and fonts in brand.json, overriding the defaults in social.css."""
    values = {name.replace("_", "-"): value for name, value in BRAND["colours"].items()}
    values["sans"] = f"'{BRAND['fonts']['sans']}', system-ui, sans-serif"
    values["mono"] = f"'{BRAND['fonts']['mono']}', Consolas, monospace"
    return ":root { " + " ".join(f"--{k}: {v};" for k, v in values.items()) + " }"


def write_brand_css():
    """brand/brand.css (generated) is what the video scenes link to."""
    (ROOT / "brand" / "brand.css").write_text(brand_css() + "\n", encoding="utf-8", newline="\n")


def configure_figures():
    colours, fonts = BRAND["colours"], BRAND["fonts"]
    figures.configure(accent=colours["accent"], paper=colours["paper"], muted=colours["muted_light"],
                      sans=fonts["sans"], mono=fonts["mono"])


def carousel_html(post, css_href):
    series, total, parts = post["series"], len(post["slides"]), []
    configure_figures()
    colours, fonts = BRAND["colours"], BRAND["fonts"]
    grounds = {"": colours["paper"], "ink": colours["ink"], "surface": colours["surface"]}
    mark, signature = mark_svg(), html.escape(BRAND["signature"])
    for n, slide in enumerate(post["slides"], 1):
        first, last = n == 1, n == total
        ground = BRAND["series"][series].get("cover", "ink") if first else "surface" if last else ""
        if slide.get("visual"):
            label = slide.get("label") or BRAND.get("picture_label", "Picture it")
            inner = f'<div class="fig">{figures.figure(slide["visual"], grounds[ground])}</div>'
            if slide.get("caption"):
                inner += f'<p class="caption">{html.escape(slide["caption"])}</p>'
            kind = "vslide"
        else:
            label = slide.get("label") or series_label(series) or BRAND["signature"]
            words = len(slide["title"].split())
            size = "short" if words <= 6 else "long" if words > 10 else ""
            inner = ""
            if last and mark:
                inner += f'<div style="width:180px; height:180px; margin-left:-26px">{mark}</div>'
            inner += f'<h2 class="title {size}">{html.escape(slide["title"])}</h2>'
            if slide.get("text"):
                inner += f'<p class="text">{html.escape(slide["text"])}</p>'
            kind = "tslide"
        parts.append(f'<section id="slide-{n}" class="frame post {ground}">\n  <p class="tag">{html.escape(label)}</p>\n'
                     f'  <div class="body {kind}">{inner}</div>\n  <div class="foot"><div class="sig">{mark}{signature}</div>'
                     f'<span class="count">{n} / {total}</span></div>\n</section>')
    language = html.escape(BRAND.get("language", "en"))
    sheet = f'<link rel="stylesheet" href="{html.escape(fonts["stylesheet"])}">\n' if fonts.get("stylesheet") else ""
    return (f'<!doctype html>\n<html lang="{language}">\n<head>\n<meta charset="utf-8">\n'
            f'<title>{html.escape(post["title"])}</title>\n{sheet}'
            f'<link rel="stylesheet" href="{css_href}">\n<style>{brand_css()}</style>\n{FEED_TYPE}</head>\n<body>\n'
            + "\n".join(parts) + "\n</body>\n</html>\n")


def render_carousel(post):
    """Write content/carousels/<slug>/ with HTML, one PNG per slide and a PDF. Replaces the folder only on success."""
    final = CAROUSELS / post["slug"]
    if not RENDER:
        return final
    from playwright.sync_api import sync_playwright

    final.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".render-", dir=final.parent))
    try:
        source = work / "carousel.html"
        css = (ROOT / "brand" / "templates" / "social" / "social.css").as_uri()
        source.write_text(carousel_html(post, css), encoding="utf-8", newline="\n")
        with sync_playwright() as p:
            browser = p.chromium.launch(channel=os.environ.get("PIPELINE_BROWSER") or config()["browser"] or None)
            page = browser.new_page(viewport={"width": 1200, "height": 1400})
            page.goto(source.resolve().as_uri())
            page.wait_for_load_state("networkidle")
            page.evaluate("document.fonts.ready.then(() => true)")
            sans = BRAND["fonts"]["sans"]
            if BRAND["fonts"].get("stylesheet") and not page.evaluate(
                    "name => document.fonts.load(`500 40px '${name}'`).then(f => f.length > 0)", sans):
                raise Problem(f"The font '{sans}' did not load for the carousel; check brand.json and the internet connection.")
            crowded = page.evaluate(
                """() => [...document.querySelectorAll('.frame')].map((f, i) => {
                    const body = f.querySelector('.body');
                    const fig = f.querySelector('.fig svg.dg');
                    const squeezed = fig && fig.getBoundingClientRect().height < 200;
                    return body.scrollHeight > body.clientHeight + 12 || f.scrollHeight > f.clientHeight + 12 || squeezed ? i + 1 : 0;
                }).filter(Boolean)""")
            if crowded:
                raise Problem(f"Slide(s) {crowded} are too crowded: shorten the text, or give the picture its own slide.")
            for n in range(1, len(post["slides"]) + 1):
                page.locator(f"#slide-{n}").screenshot(path=str(work / f"slide-{n}.png"))
            page.emulate_media(media="print")
            page.pdf(path=str(work / "carousel.pdf"), print_background=True, prefer_css_page_size=True)
            browser.close()
        if final.exists():
            shutil.rmtree(final)
        work.rename(final)
    finally:
        if work.exists():
            shutil.rmtree(work, ignore_errors=True)
    return final


# ---------- website ----------
def post_markdown(post, date):
    props, series = post["props"], post["series"]
    front = [f"title: {json.dumps(post['title'], ensure_ascii=False)}",
             f"description: {json.dumps(props['description'], ensure_ascii=False)}",
             f"date: {date.isoformat()}"]
    category = props.get("category") or BRAND["series"][series].get("category")
    if category:
        front.append(f"category: {json.dumps(category, ensure_ascii=False)}")
    if series_label(series):                       # a series without a label is for one-off posts
        front.append(f"series: {series}")
    front += [f"type: {props['type']}", f"lang: {BRAND.get('language', 'en')}"]
    return "---\n" + "\n".join(front) + "\n---\n\n" + post["text"] + "\n"


def article_url(cfg, slug):
    parts = (cfg["site_url"].rstrip("/"), cfg["url_path"].strip("/"), slug)
    return "/".join(part for part in parts if part)


def link_line(url):
    return BRAND.get("link_text", "Full article: {url}").format(url=url)


def run(command, cwd, shell=False):
    return subprocess.run(command, cwd=cwd, shell=shell, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=900)


def git(*args):
    result = run(["git", *args], WEBSITE)
    if result.returncode:
        raise Problem(f"git {' '.join(args)} failed: {(result.stderr or result.stdout).strip()[-600:]}")
    return result.stdout.strip()


def require_config():
    if not CONFIG.is_file():
        raise Problem("There is no config.json yet. Copy config.example.json to config.json and fill it in "
                      "(preview and dry-run work without it).")


def preflight():
    """Publish only from a clean main that holds nothing unpublished of its own."""
    require_config()
    if not WEBSITE.is_dir():
        raise Problem(f"Website folder not found: {WEBSITE}")
    if Path(git("rev-parse", "--show-toplevel")).resolve() != WEBSITE.resolve():
        raise Problem(f"{WEBSITE} is not the root of its own git repository; the website needs a repository of its own.")
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise Problem("The website repository is not on the main branch.")
    if git("status", "--porcelain"):
        raise Problem("The website repository has uncommitted changes; commit or discard them first.")
    git("fetch", "--quiet", "origin")
    if git("rev-list", "--count", "origin/main..HEAD") != "0":
        raise Problem("The website repository has commits that were never pushed; publishing would push them too.")
    git("merge", "--ff-only", "--quiet", "origin/main")


class Lock:
    def __enter__(self):
        if LOCK.exists() and time.time() - LOCK.stat().st_mtime > 3600:
            LOCK.unlink()
        try:
            os.close(os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        except FileExistsError:
            raise Problem(f"Another publish run is in progress (remove {LOCK} if that is not true).")

    def __exit__(self, *_):
        LOCK.unlink(missing_ok=True)


def pending_tasks():
    return [{"note": path.stem, "title": props.get("title", path.stem),
             "carousel": str(CAROUSELS / props.get("slug", ""))}
            for path, props, _ in notes()
            if props.get("kind") == "web" and props.get("status") == "published" and props.get("task") == "pending"]


def due_posts(report):
    due, seen = [], {}
    for path, props, _ in notes():
        if props.get("kind") != "web" or props.get("status") != "draft" or not props.get("publish"):
            continue
        try:
            try:
                date = dt.date.fromisoformat(props["publish"])
            except ValueError:
                raise Problem(f"`publish: {props['publish']}` is not a date like 2026-12-05")
            if date > today():
                report["scheduled"].append({"note": path.stem, "publish": date.isoformat()})
                continue
            post = load_web(path)
            if post["open_checks"]:
                raise Problem("unticked fact checks: " + " | ".join(post["open_checks"]))
            if post["slug"] in seen:
                raise Problem(f"same slug as '{seen[post['slug']]}'")
            seen[post["slug"]] = path.stem
            post["date"] = date
            due.append(post)
        except Problem as error:
            report["problems"].append({"note": path.stem, "reason": str(error)})
    return due


def mark_published(post):
    set_prop(post["path"], "status", "published")
    set_prop(post["path"], "task", "pending")


def publish_due(report, dry_run):
    due = due_posts(report)
    if dry_run:
        report["due"] = [{"note": p["path"].stem, "slug": p["slug"]} for p in due]
        return
    if not due:
        return
    require_config()
    with Lock():
        preflight()
        writing = WEBSITE / config()["content_dir"]
        writing.mkdir(parents=True, exist_ok=True)
        ready, written = [], []
        try:
            for post in due:
                target = writing / f"{post['slug']}.md"
                content = post_markdown(post, post["date"])
                try:
                    if target.exists() and read(target) != content:
                        raise Problem(f"the website already has a different post at '{post['slug']}'")
                    render_carousel(post)
                except Exception as error:  # one bad post must not block the others
                    report["problems"].append({"note": post["path"].stem, "reason": str(error)})
                    continue
                if target.exists():  # pushed on an earlier run that stopped before updating the note
                    mark_published(post)
                    continue
                target.write_text(content, encoding="utf-8", newline="\n")
                written.append(target)
                ready.append(post)
            if not ready:
                return
            result = run(BUILD, WEBSITE, shell=True)
            if result.returncode:
                tail = (result.stdout + result.stderr).strip()[-1500:]
                raise Problem(f"website build failed, nothing published:\n{tail}")
            names = [str(path.relative_to(WEBSITE)) for path in written]
            git("add", "--", *names)
            git("commit", "--quiet", "-m", "Publish: " + ", ".join(p["slug"] for p in ready))
            try:
                git("push", "--quiet", "origin", "main")
            except Exception:
                git("reset", "--quiet", "--mixed", "HEAD~1")
                raise
        except BaseException:
            for path in written:
                if path.exists():
                    path.unlink()
            run(["git", "reset", "--quiet", "--", *[str(p) for p in written]], WEBSITE) if written else None
            raise
        report["commit"] = git("rev-parse", "--short", "HEAD")
        for post in ready:
            mark_published(post)
            report["published"].append({"note": post["path"].stem, "title": post["title"],
                                        "url": article_url(config(), post["slug"]),
                                        "carousel": str(CAROUSELS / post["slug"])})


# ---------- social posting: files online, Buffer posts, cleanup ----------
# The scripts here handle the files and the bookkeeping. Creating and reading Buffer posts is done by
# the agent with Buffer's tools (see AGENTS.md); it passes what it learns back through post-record
# and post-cleanup. The user's `publish:` date is the approval for both the website and social posting; `post: skip` holds social.
VERIFY = os.environ.get("PIPELINE_VERIFY", "1") == "1"
SOCIAL_STATES = ("staged", "posted", "cleaned")


def social_captions(body):
    """{'linkedin': text, 'instagram': text} from the `## Social` section's `### Channel` blocks."""
    block = section(body, "Social")
    return {m.group(1).strip().lower(): m.group(2).strip()
            for m in re.finditer(r"^### (.+?)[ \t]*\n(.*?)(?=^### |\Z)", block, re.S | re.M)}


def carousel_files(slug):
    folder = CAROUSELS / slug
    pdf = folder / "carousel.pdf"
    slides = sorted(folder.glob("slide-*.png"), key=lambda p: int(p.stem.split("-")[1]))
    if not pdf.is_file() or not slides:
        raise Problem(f"The carousel for '{slug}' has not been rendered (run preview on the web note).")
    return pdf, slides


def reachable(url, wait=480):
    """True once the public address serves the file; new deploys take a minute or two."""
    start = time.time()
    while True:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; post-check)"})
            with urllib.request.urlopen(request, timeout=15) as response:
                if response.status == 200:
                    return True
        except Exception:
            pass
        if time.time() - start > wait:
            return False
        time.sleep(10)


def social_dir(folder):
    root = (WEBSITE / "public" / "social").resolve()
    target = (root / folder).resolve()
    if not folder or target.parent != root:
        raise Problem(f"Refusing to touch '{folder}': it is not a folder directly inside public/social.")
    return target


def recorded_posts(props):
    """{'linkedin': 'id', ...} from the note's buffer_posts property ('linkedin:id,instagram:id')."""
    out = {}
    for pair in props.get("buffer_posts", "").split(","):
        name, _, post_id = pair.partition(":")
        if name and post_id:
            out[name.strip()] = post_id.strip()
    return out


MAX_X_LENGTH = 280


def now_utc():
    value = os.environ.get("PIPELINE_NOW")
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00")) if value else dt.datetime.now(dt.timezone.utc)


def scheduled_times(props):
    """{'linkedin': datetime, ...} from the note's `scheduled` property ('linkedin=2026-12-03T16:00:00Z,...')."""
    out = {}
    for pair in props.get("scheduled", "").split(","):
        name, _, stamp = pair.partition("=")
        if name and stamp:
            out[name.strip()] = dt.datetime.fromisoformat(stamp.strip().replace("Z", "+00:00"))
    return out


def plan_slot(cfg, channel, taken):
    """The next free posting time for a channel, from config `schedule`. By default one post a day,
    never more than `max_per_day` (5). Times are UTC; the first post of a day takes the channel's
    best time, a second takes the next, and so on. Returns an ISO string, or None with no schedule."""
    rules = cfg.get("schedule", {}).get(channel)
    if not rules or not rules.get("times"):
        return None
    times = rules["times"]
    days = rules.get("days", [0, 1, 2, 3, 4, 5, 6])
    per_day = max(1, min(int(rules.get("per_day", cfg.get("per_day", 1))), int(cfg.get("max_per_day", 5)), len(times)))
    now = now_utc()
    for offset in range(60):
        day = (now + dt.timedelta(days=offset)).date()
        if day.weekday() not in days:
            continue
        count = sum(1 for t in taken if t.date() == day)
        if count >= per_day:
            continue
        hour, minute = (int(x) for x in times[count].split(":"))
        slot = dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.timezone.utc)
        if slot > now + dt.timedelta(minutes=15):
            return slot.strftime("%Y-%m-%dT%H:%M:%SZ")
    raise Problem(f"no free posting slot for {channel} in the next 60 days")


def assign_times(path, props, entry, cfg):
    """Give every channel still to post a dueAt, keeping times already chosen for this note, and remember them."""
    mine = scheduled_times(props)
    others = {}
    for other, other_props, _ in notes():
        if other != path and other_props.get("kind") == "web":
            for name, stamp in scheduled_times(other_props).items():
                others.setdefault(name, []).append(stamp)
    chosen = dict(mine)
    for name, details in entry["channels"].items():
        keep = mine.get(name)
        if keep and keep > now_utc() + dt.timedelta(minutes=15):
            details["dueAt"] = keep.strftime("%Y-%m-%dT%H:%M:%SZ")
            continue
        slot = plan_slot(cfg, name, others.get(name, []) + [t for n, t in chosen.items() if n == name and t != keep])
        if slot:
            details["dueAt"] = slot
            chosen[name] = dt.datetime.fromisoformat(slot.replace("Z", "+00:00"))
            others.setdefault(name, []).append(chosen[name])
    if chosen:
        set_prop(path, "scheduled", ",".join(f"{n}={t.strftime('%Y-%m-%dT%H:%M:%SZ')}" for n, t in chosen.items()))


def parse_x_thread(text, slide_urls, article):
    """A short thread from the `### X` caption: posts separated by a line `---`, an optional line
    `image: 1` or `image: 3, 4` naming carousel slides to attach. Mirrors what works on X: three to
    six posts, a picture in the first one, no links until the final reply."""
    posts = []
    for block in re.split(r"^---[ \t]*$", text, flags=re.M):
        body, images = [], []
        for line in block.strip().split("\n"):
            match = re.match(r"image:\s*([\d,\s]+)$", line.strip())
            if match:
                images = [int(n) for n in re.findall(r"\d+", match.group(1))]
            else:
                body.append(line)
        post = "\n".join(body).strip()
        if post:
            posts.append((post, images))
    errors = []
    if not 3 <= len(posts) <= 6:
        errors.append(f"an X thread has 3 to 6 posts, found {len(posts)}")
    for n, (post, images) in enumerate(posts, 1):
        if len(post) > MAX_X_LENGTH:
            errors.append(f"X post {n} is {len(post)} characters (limit {MAX_X_LENGTH})")
        if re.search(r"https?://|www\.", post):
            errors.append(f"X post {n} has a link; links go only in the final reply, which is added for you")
        if len(images) > 4 or any(not 1 <= i <= len(slide_urls) for i in images):
            errors.append(f"X post {n}: `image:` must name up to 4 slides between 1 and {len(slide_urls)}")
    if posts and not posts[0][1]:
        errors.append("X post 1 needs an `image:` (a picture stops the scroll)")
    if errors:
        raise Problem("; ".join(errors))
    thread = [{"text": post, "images": [slide_urls[i - 1] for i in images]} for post, images in posts]
    if article:
        thread.append({"text": link_line(article), "images": []})
    return thread


def planned_files(post):
    """The file names a carousel will have, for dry runs that stage nothing."""
    return "carousel.pdf", [f"slide-{n}.png" for n in range(1, len(post["slides"]) + 1)]


def post_entry(path, props, body, cfg, folder, files=None):
    """Everything the agent needs to create the posts. `files` names the carousel files for a dry run."""
    base = f"{cfg['site_url'].rstrip('/')}/social/{folder}"
    if files is None:
        pdf, slides = carousel_files(props["slug"])
        files = (pdf.name, [s.name for s in slides])
    pdf_name, slide_names = files
    images = [f"{base}/{name}" for name in slide_names]
    captions = social_captions(body)
    article = article_url(cfg, props["slug"]) if props.get("status") == "published" else ""
    channels, done = {}, recorded_posts(props)
    for name, channel_id in cfg["channels"].items():
        if name in done:
            continue
        key = "x" if name == "threads" else name          # Threads gets the same thread as X
        if key not in captions:
            raise Problem(f"the `## Social` section has no `### {key.upper() if key == 'x' else key.title()}` caption")
        if key == "x":
            thread = parse_x_thread(captions[key], images, article)
            channels[name] = {"channelId": channel_id, "thread": thread,
                              "final_link": article or "skipped: the article is not published yet"}
        else:
            channels[name] = {"channelId": channel_id, "text": captions[name]}
            # Links stay out of the post itself and go in the first comment; the article must be live.
            if name in cfg.get("first_comment", []):
                channels[name]["first_comment"] = link_line(article) if article else ""
    return {"note": path.stem, "title": props["title"], "mode": "live" if cfg["mode"] == "live" else "draft", "folder": folder,
            "pdf": f"{base}/{pdf_name}", "images": images, "channels": channels, "already_posted": done}


def as_preview(path, entry, cfg):
    """Turn an entry into a dry-run preview: planned times without writing them to the note, and no
    channel ids, so nothing can be created in Buffer from it."""
    taken = {}
    for other, props, _ in notes():
        if other != path and props.get("kind") == "web":
            for name, stamp in scheduled_times(props).items():
                taken.setdefault(name, []).append(stamp)
    entry["mode"] = "dry-run"
    for name, details in entry["channels"].items():
        details.pop("channelId", None)
        slot = plan_slot(cfg, name, taken.get(name, []))
        if slot:
            details["dueAt"] = slot
    return entry


def dry_run_note(note, report):
    """Show what publishing and posting one web note would do. Never calls Buffer, never touches the
    website or the vault; the only thing written is the carousel under content/."""
    cfg = config()
    post = load_web(find_note(note))
    path, body = post["path"], split_note(read(post["path"]))[1]
    try:
        date = dt.date.fromisoformat(post["props"].get("publish", ""))
    except ValueError:
        date = today()
    report["dry_run"] = True
    report["open_checks"] = post["open_checks"]
    report["website_file"] = str(WEBSITE / cfg["content_dir"] / f"{post['slug']}.md")
    report["website_markdown"] = post_markdown(post, date)
    report["article_url"] = article_url(cfg, post["slug"])
    if not RENDER:
        report["carousel"] = "not rendered (PIPELINE_RENDER=0)"
    else:
        try:
            report["carousel"] = str(render_carousel(post))
        except Exception as error:
            report["problems"].append({"note": path.stem, "reason": f"carousel not rendered: {error}"})
    props = dict(post["props"], status="published", buffer_posts="")
    entry = post_entry(path, props, body, cfg, f"{post['slug']}-dry-run", planned_files(post))
    report["would_post"] = [as_preview(path, entry, cfg)]


# ---------- setup check ----------
def check_setup(report):
    """One line per prerequisite; anything missing is also listed under `problems`."""
    cfg = config()
    channels = cfg["channels"]
    items = [
        ("git is installed", shutil.which("git"), "install git"),
        ("Node.js and npm are installed", shutil.which("node") and shutil.which("npm"), "install Node.js"),
        ("the carousel renderer is installed", importlib.util.find_spec("playwright"),
         "pip install -r requirements.txt, then python -m playwright install chromium"),
        ("config.json exists", CONFIG.is_file(), "copy config.example.json to config.json"),
        ("brand.json exists", BRAND_FILE.is_file(), "copy brand.example.json to brand.json"),
        ("the vault folder exists", VAULT.is_dir(), "set `vault` in config.json to your Obsidian vault"),
        ("the Clarity plugin is set up in the vault", (VAULT / ".obsidian/plugins/clarity/mcp-server.js").is_file(),
         "install and enable Clarity in Obsidian (docs/setup.md, step 2)"),
        ("this folder is linked to Clarity", (ROOT / ".clarity").is_file(), "ask your agent to link this folder"),
        ("the website has its own git repository", (WEBSITE / ".git").exists(), "docs/setup.md, step 4"),
        ("Buffer channel ids are filled in",
         channels and not any(str(v).startswith("REPLACE") for v in channels.values()), "set `channels` in config.json"),
    ]
    report["checks"] = [{"check": name, "ok": bool(ok)} for name, ok, _ in items]
    report["problems"] += [{"note": None, "reason": f"{name}: no. Fix: {fix}"} for name, ok, fix in items if not ok]


def post_prepare(report, dry_run):
    if not dry_run:
        require_config()
    cfg = config()
    unset = [name for name, value in cfg["channels"].items() if str(value).startswith("REPLACE")]
    if unset and not dry_run:
        raise Problem(f"config.json still has placeholder channel ids for: {', '.join(unset)}")
    todo, waiting = [], []
    for path, props, body in notes():
        # The `publish:` date is the only approval: a published note is posted to social channels
        # unless it says `post: skip`. An optional future `post:` date holds the posting back.
        if props.get("kind") != "web" or props.get("status") != "published" or str(props.get("post", "")).strip().lower() == "skip":
            continue
        state = props.get("social", "")
        try:
            raw = str(props.get("post") or "").strip()
            try:
                date = dt.date.fromisoformat(raw) if raw else today()
            except ValueError:
                raise Problem(f"`post: {raw}` is not a date like 2026-12-05 (or `skip`)")
            if state == "cleaned":
                continue
            if state == "posted":
                if set(cfg["channels"]) - set(recorded_posts(props)):       # a channel was added later
                    waiting.append((path, props, post_entry(path, props, body, cfg, props.get("social_folder", ""))))
                continue
            if date > today():
                report["scheduled"].append({"note": path.stem, "post": date.isoformat()})
                continue
            if state == "staged":                 # files are online but no posts were recorded yet
                waiting.append((path, props, post_entry(path, props, body, cfg, props.get("social_folder", ""))))
                continue
            post = load_web(path)
            if post["open_checks"]:
                raise Problem("unticked fact checks: " + " | ".join(post["open_checks"]))
            if not cfg["channels"]:
                raise Problem("config.json lists no channels")
            todo.append((path, props, body, post))
        except Problem as error:
            report["problems"].append({"note": path.stem, "reason": str(error)})
    if dry_run:
        report["dry_run"] = True
        report["due"] = [{"note": p.stem} for p, *_ in todo]
        would = [(path, entry) for path, _, entry in waiting]
        for path, props, body, post in todo:
            try:
                would.append((path, post_entry(path, props, body, cfg, f"{post['slug']}-dry-run", planned_files(post))))
            except Problem as error:
                report["problems"].append({"note": path.stem, "reason": str(error)})
        report["would_post"] = [as_preview(path, entry, cfg) for path, entry in would]
        return
    report["posts"] = []
    for path, props, entry in waiting:
        assign_times(path, props, entry, cfg)
        report["posts"].append(entry)
    if not todo:
        return
    with Lock():
        preflight()
        staged = []
        try:
            for path, props, body, post in todo:
                try:
                    render_carousel(post)
                    pdf, slides = carousel_files(post["slug"])
                    folder = f"{post['slug']}-{secrets.token_hex(5)}"
                    entry = post_entry(path, props, body, cfg, folder)     # also validates captions
                except Exception as error:
                    report["problems"].append({"note": path.stem, "reason": str(error)})
                    continue
                target = social_dir(folder)
                target.mkdir(parents=True)
                for source in (pdf, *slides):
                    shutil.copy2(source, target / source.name)
                staged.append((path, entry, target))
            if not staged:
                return
            names = [str(t.relative_to(WEBSITE)) for _, _, t in staged]
            git("add", "--", *names)
            git("commit", "--quiet", "-m", "Stage social files: " + ", ".join(e["folder"] for _, e, _ in staged))
            try:
                git("push", "--quiet", "origin", "main")
            except Exception:
                git("reset", "--quiet", "--hard", "HEAD~1")
                raise
        except BaseException:
            for _, _, target in staged:
                shutil.rmtree(target, ignore_errors=True)
            raise
    for path, entry, _ in staged:
        set_prop(path, "social", "staged")
        set_prop(path, "social_folder", entry["folder"])
        if VERIFY and not reachable(entry["pdf"]):
            report["problems"].append({"note": path.stem, "reason": "the files were pushed but the address did not answer within 8 minutes; try again later"})
            continue
        assign_times(path, split_note(read(path))[0], entry, cfg)
        report["posts"].append(entry)


def post_plan(note, report):
    """Times for posts that already exist (for example drafts to be scheduled): {channel: {post, dueAt}}."""
    cfg = config()
    path = find_note(note)
    props, _ = split_note(read(path))
    done = recorded_posts(props)
    if not done:
        raise Problem(f"'{note}' has no recorded Buffer posts.")
    entry = {"channels": {name: {} for name in done}}
    assign_times(path, props, entry, cfg)
    report["plan"] = {name: {"post": done[name], "dueAt": details.get("dueAt")} for name, details in entry["channels"].items()}


def post_record(note, pairs):
    """pairs look like linkedin=<buffer post id>; call it again for channels that were missing."""
    path = find_note(note)
    props, _ = split_note(read(path))
    if props.get("social") not in ("staged", "posted"):
        raise Problem(f"'{note}' is not waiting for posts (social is '{props.get('social', '')}').")
    done = recorded_posts(props)
    for pair in pairs:
        name, _, post_id = pair.partition("=")
        if not name or not post_id:
            raise Problem(f"'{pair}' should look like linkedin=<post id>")
        done[name.strip().lower()] = post_id.strip()
    set_prop(path, "buffer_posts", ",".join(f"{k}:{v}" for k, v in done.items()))
    if set(config()["channels"]) <= set(done):
        set_prop(path, "posted_on", today().isoformat())
        set_prop(path, "social", "posted")
    return sorted(set(config()["channels"]) - set(done))


def post_cleanup(report, statuses, dry_run):
    cfg = config()
    waiting = []
    for path, props, _ in notes():
        if props.get("kind") == "web" and props.get("social") == "posted":
            waiting.append((path, props, list(recorded_posts(props).values())))
    if statuses is None:
        report["check"] = [{"note": p.stem, "ids": ids} for p, _, ids in waiting]
        return
    remove = []
    for path, props, ids in waiting:
        seen = [statuses.get(i, {}) for i in ids]
        states = [s.get("status", "unknown") for s in seen]
        missing = sorted(set(cfg["channels"]) - set(recorded_posts(props)))
        if missing:
            report["kept"] = report.get("kept", []) + [{"note": path.stem, "reason": f"still to be posted on {missing}"}]
            continue
        if not ids or any(s not in ("sent", "missing") for s in states):
            report["kept"] = report.get("kept", []) + [{"note": path.stem, "reason": f"posts are {sorted(set(states))}"}]
            continue
        stamps = [dt.datetime.fromisoformat(s["sentAt"].replace("Z", "+00:00")).date() for s in seen if s.get("sentAt")]
        anchor = max(stamps) if stamps else dt.date.fromisoformat(props.get("posted_on", today().isoformat()))
        if anchor + dt.timedelta(days=cfg["grace_days"]) > today():
            report["kept"] = report.get("kept", []) + [{"note": path.stem, "reason": f"waiting out the grace period until {anchor + dt.timedelta(days=cfg['grace_days'])}"}]
            continue
        remove.append((path, props))
    known = {pr.get("social_folder") for _, pr, _ in notes() if pr.get("social") in ("staged", "posted")}
    root = WEBSITE / "public" / "social"
    if root.is_dir():
        limit = time.time() - cfg["stray_days"] * 86400
        report["strays"] = [d.name for d in root.iterdir() if d.is_dir() and d.name not in known and d.stat().st_mtime < limit]
    if dry_run or not remove:
        report["removable"] = [p.stem for p, _ in remove]
        return
    with Lock():
        preflight()
        targets = []
        for path, props in remove:
            target = social_dir(props.get("social_folder", ""))
            if target.is_dir():
                shutil.rmtree(target)
                targets.append(target)
        if targets:
            git("add", "-A", "--", *[str(t.relative_to(WEBSITE)) for t in targets])
            git("commit", "--quiet", "-m", "Remove social files: " + ", ".join(t.name for t in targets))
            try:
                git("push", "--quiet", "origin", "main")
            except Exception:
                git("reset", "--quiet", "--hard", "HEAD~1")
                raise
    for path, _ in remove:
        set_prop(path, "social", "cleaned")
        report["cleaned"] = report.get("cleaned", []) + [path.stem]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-new")
    sub.add_parser("preview").add_argument("note")
    converted = sub.add_parser("mark-converted")
    converted.add_argument("script")
    converted.add_argument("web")
    sub.add_parser("rebuild-all")
    sub.add_parser("post-prepare").add_argument("--dry-run", action="store_true")
    record = sub.add_parser("post-record")
    record.add_argument("note")
    record.add_argument("posts", nargs="+", help="channel=<Buffer post id>, one per channel")
    sub.add_parser("post-plan").add_argument("note")
    clean = sub.add_parser("post-cleanup")
    clean.add_argument("--statuses", help="JSON file: {post id: {status, sentAt}} read from Buffer; omit to list what to check")
    clean.add_argument("--dry-run", action="store_true")
    sub.add_parser("publish-due").add_argument("--dry-run", action="store_true")
    sub.add_parser("task-done").add_argument("note")
    sub.add_parser("dry-run").add_argument("note")
    sub.add_parser("check")
    args = parser.parse_args(argv)

    report = {"command": args.command, "today": today().isoformat(), "problems": []}
    try:
        if args.command != "check" and not VAULT.is_dir():
            raise Problem(f"Vault not found: {VAULT}")
        if args.command == "check":
            check_setup(report)
        elif args.command == "list-new":
            report["scripts"] = []
            for path, props, _ in notes():
                if props.get("status") == "new" and props.get("kind") != "web":
                    if props.get("series") in BRAND["series"]:
                        report["scripts"].append({"note": path.stem, "series": props["series"],
                                                  "type": props.get("type", "")})
                    else:
                        report["problems"].append({"note": path.stem, "reason":
                                                   f"`series` must be one of: {', '.join(BRAND['series'])}"})
        elif args.command == "preview":
            post = load_web(find_note(args.note))
            report["carousel"] = str(render_carousel(post))
            report["open_checks"] = post["open_checks"]
        elif args.command == "mark-converted":
            script = find_note(args.script)
            load_web(find_note(args.web))
            set_prop(script, "status", "converted")
        elif args.command == "publish-due":
            report.update(published=[], scheduled=[])
            try:
                publish_due(report, args.dry_run)
            finally:
                report["tasks_needed"] = pending_tasks()
        elif args.command == "rebuild-all":
            report["carousels"] = []
            for path, props, _ in notes():
                if props.get("kind") == "web":
                    try:
                        report["carousels"].append({"note": path.stem, "folder": str(render_carousel(load_web(path)))})
                    except Exception as error:
                        report["problems"].append({"note": path.stem, "reason": str(error)})
        elif args.command == "post-prepare":
            report.update(posts=[], scheduled=[])
            post_prepare(report, args.dry_run)
        elif args.command == "post-record":
            report["still_missing"] = post_record(args.note, args.posts)
        elif args.command == "post-plan":
            post_plan(args.note, report)
        elif args.command == "post-cleanup":
            data = json.loads(Path(args.statuses).read_text(encoding="utf-8")) if args.statuses else None
            post_cleanup(report, data, args.dry_run)
        elif args.command == "dry-run":
            dry_run_note(args.note, report)
        elif args.command == "task-done":
            set_prop(find_note(args.note), "task", "added")
    except Exception as error:
        report["problems"].append({"note": None, "reason": str(error)})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
