# Content Machine Kit: instructions for every agent

Claude, Codex and any other agent follow this file. `CLAUDE.md` only imports it, and the slash commands only point here. **Change rules here and nowhere else.**

## Where things live

| What | Where |
|---|---|
| Voice and writing rules | Vault note `Brand guide`. It decides how things sound |
| Visuals | Vault note `Visual direction`. It decides how things look |
| The user's guide to the workflow | Vault note `Content guide`. It restates this file for the user; this file wins |
| Channels, posting times, paths, mode | `config.json` (until it exists, `config.example.json`) |
| Name, signature, colours, fonts, series, types, language | `brand.json` (until it exists, `brand.example.json`) |
| Content workflow and publishing rules | This file |
| Publishing code | `pipeline/content.py` |
| Website (its own git repository) | `website/`, started from `site-template/` |
| Mark and slide styles | `brand/` |
| Finished carousels and video clips, one folder per post (generated) | `content/carousels/<slug>/`, `content/videos/<slug>/` |

"The vault" is the Obsidian vault named by `vault` in the config. Notes are read from its top level only.

## Clarity

The kit runs on [Clarity](https://github.com/theprinceshanto/obsidian-clarity), which connects your agent to the vault.

- Start with `current_project` (full path of this folder). If the folder is not linked, say so and ask which project to link.
- Read and write vault notes with Clarity's tools (`search_notes`, `read_note`, `write_note`, `replace_in_note`). Keep new notes at the top level of the vault.
- **Log** with `add_research_entry`, **add a task** with `add_task`, **link an output** with `link_output`.
- If the Clarity tools are missing, stop and point the user to `docs/setup.md`.

## Content workflow

1. The user writes a **script note** at the top level of the vault, in whatever language they think in.
2. `convert-scripts` turns each new one into a **web note** with status `draft`, written in the publishing language (`language` in the brand file).
3. The user reviews and edits it, then sets `publish: YYYY-MM-DD`. **That date is the approval.**
4. `publish-due` puts dated drafts on the website, pushes, builds the carousel and asks for a task.
5. `post-due` puts the carousel files online, creates the Buffer posts for the channels in the config, and later removes the files again. The user's `publish:` date is the one approval: once a note is published, it is posted at the next free best-time slots unless it says `post: skip`.
6. `make-visuals` builds animated clips for a script and writes video notes on it.
7. The user records, edits and posts any video. Videos are not automated.

### Note properties

| Note | Property | Meaning | Set by |
|---|---|---|---|
| Script | `series` | A series key from the brand file | User |
| Script | `status: new` | Waiting for conversion | User |
| Script | `status: converted` | Web note exists | Agent |
| Web | `status: draft` | Waiting for review | Agent |
| Web | `publish: YYYY-MM-DD` | Approved for that day | **User only** |
| Web | `status: published` | Live | Pipeline |
| Web | `task: pending` / `added` | A follow-up task still to be created / created | Pipeline |
| Web | `post: skip` | Optional: website only, no social posts. A future date `post: YYYY-MM-DD` holds social until then. Normally empty | **User only** |
| Web | `social: staged` / `posted` / `cleaned` | Files online and posts being created / all posts created / files removed | Pipeline |
| Web | `social_folder`, `buffer_posts`, `scheduled`, `posted_on` | Where the files are, the Buffer post ids, the planned times, the day posted | Pipeline |

### Note names

`Script - <code> <number> - <short title>` and `Web - <code> <number> - <title>` (the number may be left out), with the code taken from the series in the brand file.

If a script's name does not follow this or disagrees with its `series`, tell the user and ask before converting or renaming it.

### Web note types

The brand file lists the allowed types. The defaults:

- `note`: one concept explained.
- `log`: what the user built and what happened. True events only.
- `essay`: a bigger question, only when the idea can carry it.

A script may set `type`; otherwise choose by these rules.

## Commands

When the user types `convert-scripts`, `publish-due`, `post-due` or `make-visuals`, with or without a leading slash, run that command as written below.

## Command: convert-scripts

1. Run `python pipeline/content.py list-new`. Report any problem it lists.
2. For each script, read it, the brand file and the vault note `Brand guide` (voice, writing rules, "Before publishing").
3. Fact-check every technical or factual claim. Never edit the script itself.
4. Create the web note `Web - <code> <number> - <title>` with the structure below. If it already exists, stop and ask; never overwrite the user's edits.
   - Write for reading, in the publishing language. Adapt, do not translate line by line. Keep jokes that survive.
   - Add depth the script cannot: mechanism, limits, an example. Invent no experiences, results or customers; label hypotheticals.
   - Leave `publish:` empty.
   - Under `## Checks`, add one `- [ ] ...` line for each doubtful claim or judgement the user must make. Publishing is blocked until each is ticked. Write `None.` if there are none.
5. Run `python pipeline/content.py preview "<web note>"` and look at the slide images. Fix errors and overcrowded slides.
6. Run `python pipeline/content.py mark-converted "<script note>" "<web note>"`.
7. Link the web note as a project output and log it. Tell the user what to review.

```markdown
---
kind: web
source: "[[<script note>]]"
series: deep-dive
type: note
slug: short-lower-case-address
title: Title of the post
description: One sentence for the list page and search results.
status: draft
publish:
post:
---
Script: [[<script note>]].

## Website text

Markdown. Use ### for headings inside this section, never ##.

## Carousel

### Slide 1
label: Deep Dive
title: The hook, stated as a clear sentence.
text: One to three short sentences.

### Slide 2
label: The idea
title: One idea per slide, in plain words.
text: Define a term where it first appears.

### Slide 3
label: Picture it
visual: list | first example ; second example ; *the odd one ; fourth example
caption: What the picture shows. Illustrative.

(Text slides tell the idea. A picture slide follows only where a picture really helps. The last slide is a text slide with the large mark and the brand file's `closing_line`.)

## Social

### LinkedIn

A short, plain paragraph or two, the sign-off, then three to five hashtags.

### Instagram

Usually the same text and hashtags.

### X

A short thread, three to six posts separated by a line containing only `---`. Optional line `image: 3` (or `image: 3, 4`, at most four) names carousel slides to attach to that post. Post 1 must stand on its own and carry an image; keep the thread short and put a picture in the first two posts; each post is at most 280 characters; **no links in the thread**, because the pipeline adds a final reply with the link once the article is published. **Threads gets exactly the same thread**, so there is no separate Threads caption.

## Checks

- [ ] Claim or choice for the user to confirm
```

A `### <Channel>` block is needed for every channel in the config (`### X` also serves Threads).

Slides are plain text: no Markdown. The carousel tells the idea in words first, and uses a picture only to support the slide before it:

- **Text slide:** `label`, `title` (at most 14 words, a clear statement), `text` (at most 32 words). The first and last slides are always text slides.
- **Picture slide:** `visual:` and `caption:` (at most 10 words). No `title`, no `text`. Place it right after the text slide it supports.
- Not every text slide needs a picture. Roughly one picture slide for every two text slides at most.
- Six to fourteen slides in all. The pipeline refuses anything outside these limits.
- Pictures are light: few items, short labels (about 12 characters), one highlighted item at most.

`visual:` is `kind | items`. A leading `*` marks the one item shown in the accent colour. Separate items with `;` and steps with `>`.

| Kind | Writes as | Use for |
|---|---|---|
| `list` | `list \| a ; b ; *c` | a few examples, one standing out |
| `flow` | `flow \| a > b > *c` | a process or sequence |
| `branch` | `branch \| root > a ; b ; c` | one thing splitting into several |
| `loop` | `loop \| a > b > *c` | a repeating cycle (3 or 4 steps) |
| `layers` | `layers \| outer > ... > *inner` | something nested inside another |
| `bars` | `bars \| a=3 ; *b=9` | relative size; say "illustrative" if not measured |
| `curve` | `curve \| y label ; x label ; down` | a trend (`down`, `up`, `valley`) |
| `compare` | `compare \| A: x ; y \|\| *B: x ; y` | two things side by side |
| `grid` | `grid \| a ; b ; c ; d` | four named kinds |
| `scale` | `scale \| small ; *mid ; large` | size or amount |
| `clusters` | `clusters \| A ; B ; *C` | groups found in data |
| `formula` | `formula \| P(X) ; *a class` | one or two short formulas |
| `question` | `question \| x` | a single big question mark |

In a note, write the `|` plainly (the backslashes above are only for this table).

### How a good carousel feels

The reference is the sample web note in `vault-template/`.

- **It is read in a social feed.** A slide shows about 245 px wide, a quarter of its 1080 px, and people swipe quickly. If it is not readable at that size, it fails. Check the rendered PNGs at that size before finishing.
- **The titles alone tell the story.** Read only the titles in order: they should make sense as a short argument, from a hook to the tension at the end.
- **One idea per text slide, in plain words.** No jargon dumps.
- **A picture earns its slide.** Use one where seeing is faster than reading. Decoration and restating the text in boxes do not count. If in doubt, leave it out.
- **Pictures stay light.** A picture with seven boxes should be two slides or none.
- **Hypotheticals are labelled** ("Illustrative", "Hypothetical") in the caption.
- **The first slide is a hook, the last a tension.**

Avoid: paragraphs of small text; text and a diagram squeezed onto one slide; body text under about 54 px; a title covering the document-title area a feed lays over the top edge; accent text on an accent box. If a slide does not fit, shorten it or split it. Never shrink the type, and never loosen the limits in `pipeline/content.py` to make something pass.

### Changing the carousel look

Colours, fonts and signature live in the brand file, the mark in `brand/mark.svg`, type sizes and layout in `FEED_TYPE` in `pipeline/content.py`, and the diagrams in `pipeline/figures.py`. After changing any of them, run the tests, then `python pipeline/content.py rebuild-all` to re-render every carousel, and look at the results at feed size. `content/carousels/<slug>/` is replaced on every render: keep nothing else in it.

## Command: publish-due

1. Run `python pipeline/content.py publish-due`.
2. For each entry in `tasks_needed`: add the task `Follow up on published post: <title> (carousel folder: <carousel>)`, then run `python pipeline/content.py task-done "<note>"`. If the task cannot be added, leave it pending and say so.
3. If something was published: check the website's deploy (for GitHub Pages: `gh run list --limit 1` in `website/`), report a failed deploy, and log the publication.
4. If `problems` is not empty: report each reason in plain words and add one task `Publishing blocked: <note>: <reason>`. Do not repeat a task that is already open.
5. If nothing was due, say so in one line. Change nothing else.

## Command: post-due

Posts carousels to social channels through Buffer. The config holds the channels, the mode and the cleanup timing. **Never change that file or its `mode`; only the user does.** Only the channels listed there are posted to. If a channel is added later, `post-prepare` lists it for notes that were already posted, and cleanup waits for it. While `mode` is `draft` (the default), every post is saved as a Buffer draft and nothing is published. While it is `live`, posts are scheduled and Buffer publishes them by itself. Any other value means `draft`.

**Dry run.** If the user asks for a dry run, or `config.json` does not exist yet, run `python pipeline/content.py post-prepare --dry-run` (or `dry-run "<web note>"` for one note), show the result and stop. **A dry run never calls Buffer**: no tool of Buffer's at all.

1. Run `python pipeline/content.py post-prepare`. Report any `problems` and add one task `Posting blocked: <note>: <reason>`. It puts the carousel files online under `<site_url>/social/...` and returns `posts`, each with the note, the PDF link, the slide image links and, per channel, the Buffer channel id and caption. Only channels listed under `channels` still need a post; `already_posted` are done.
2. For each channel of each post, create the Buffer post with `create_post`. Use the exact links returned and `schedulingType: automatic`.
   - `mode: draft`: `saveToDraft: true`. `mode: live`: `saveToDraft: false`, `mode: customScheduled` and the channel's `dueAt` exactly as `post-prepare` returns it. The pipeline plans the times from `schedule` in the config (UTC): one post per channel per day by default, never more than `max_per_day`, skipping slots already taken by other notes. Never use `shareNow`, never invent or change a `dueAt`; the user changes times in the config. If a live entry has no `dueAt`, ask the user. For posts that already exist, `python pipeline/content.py post-plan "<note>"` gives the times; apply them with `edit_post` (`saveToDraft: false`, `mode: customScheduled`, `dueAt`). Check each response says `status: scheduled`.
   - **LinkedIn:** the caption as `text`, and `assets: [{ document: { url: <pdf>, title: <note title>, thumbnailUrl: "" } }]`. If the entry has a non-empty `first_comment`, set `metadata.linkedin.firstComment` to it: the link to the article goes in the first comment, never in the post.
   - **Instagram:** the caption as `text` (and `metadata.instagram.firstComment` only if the entry has a non-empty `first_comment`); one `image` asset per slide, in order, with alt text such as "<title>, slide N"; `metadata.instagram: { type: "post", shouldShareToFeed: true }`. Instagram takes at most 10 images: if there are more slides, use the first 9 and the last.
   - **X and Threads:** the same thread on both. `text` is the first post, `assets` are the first post's images, and `metadata.twitter.thread` (for Threads: `metadata.threads.thread`, plus `type: "post"`) lists **every** post in order (the first included, matching `text`), each with its `text` and `assets` (images from the returned links, with alt text). Check the draft Buffer returns: it must show all posts in the right order with their images.
   - Other channels: read `create_post`'s requirements and ask the user before posting anything not listed here.
3. After each created post, run `python pipeline/content.py post-record "<note>" <channel>=<Buffer post id>`. If a channel fails, record the ones that worked and report the failure; the next run creates only what is missing.
4. Cleanup. Run `python pipeline/content.py post-cleanup`. For each note in `check`, read each post id's status with Buffer's `get_post` (use status `missing` if it no longer exists) and write a JSON file `{ "<post id>": { "status": "...", "sentAt": "..." } }` in a temporary folder. Then run `python pipeline/content.py post-cleanup --statuses <file>`. It removes a note's files only when every post is sent or missing and the grace period has passed. Report `cleaned`, `kept` and `strays`.
5. Report briefly: what was staged, which Buffer posts were created (draft or live), what was cleaned, and any problem. If nothing was due, one line.

Rules for this command: a published note (`status: published`) is the only trigger and the `publish:` date was the approval. Never set or change `post:`; it is the user's hold. Never delete a Buffer post unless the user asks. Posting for real needs `mode: live`, which only the user sets.

## Command: make-visuals

For the script the user names (ask if unclear).

1. Read the script and the vault note `Visual direction`.
2. Write `content/videos/<slug>/visuals.html`, using the web note's slug. Start from `content/videos/_example/visuals.html`: thin lines, one accent point, plenty of empty space. One `<section class="clip" id="01-name" data-seconds="…">` per moment, CSS animations only, one moving idea at a time, text inside the safe area. Scene lengths are your estimate, so say so in the video notes. Label hypothetical examples. If the folder exists, ask before overwriting.
3. Run `python pipeline/clips.py content/videos/<slug>` and look at the images in `stills/` and a few frames mid-animation.
4. Add a collapsed `> [!example]- Video notes` callout at the **top** of the script note, below the properties: shooting reminders, a table (when you say, what to show, clip), and where the files are. Update it if it exists. Change nothing in the script itself.

## Rules that always apply

- Never set or change `publish:`. Never tick a `## Checks` box.
- Publish only through `publish-due`. Never copy a post into the website or push it by hand, and never work around a refusal from the script (uncommitted or unpushed changes, failed build, open check): report it.
- Drafts stay in the vault. Assume the website repository is public.
- Never put channel ids, tokens or private notes into this repository or the website.
- Editing a published post is a separate request from the user.
- A daily automatic run belongs to **one** scheduler. Do not create a second one in another agent. Running a command by hand from any agent is safe.
- When a rule here changes, update the vault note `Content guide` in the same piece of work.
- After changing `pipeline/content.py`, run `python -m unittest discover -s pipeline`.
