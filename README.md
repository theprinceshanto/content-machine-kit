# Content Machine Kit

Write one note. Set one date. Your AI agent turns the note into a web article, a carousel and captions; after your review, a daily run publishes the article to your static site and schedules the posts through Buffer.

- **One date approves publishing.** Nothing goes out without it, and agents may never set it.
- **One rulebook.** `AGENTS.md` is read by Claude Code and Codex alike.
- **Rules live in code.** Unticked fact checks, crowded slides, failed builds and unsaved website changes all stop publishing.
- **Draft by default.** Posts are saved as Buffer drafts until you switch `mode` to `live`.
- **Plain Markdown in your own vault.** [Clarity](https://github.com/theprinceshanto/obsidian-clarity), a free Obsidian plugin, connects Claude Code or Codex to it.

## What you need

Obsidian with the Clarity plugin, Claude Code or Codex, Python, Node.js, git, a GitHub account and a Buffer account. Versions are in [docs/setup.md](docs/setup.md).

## How it works

1. You write a script note and mark it `status: new`.
2. `convert-scripts`: the agent fact-checks and writes a web note with the article, carousel, captions and open checks.
3. You review, tick the checks and set `publish: YYYY-MM-DD`.
4. `publish-due`: builds the site, pushes, renders the carousel.
5. `post-due`: puts the carousel files on your site, creates the Buffer posts, and removes the files after they are sent.

## Try it without any accounts

Needs Python 3.10+. From the kit folder:

```
python -m unittest discover -s pipeline
python pipeline/content.py dry-run "Web - DD 01 - Why checklists beat memory"
```

The dry run prints the article file, every caption and thread, and the planned posting times for the sample note. It never calls Buffer, touches no website and changes no note. To get the slide images too, install the renderer first:

```
pip install -r requirements.txt
python -m playwright install chromium
```

Then follow [docs/setup.md](docs/setup.md). `python pipeline/content.py check` tells you what is still missing.

## What is in the repository

| Path | What it is |
|---|---|
| `AGENTS.md`, `CLAUDE.md` | The rulebook your agents follow |
| `pipeline/` | Publishing script, carousel and diagram renderer, video export, tests |
| `config.example.json` | Paths, site address, channels, posting times, mode |
| `brand.example.json`, `brand/` | Name, colours, fonts, series, mark and slide styles |
| `vault-template/` | Sample notes, property reference and guides |
| `site-template/` | Minimal Astro site, GitHub Pages workflow included |
| `content/videos/_example/` | Example animated video scenes |
| `docs/setup.md` | Step-by-step setup, including the daily task |

## Limits

- You supply the ideas. The kit does not write them.
- Videos are not edited or posted.
- Posting goes through Buffer and your own agent's Buffer connector; the Python code never calls Buffer.
- A scheduled daily run needs your computer on.
- Developed on Windows. The tests and pipeline use portable Python, but other systems are not yet verified.

## Licence

[MIT](LICENSE)
