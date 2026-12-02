# Property reference

Properties are the lines between the `---` marks at the top of a note. The pipeline reads only flat `key: value` lines.

## Script notes

| Property | Values | Set by |
|---|---|---|
| `series` | a series key from `brand.json` | You |
| `status` | `new` (convert me), `converted` | You, then the agent |
| `type` | optional: one of the `types` in `brand.json` | You |

## Web notes

| Property | Meaning | Set by |
|---|---|---|
| `kind: web` | Marks a web note | Agent |
| `series`, `type` | As above | Agent |
| `slug` | The address: lower-case letters, digits, single hyphens | Agent |
| `title`, `description` | Title and one-sentence summary | Agent, you edit |
| `category` | Optional; overrides the series' category | You |
| `status` | `draft`, then `published` | Agent, then pipeline |
| `publish` | `YYYY-MM-DD`. **This is the approval** | **You only** |
| `post` | `skip` for website only, or a later date to hold social posts | **You only** |
| `task` | `pending`, `added` | Pipeline |
| `social` | `staged`, `posted`, `cleaned` | Pipeline |
| `social_folder`, `buffer_posts`, `scheduled`, `posted_on` | Bookkeeping for posting and cleanup | Pipeline |

## Sections of a web note

| Section | Content |
|---|---|
| `## Website text` | The article, in Markdown, with `###` headings |
| `## Carousel` | 6 to 14 `### Slide N` blocks |
| `## Social` | One `### Channel` block per channel; `### X` also serves Threads |
| `## Checks` | `- [ ]` lines you must tick before publishing, or `None.` |

## Slide limits

| Slide | Fields | Limit |
|---|---|---|
| Text | `label`, `title`, `text` | title 14 words, text 32 words |
| Picture | `label`, `visual`, `caption` | caption 10 words; never first or last |

The `visual:` kinds are listed in `AGENTS.md`.
