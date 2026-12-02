# Content guide

> [!info] This is the guide for you. The rulebook for your agents is `AGENTS.md` in the kit folder. If the two differ, `AGENTS.md` wins.

**One idea, written once, used everywhere. Your publish date is the approval.**

```mermaid
flowchart TD
    A["You write a script<br/>status: new"] --> B["convert-scripts<br/>fact check, web draft, carousel preview"]
    B --> C["You review, tick the checks,<br/>set a publish date"]
    C --> D["publish-due<br/>website and carousel"]
    D --> E["post-due<br/>Buffer posts, later cleanup"]
```

## Your part

1. **Write.** Copy [[Script template]], name it `Script - <code> <number> - <title>`, set `series` and `status: new`.
2. **Convert.** Type `/convert-scripts` in Claude Code, or `convert-scripts` in Codex.
3. **Review.** Edit the `Web - …` note, tick every box under **Checks**, set `publish: YYYY-MM-DD`.
4. **Let it run.** The daily run publishes and posts what is due. Write `post: skip` if you want the website only.

## Safety

| If | Then |
|---|---|
| A check box is open | That note is not published |
| A date or required property is wrong | That note is not published |
| A slide is too crowded | That note is not published |
| The website build or push fails | Nothing is published |
| The website folder has unsaved or unpushed changes | Nothing is published |
| A different post already uses the address | It is not overwritten |
| `mode` is `draft` (the default) | Posts are saved as Buffer drafts, never published |

- Agents never set your publish date or tick your checks.
- Only you change `config.json`, including switching `mode` to `live`.
- Drafts stay in your vault. Your website repository is probably public.
- Run one daily scheduler only.

## Notes the kit may create

Without the Clarity connector, agents write their log to [[Content log]] and tasks to [[Content tasks]].

See also [[Property reference]], [[Brand guide]], [[Visual direction]].
