# Setup

Plan for an afternoon. You need:

| Need | For |
|---|---|
| Python 3.10+ and git | The pipeline |
| Node 22.23.4 or newer, and npm | The website (Astro requires it) |
| A GitHub account and the `gh` CLI | Hosting on GitHub Pages and checking deploys |
| Obsidian with the [Clarity](https://github.com/theprinceshanto/obsidian-clarity) plugin | Your notes, and the agent's connection to them |
| Claude Code or Codex | The agent that runs the commands |
| A Buffer account with your channels connected, and Buffer's connector (MCP) in your agent | Social posts |

## 1. Get the kit and check it

```
python -m unittest discover -s pipeline
pip install -r requirements.txt
python -m playwright install chromium
python pipeline/content.py dry-run "Web - DD 01 - Why checklists beat memory"
```

To use an installed browser instead of Playwright's Chromium, set `"browser": "msedge"` or `"chrome"` in the config. Rendering downloads the fonts named in the brand file, so it needs the internet.

## 2. Your notes and Clarity

1. Install Clarity in Obsidian: add the BRAT plugin, choose "Add beta plugin" and enter `theprinceshanto/obsidian-clarity`. Enable **Clarity**.
2. Run **Clarity: Create Clarity folders** from the command palette.
3. Connect your agent: in **Settings → Clarity → AI access**, copy the command for your tool and run it once in a terminal. It looks like this:

```
claude mcp add --scope user clarity -- node "<vault>/.obsidian/plugins/clarity/mcp-server.js"
codex mcp add clarity -- node "<vault>/.obsidian/plugins/clarity/mcp-server.js"
```

4. Copy the files in `vault-template/` to the **top level** of your vault (subfolders are not read). Fill in `Brand guide` and `Visual direction`. Keep or delete the two sample notes.
5. Open your agent in the kit folder and say: `Create a Clarity project called Content and link this folder to it.`

## 3. Your settings

Copy both example files, then edit the copies. Git ignores them.

```
cp config.example.json config.json
cp brand.example.json brand.json
```

`config.json`:

| Key | Meaning |
|---|---|
| `vault` | Full path of your notes folder |
| `website` | Your website's folder (its own git repository). Default `website` |
| `content_dir`, `url_path` | Where posts are written, and the address segment they appear under. If you change them, change the site too |
| `build` | Command that must succeed before anything is pushed |
| `browser` | Empty for Playwright's Chromium, or `msedge` / `chrome` |
| `site_url` | Public address of the site, including the base path if there is one |
| `mode` | `draft` (default) or `live`. Only you change it |
| `channels` | Buffer channel ids, one per channel you want. Delete the others |
| `schedule`, `per_day`, `max_per_day` | Posting days and times in UTC; weekday 0 is Monday |
| `first_comment` | Channels where the article link goes in the first comment |
| `grace_days`, `stray_days` | When staged files are removed, and when leftovers are reported |

To find channel ids, ask your agent to list your Buffer channels. Placeholders starting with `REPLACE` are refused.

`brand.json`: your name, the signature shown on slides, publishing `language`, colours, fonts (with a stylesheet address; leave it empty to use installed fonts), series, note types, the closing line and the link sentence. Replace `brand/mark.svg` with your mark; give its shapes the classes `base` and `accent`.

A series with an empty `label` is for one-off posts. Keep text on the accent colour readable.

## 4. Your website

Copy the template into `website/` and make it a repository of its own:

```
cp -r site-template website
cd website
npm ci
npm run build
git init -b main
git add .
git commit -m "Start site"
gh repo create <name> --public --source . --push
```

Then:

1. In the repository's **Settings → Pages**, set the source to **GitHub Actions**.
2. Edit `src/site.json`: title, description, address, series names (same keys as the brand file).
3. Project page (`<user>.github.io/<repo>`): set `base` to `/<repo>` and include it in `site_url`. Custom domain: keep `base` as `/` and add `public/CNAME`.
4. Commit and push. The pipeline refuses to run while the website has uncommitted or unpushed changes.

The website repository is public. Drafts stay in your vault. Files staged for social posting are removed later, but they remain in the repository's history.

Another static host works if it builds on push from `main` and serves `public/`. Only GitHub Pages is covered here.

## 5. First real run

Run `python pipeline/content.py check` and fix whatever it lists.

1. Write a script note, then run `/convert-scripts` (Claude Code) or `convert-scripts` (Codex).
2. Review the web note, tick the checks and set `publish:` to today.
3. Check first: `python pipeline/content.py publish-due --dry-run` and `python pipeline/content.py post-prepare --dry-run`.
4. Run `/publish-due`, then `/post-due`.
5. With `mode: draft`, the posts appear in Buffer as drafts. Read them. When you trust the result, set `mode` to `live`.

A dry run never calls Buffer, and its output contains no channel ids.

## 6. The daily task

Use **one** scheduler only.

- **Claude desktop app:** create a scheduled task, daily, in the kit folder, with the prompt: `Run publish-due, then post-due, as written in AGENTS.md.` It needs the computer on and the app open.
- **Command line:** schedule your agent's non-interactive mode with the same prompt, using cron or Windows Task Scheduler. It needs access to the Buffer connector, and permission to run the pipeline, git and Buffer's tools without asking.

Run it by hand once first, so permission prompts are settled.

## 7. Video scenes (optional)

```
python pipeline/clips.py content/videos/_example
```

Needs ffmpeg on your PATH or `imageio-ffmpeg`.

## If something is refused

The script says why in `problems`, and the note keeps its status. Fix the cause; do not push to the website by hand.
