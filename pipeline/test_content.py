"""Tests for the publishing rules. Uses a throwaway vault and git repository; nothing real is touched.

    python -m unittest discover -s pipeline
"""
import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import content

WEB = """---
kind: web
series: deep-dive
type: note
slug: {slug}
title: "A title: with a colon"
description: One sentence.
status: {status}
publish: {publish}
post: {post}
---

## Website text

First paragraph.

## Carousel

""" + "".join(
    (f"### Slide {n}\nvisual: flow | a > b > *c\ncaption: A picture\n\n" if n in (3, 5)
     else f"### Slide {n}\ntitle: Slide {n}\ntext: Some words\n\n")
    for n in range(1, 8)) + """## Social

### LinkedIn

A caption for LinkedIn.

### Instagram

A caption for Instagram.

### X

First post, with a picture.
image: 1
---
Second post.
image: 2, 3
---
Third post.

## Checks

{checks}
"""


def sh(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


class PublishTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.vault, self.site, self.remote = root / "vault", root / "site", root / "remote.git"
        self.vault.mkdir()
        sh(root, "init", "--bare", "-b", "main", str(self.remote))
        sh(root, "clone", str(self.remote), str(self.site))
        sh(self.site, "config", "user.email", "test@example.com")
        sh(self.site, "config", "user.name", "Test")
        (self.site / "src/content/writing").mkdir(parents=True)
        (self.site / "src/content/writing/_template.md").write_text("x")
        sh(self.site, "checkout", "-B", "main")
        sh(self.site, "add", ".")
        sh(self.site, "commit", "-m", "start")
        sh(self.site, "push", "-u", "origin", "main")
        saved = {k: getattr(content, k) for k in ("VAULT", "WEBSITE", "CAROUSELS", "BUILD", "RENDER", "LOCK", "CONFIG", "VERIFY", "BRAND")}
        self.addCleanup(lambda: [setattr(content, k, v) for k, v in saved.items()])
        content.VAULT, content.WEBSITE, content.CAROUSELS = self.vault, self.site, root / "social"
        content.BUILD, content.RENDER, content.LOCK = "git --version", False, root / "lock"
        content.CONFIG, content.VERIFY = root / "config.json", False
        content.BRAND = json.loads(content.BRAND_EXAMPLE.read_text(encoding="utf-8"))
        content.CONFIG.write_text(json.dumps({"site_url": "https://example.test", "mode": "draft",
                                              "channels": {"linkedin": "l" * 24, "instagram": "i" * 24, "x": "x" * 24}}), encoding="utf-8")
        env = content.os.environ
        old = env.get("PIPELINE_TODAY")
        env["PIPELINE_TODAY"] = "2026-12-05"
        self.addCleanup(lambda: env.pop("PIPELINE_TODAY") if old is None else env.update(PIPELINE_TODAY=old))

    def note(self, name="Web - a", slug="a", status="draft", publish="2026-12-05", checks="- [x] done", post=""):
        path = self.vault / f"{name}.md"
        path.write_text(WEB.format(slug=slug, status=status, publish=publish, checks=checks, post=post), encoding="utf-8")
        return path

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = content.main(list(args))
        return code, json.loads(out.getvalue())

    def remote_files(self):
        return subprocess.run(["git", "ls-tree", "-r", "--name-only", "main"], cwd=self.remote,
                              capture_output=True, text=True).stdout

    def prop(self, path, key):
        return content.split_note(content.read(path))[0].get(key)

    def test_due_note_is_published_and_marked(self):
        path = self.note()
        code, report = self.run_cli("publish-due")
        self.assertEqual((code, len(report["published"])), (0, 1))
        self.assertIn("src/content/writing/a.md", self.remote_files())
        self.assertEqual(self.prop(path, "status"), "published")
        self.assertEqual(report["tasks_needed"][0]["note"], "Web - a")
        self.run_cli("task-done", "Web - a")
        self.assertEqual(self.run_cli("publish-due")[1]["tasks_needed"], [])

    def test_missed_day_is_caught(self):
        self.note(publish="2026-12-01")
        self.assertEqual(len(self.run_cli("publish-due")[1]["published"]), 1)

    def test_future_undated_and_non_draft_stay(self):
        self.note("Web - future", "future", publish="2026-12-06")
        self.note("Web - undated", "undated", publish="")
        self.note("Web - other", "other", status="hold")
        code, report = self.run_cli("publish-due")
        self.assertEqual((code, report["published"]), (0, []))
        self.assertNotIn(".md\nsrc/content/writing/f", self.remote_files())

    def test_unticked_check_blocks_only_that_note(self):
        blocked = self.note("Web - blocked", "blocked", checks="- [ ] is this true?")
        self.note("Web - fine", "fine")
        code, report = self.run_cli("publish-due")
        self.assertEqual((code, len(report["published"])), (1, 1))
        self.assertNotIn("blocked.md", self.remote_files())
        self.assertEqual(self.prop(blocked, "status"), "draft")

    def test_bad_date_is_reported(self):
        self.note(publish="5 December")
        self.assertEqual(self.run_cli("publish-due")[0], 1)

    def test_failed_build_publishes_nothing(self):
        path = self.note()
        content.BUILD = "exit 1"
        self.assertEqual(self.run_cli("publish-due")[0], 1)
        self.assertNotIn("a.md", self.remote_files())
        self.assertFalse((self.site / "src/content/writing/a.md").exists())
        self.assertEqual(self.prop(path, "status"), "draft")

    def test_dirty_or_unpushed_website_is_refused(self):
        self.note()
        (self.site / "stray.txt").write_text("x")
        self.assertEqual(self.run_cli("publish-due")[0], 1)
        sh(self.site, "add", ".")
        sh(self.site, "commit", "-m", "unpushed")
        self.assertEqual(self.run_cli("publish-due")[0], 1)
        self.assertNotIn("a.md", self.remote_files())

    def test_failed_push_leaves_clean_repository(self):
        path = self.note()
        sh(self.site, "config", "remote.origin.pushurl", str(self.site / "nowhere.git"))
        self.assertEqual(self.run_cli("publish-due")[0], 1)
        status = subprocess.run(["git", "status", "--porcelain"], cwd=self.site, capture_output=True, text=True)
        self.assertEqual(status.stdout, "")
        self.assertEqual(self.prop(path, "status"), "draft")

    def test_existing_different_post_is_not_overwritten(self):
        self.note()
        (self.site / "src/content/writing/a.md").write_text("old")
        sh(self.site, "add", ".")
        sh(self.site, "commit", "-m", "old")
        sh(self.site, "push")
        self.assertEqual(self.run_cli("publish-due")[0], 1)
        self.assertEqual((self.site / "src/content/writing/a.md").read_text(), "old")

    def test_dry_run_changes_nothing(self):
        path = self.note()
        self.assertEqual(self.run_cli("publish-due", "--dry-run")[1]["due"][0]["slug"], "a")
        self.assertEqual(self.prop(path, "status"), "draft")
        self.assertNotIn("a.md", self.remote_files())

    # ----- social posting -----
    def render(self, slug="a"):
        folder = content.CAROUSELS / slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "carousel.pdf").write_bytes(b"%PDF")
        for n in (1, 2, 3):
            (folder / f"slide-{n}.png").write_bytes(b"png")

    def social_dirs(self):
        root = self.remote_files()
        return sorted({line.split("/")[2] for line in root.splitlines() if line.startswith("public/social/")})

    def stage(self, slug="a", post="2026-12-05"):
        path = self.note(slug=slug, name=f"Web - {slug}", status="published", post=post)
        self.render(slug)
        code, report = self.run_cli("post-prepare")
        return path, code, report

    def test_post_prepare_stages_files_and_lists_posts(self):
        path, code, report = self.stage()
        self.assertEqual((code, len(report["posts"])), (0, 1))
        entry = report["posts"][0]
        self.assertEqual(sorted(entry["channels"]), ["instagram", "linkedin", "x"])
        thread = entry["channels"]["x"]["thread"]
        self.assertEqual([len(p["images"]) for p in thread], [1, 2, 0, 0])     # the last post is the link reply
        self.assertEqual(entry["channels"]["x"]["thread"][-1]["text"], "Full article: https://example.test/writing/a")
        self.assertTrue(entry["pdf"].startswith("https://example.test/social/a-"))
        self.assertEqual(len(entry["images"]), 3)
        self.assertEqual(self.social_dirs(), [entry["folder"]])
        self.assertEqual(self.prop(path, "social"), "staged")
        again = self.run_cli("post-prepare")[1]          # not staged twice
        self.assertEqual(len(again["posts"]), 1)
        self.assertEqual(self.social_dirs(), [entry["folder"]])

    def test_post_prepare_needs_a_published_note_not_skipped_and_captions(self):
        self.note(slug="future", name="Web - future", status="published", post="2026-12-09")   # held by a later date
        self.note(slug="skipped", name="Web - skipped", status="published", post="skip")
        self.note(slug="nodate", name="Web - nodate", status="draft")                          # not published yet
        for slug in ("future", "skipped", "nodate"):
            self.render(slug)
        code, report = self.run_cli("post-prepare")
        self.assertEqual((code, report["posts"], self.social_dirs()), (0, [], []))
        path = self.note(slug="a", status="published", post="2026-12-05")
        path.write_text(path.read_text(encoding="utf-8").replace("### Instagram", "### Elsewhere"), encoding="utf-8")
        self.render("a")
        self.assertEqual(self.run_cli("post-prepare")[0], 1)
        self.assertEqual(self.social_dirs(), [])

    def test_a_published_note_needs_no_post_date(self):
        _, code, report = self.stage(post="")
        self.assertEqual((code, len(report["posts"])), (0, 1))

    def test_a_channel_added_later_is_posted_and_blocks_cleanup(self):
        path, _, report = self.stage()
        self.run_cli("post-record", "Web - a", "linkedin=id1", "instagram=id2", "x=id3")
        self.assertEqual(self.prop(path, "social"), "posted")
        cfg = json.loads(content.CONFIG.read_text(encoding="utf-8"))
        cfg["channels"]["threads"] = "t" * 24
        content.CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
        entry = self.run_cli("post-prepare")[1]["posts"][0]
        self.assertEqual(list(entry["channels"]), ["threads"])
        same = entry["channels"]["threads"]["thread"]
        self.assertEqual([p["text"] for p in same], ["First post, with a picture.", "Second post.", "Third post.", "Full article: https://example.test/writing/a"])  # the X thread
        old = self.statuses(self.vault.parent, ["id1", "id2", "id3"], "sent", "2026-11-01T00:00:00Z")
        kept = self.run_cli("post-cleanup", "--statuses", old)[1]["kept"]
        self.assertIn("threads", kept[0]["reason"])                       # files stay until Threads is done too
        self.assertEqual(self.social_dirs(), [report["posts"][0]["folder"]])
        self.assertEqual(self.run_cli("post-record", "Web - a", "threads=id4")[1]["still_missing"], [])
        done = self.statuses(self.vault.parent, ["id1", "id2", "id3", "id4"], "sent", "2026-11-01T00:00:00Z")
        self.assertEqual(self.run_cli("post-cleanup", "--statuses", done)[1]["cleaned"], ["Web - a"])
        self.assertEqual(self.social_dirs(), [])

    def test_first_comment_carries_the_article_link_only_once_published(self):
        cfg = json.loads(content.CONFIG.read_text(encoding="utf-8"))
        cfg["first_comment"] = ["linkedin"]
        content.CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
        self.note(slug="live", name="Web - live", status="published", post="2026-12-05")
        self.render("live")
        entries = {e["note"]: e for e in self.run_cli("post-prepare")[1]["posts"]}
        self.assertEqual(entries["Web - live"]["channels"]["linkedin"]["first_comment"], "Full article: https://example.test/writing/live")
        self.assertNotIn("first_comment", entries["Web - live"]["channels"]["instagram"])

    def schedule(self, **extra):
        cfg = json.loads(content.CONFIG.read_text(encoding="utf-8"))
        cfg["schedule"] = {"linkedin": {"days": [0, 1, 2, 3, 4], "times": ["16:00", "17:00", "18:00"]},
                           "x": {"times": ["15:00", "16:00"]}}
        cfg.update(extra)
        content.CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
        content.os.environ["PIPELINE_NOW"] = "2026-12-05T08:00:00Z"                  # a Saturday
        self.addCleanup(lambda: content.os.environ.pop("PIPELINE_NOW", None))

    def due(self, report, note):
        entry = next(e for e in report["posts"] if e["note"] == note)
        return {name: c.get("dueAt") for name, c in entry["channels"].items()}

    def test_posting_times_one_a_day_by_default(self):
        self.schedule()
        for slug in ("a", "b", "c"):
            self.note(slug=slug, name=f"Web - {slug}", status="published", post="2026-12-05")
            self.render(slug)
        posts = self.run_cli("post-prepare")[1]
        times = {n: self.due(posts, f"Web - {n}") for n in "abc"}
        self.assertEqual([times[n]["linkedin"] for n in "abc"],
                         ["2026-12-07T16:00:00Z", "2026-12-08T16:00:00Z", "2026-12-09T16:00:00Z"])   # weekdays only, one a day
        self.assertEqual([times[n]["x"] for n in "abc"],
                         ["2026-12-05T15:00:00Z", "2026-12-06T15:00:00Z", "2026-12-07T15:00:00Z"])
        self.assertNotIn("instagram", times["a"] and {k: v for k, v in times["a"].items() if v})  # no schedule, no time
        again = self.run_cli("post-prepare")[1]                                      # times are kept, not moved
        self.assertEqual(self.due(again, "Web - a")["linkedin"], "2026-12-07T16:00:00Z")

    def test_several_posts_a_day_up_to_the_cap(self):
        self.schedule(per_day=2, max_per_day=2)
        for slug in ("a", "b", "c"):
            self.note(slug=slug, name=f"Web - {slug}", status="published", post="2026-12-05")
            self.render(slug)
        posts = self.run_cli("post-prepare")[1]
        self.assertEqual([self.due(posts, f"Web - {n}")["linkedin"] for n in "abc"],
                         ["2026-12-07T16:00:00Z", "2026-12-07T17:00:00Z", "2026-12-08T16:00:00Z"])  # two a day, the cap stops a third

    def test_plan_gives_times_to_existing_posts(self):
        self.schedule()
        path, _, _ = self.stage()
        self.run_cli("post-record", "Web - a", "linkedin=id1", "instagram=id2", "x=id3")
        plan = self.run_cli("post-plan", "Web - a")[1]["plan"]
        self.assertEqual(plan["linkedin"], {"post": "id1", "dueAt": "2026-12-07T16:00:00Z"})
        self.assertEqual(plan["instagram"]["dueAt"], None)

    def test_x_thread_rules(self):
        urls = [f"https://example.test/s{i}.png" for i in range(1, 5)]
        nl = "\n"
        good = nl.join(["One.", "image: 1", "---", "Two.", "---", "Three."])
        thread = content.parse_x_thread(good, urls, "https://example.test/writing/a")
        self.assertEqual((len(thread), thread[0]["images"], thread[-1]["text"]),
                         (4, [urls[0]], "Full article: https://example.test/writing/a"))
        bad = [
            ["One.", "---", "Two.", "---", "Three."],                          # no picture in post 1
            ["One.", "image: 1", "---", "Two."],                                # too few posts
            ["One.", "image: 1", "---", "Two.", "---", "See https://x.test"],   # link in the thread
            ["One.", "image: 9", "---", "Two.", "---", "Three."],              # no such slide
            ["x" * 281, "image: 1", "---", "Two.", "---", "Three."],            # too long
        ]
        for lines in bad:
            with self.assertRaises(content.Problem):
                content.parse_x_thread(nl.join(lines), urls, "")

    def test_post_prepare_refuses_a_dirty_website(self):
        self.note(status="published", post="2026-12-05")
        self.render()
        (self.site / "stray.txt").write_text("x")
        self.assertEqual(self.run_cli("post-prepare")[0], 1)
        self.assertEqual(self.social_dirs(), [])

    def statuses(self, tmp, ids, status="sent", sent="2026-12-01T10:00:00Z"):
        path = tmp / "statuses.json"
        path.write_text(json.dumps({i: {"status": status, "sentAt": sent} for i in ids}), encoding="utf-8")
        return str(path)

    def test_cleanup_waits_for_sent_posts_and_the_grace_period(self):
        path, _, report = self.stage()
        folder = report["posts"][0]["folder"]
        partial = self.run_cli("post-record", "Web - a", "linkedin=id1")[1]
        self.assertEqual(partial["still_missing"], ["instagram", "x"])          # one channel recorded, one to go
        self.assertEqual(self.prop(path, "social"), "staged")
        self.assertEqual(list(self.run_cli("post-prepare")[1]["posts"][0]["channels"]), ["instagram", "x"])
        self.assertEqual(self.run_cli("post-record", "Web - a", "instagram=id2", "x=id3")[0], 0)
        self.assertEqual(self.prop(path, "social"), "posted")
        tmp = self.vault.parent
        self.assertEqual(self.run_cli("post-cleanup")[1]["check"], [{"note": "Web - a", "ids": ["id1", "id2", "id3"]}])
        for status in ("draft", "scheduled", "error"):                       # not sent: keep
            self.run_cli("post-cleanup", "--statuses", self.statuses(tmp, ["id1", "id2", "id3"], status))
            self.assertEqual(self.social_dirs(), [folder])
        self.run_cli("post-cleanup", "--statuses", self.statuses(tmp, ["id1", "id2", "id3"], "sent", "2026-12-04T10:00:00Z"))
        self.assertEqual(self.social_dirs(), [folder])                       # sent yesterday: grace
        code, report = self.run_cli("post-cleanup", "--statuses", self.statuses(tmp, ["id1", "id2", "id3"], "sent", "2026-12-02T10:00:00Z"))
        self.assertEqual((code, report["cleaned"]), (0, ["Web - a"]))
        self.assertEqual(self.social_dirs(), [])
        self.assertEqual(self.prop(path, "social"), "cleaned")

    def test_cleanup_only_removes_the_recorded_folder(self):
        path, _, report = self.stage()
        self.run_cli("post-record", "Web - a", "linkedin=id1", "instagram=id2", "x=id3")
        other = self.site / "public" / "social" / "someone-elses"
        other.mkdir(parents=True)
        (other / "keep.txt").write_text("keep")
        sh(self.site, "add", ".")
        sh(self.site, "commit", "-m", "other")
        sh(self.site, "push")
        self.run_cli("post-cleanup", "--statuses", self.statuses(self.vault.parent, ["id1", "id2", "id3"], "sent", "2026-11-01T00:00:00Z"))
        self.assertEqual(self.social_dirs(), ["someone-elses"])
        text = path.read_text(encoding="utf-8").replace("social: cleaned", "social: posted")
        path.write_text(text.replace("social_folder: " + report["posts"][0]["folder"], "social_folder: ../.."), encoding="utf-8")
        code = self.run_cli("post-cleanup", "--statuses", self.statuses(self.vault.parent, ["id1", "id2", "id3"], "sent", "2026-11-01T00:00:00Z"))[0]
        self.assertEqual(code, 1)                                            # a folder outside public/social is refused
        self.assertEqual(self.social_dirs(), ["someone-elses"])

    def test_rebuild_all_covers_published_and_draft_notes(self):
        self.note("Web - ED - one", "one")
        self.note("Web - ED - two", "two", status="published")
        code, report = self.run_cli("rebuild-all")
        self.assertEqual((code, len(report["carousels"])), (0, 2))

    def test_slide_structure_is_enforced(self):
        path = self.note()
        text = path.read_text(encoding="utf-8")
        bad = [
            text.replace("visual: flow | a > b > *c\ncaption: A picture\n", "", 1),   # a slide with nothing on it
            text.replace("visual: flow | a > b > *c", "visual: pie | a ; b", 1),      # unknown picture kind
            text.replace("title: Slide 1", "title: " + "word " * 15, 1),             # title too long
            text.replace("title: Slide 2", "title: Both\nvisual: flow | a > b", 1),   # text and picture on one slide
        ]
        for variant in bad:
            path.write_text(variant, encoding="utf-8")
            self.assertEqual(self.run_cli("publish-due")[0], 1)
        self.assertNotIn("a.md", self.remote_files())

    def test_new_scripts_and_mark_converted(self):
        script = self.vault / "My script.md"
        script.write_text("---\nseries: standalone\nstatus: new\n---\nΕλληνικά\n", encoding="utf-8")
        self.assertEqual(self.run_cli("list-new")[1]["scripts"][0]["note"], "My script")
        self.note()
        self.run_cli("mark-converted", "My script", "Web - a")
        self.assertEqual(self.prop(script, "status"), "converted")
        self.assertIn("Ελληνικά", content.read(script))


    # ----- safe first run and setup -----
    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.vault.glob("*.md")}, self.remote_files()

    def test_dry_run_of_a_note_changes_nothing_and_carries_no_channel_ids(self):
        self.schedule()
        self.note(publish="", checks="- [ ] open")
        before = self.snapshot()
        code, report = self.run_cli("dry-run", "Web - a")
        self.assertEqual((code, report["dry_run"], report["open_checks"]), (0, True, ["open"]))
        entry = report["would_post"][0]
        self.assertEqual(entry["mode"], "dry-run")
        self.assertNotIn("channelId", json.dumps(report))
        self.assertEqual(entry["channels"]["linkedin"]["dueAt"], "2026-12-07T16:00:00Z")
        self.assertIn('title: "A title: with a colon"', report["website_markdown"])
        self.assertEqual(self.snapshot(), before)

    def test_post_prepare_dry_run_changes_nothing_and_carries_no_channel_ids(self):
        self.note(status="published", post="")
        before = self.snapshot()
        code, report = self.run_cli("post-prepare", "--dry-run")
        self.assertEqual((code, report["posts"], len(report["would_post"])), (0, [], 1))
        self.assertNotIn("channelId", json.dumps(report))
        self.assertEqual((self.snapshot(), self.social_dirs()), (before, []))

    def test_without_a_config_file_nothing_is_published_or_posted(self):
        path = self.note()
        content.CONFIG = content.CONFIG.parent / "missing.json"
        for command in ("publish-due", "post-prepare"):
            code, report = self.run_cli(command)
            self.assertEqual(code, 1)
            self.assertIn("config.json", report["problems"][0]["reason"])
        self.assertEqual(self.prop(path, "status"), "draft")
        self.assertNotIn("a.md", self.remote_files())

    def test_placeholder_channel_ids_are_refused(self):
        content.CONFIG.write_text(json.dumps({"channels": {"linkedin": "REPLACE_ME"}}), encoding="utf-8")
        self.note(status="published", post="")
        self.render()
        code, report = self.run_cli("post-prepare")
        self.assertEqual(code, 1)
        self.assertIn("placeholder", report["problems"][0]["reason"])
        self.assertEqual(self.social_dirs(), [])

    def test_a_website_inside_another_repository_is_refused(self):
        self.note()
        content.WEBSITE = self.site / "src"
        code, report = self.run_cli("publish-due")
        self.assertEqual(code, 1)
        self.assertIn("repository of its own", report["problems"][0]["reason"])

    def test_check_lists_what_is_missing(self):
        code, report = self.run_cli("check")
        self.assertEqual(code, 1)
        found = {item["check"]: item["ok"] for item in report["checks"]}
        self.assertTrue(found["the vault folder exists"])
        self.assertFalse(found["the Clarity plugin is set up in the vault"])
        plugin = self.vault / ".obsidian/plugins/clarity"
        plugin.mkdir(parents=True)
        (plugin / "mcp-server.js").write_text("x")
        found = {item["check"]: item["ok"] for item in self.run_cli("check")[1]["checks"]}
        self.assertTrue(found["the Clarity plugin is set up in the vault"])

    def test_carousel_uses_the_brand_file(self):
        content.BRAND["signature"], content.BRAND["colours"]["accent"] = "somebody", "#123456"
        page = content.carousel_html(content.load_web(self.note()), "social.css")
        for wanted in ("somebody", "--accent: #123456;", 'fill="#123456"'):
            self.assertIn(wanted, page)

    def test_sample_vault_notes_are_valid(self):
        content.VAULT = content.ROOT / "vault-template"
        samples = [path for path, props, _ in content.notes() if props.get("kind") == "web"]
        self.assertTrue(samples)
        cfg = json.loads(content.CONFIG_EXAMPLE.read_text(encoding="utf-8"))
        for path in samples:
            post = content.load_web(path)
            content.post_entry(path, post["props"], content.split_note(content.read(path))[1], cfg, "x",
                               content.planned_files(post))


if __name__ == "__main__":
    unittest.main()
