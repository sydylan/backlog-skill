# backlog-skill

A [Claude Code](https://claude.com/claude-code) skill that gives you one backlog, in one format, across every session.

You tell Claude "let's backlog that" in ten different sessions. One writes a memory note. One makes a new file. One says "noted!" and it's gone when the chat is. Ask for your backlog a month later and there isn't one.

With this skill, "backlog it" always does the same thing:

| ID | Added | Type | What | Details |
|---|---|---|---|---|
| B3 | 2026-03-14 | Site | Show only the 4 newest posts on the blog, with a See all link | backlog/blog-layout.md |
| B2 | 2026-03-09 | App | Let people export their data as CSV | Finished, uncommitted. Branch csv-export. Copy: backlog/csv-export.patch |
| B1 | 2026-02-27 | Growth | Email the three newsletters that cover tools like ours | backlog/newsletter-emails.md (drafts, not sent) |

## Install

You need Claude Code, Python 3.8 or later, and git.

```bash
git clone https://github.com/sydylan/backlog-skill.git ~/.claude/skills/backlog
```

Start a new Claude Code session. There is nothing to set up.

## Use

Just talk:

- "Backlog it." "Park this." "Let's sit on that for now."
- "What's in the backlog?"
- "What should I pick up next?"
- "B2 is done."

Already have backlogs all over the place? Ask: "Gather everything I've parked into the backlog."

## What it does for you

- **Saves the substance, not only the title.** If the drafts or the plan exist only in the chat, Claude writes them to a file first and links it.
- **Keeps a copy of unfinished work.** Uncommitted changes, new files included, are saved as a patch, so cleaning up a branch or a worktree doesn't lose them. Your work itself isn't touched.
- **Dates everything,** so you can tell a fresh idea from a stale one.
- **Catches repeats.** Adding something close to an item you already have shows you that item instead.
- **Then leaves you alone.** It won't start parked work or bring it up again until you ask.

A small Python script writes the list, not the model. That's why the format stays the same and why two sessions can add to it at once.

## Where the list lives

| Where you are | The list |
|---|---|
| In a git project | `BACKLOG.md` at the project's root. From a worktree it's still the main checkout's, so it outlives the worktree |
| Anywhere else | `~/BACKLOG.md` |
| You want one list for everything | Set `BACKLOG_FILE` |

To set `BACKLOG_FILE` for every session, add it to `~/.claude/settings.json`:

```json
{ "env": { "BACKLOG_FILE": "~/notes/BACKLOG.md" } }
```

It's an ordinary Markdown file. Commit it or add it to `.gitignore`. If you commit it to a public repo, everyone can read it.

## The script on its own

```bash
python3 ~/.claude/skills/backlog/scripts/backlog.py --help
```

`add`, `list`, `edit`, `close`, `patch`, `check` and `where`. It uses only Python's standard library, and it never goes online.

If you edit the file by hand and break a line, the script stops and shows you that line. It doesn't guess, and it doesn't drop it.

## Tests

```bash
python3 -m unittest discover tests
```

They run on macOS, Linux and Windows for every change.

## License

MIT
