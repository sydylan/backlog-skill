---
name: backlog
description: Keeps one backlog list, so nothing the user sets aside gets lost between sessions. Use whenever the user says "backlog it", "put this in the backlog", "add to backlog", "park this", "sit on this", "shelve it", "save this for later" or "not now, but remember it", or leaves finished or half-finished work for another day, even if they don't name the list. Also use when they ask "what's in the backlog", "what did I park" or "what's next from the backlog", or say a backlog item is done or no longer wanted.
---

# Backlog

One list, one format, whatever session the user is in.

Left alone, each session sets things aside its own way: a memory note, a new file, a task card, or a "noted!" in a
chat nobody opens again. The user then has five backlogs and can't find any of them.

Always use the script in this skill's folder. It gives each item an ID and a date, refuses near-duplicates, and
keeps the format the same. Never write the list by hand.

```bash
S=<this skill's folder>/scripts/backlog.py
python3 $S add --what "Plain sentence of what to do" --type App --details "where the rest is"
python3 $S list                  # --type App, --find "checkout", --all for closed ones too
python3 $S edit B7 --details "PR #240 covers half of it"
python3 $S close B7 --outcome "Shipped in PR #240"
python3 $S patch csv-export      # copy uncommitted work, new files too, to backlog/csv-export.patch
python3 $S where                 # which file it is using
```

The list is `$BACKLOG_FILE` when that is set. Otherwise it is `BACKLOG.md` at the root of the git project, and always
the main checkout's, even when you are in a worktree. Outside a project it is `~/BACKLOG.md`.

## Before the first item

When the list doesn't exist yet, look for backlogs the user already has: files named backlog, todo, parked or ideas,
memory notes that say something was parked, and old chats if you can read them. If you find any, add today's item, then
offer to gather the rest. Keep the date each one was really set aside (`--date`), leave the old files where they are,
and link to them. If you find none, say nothing.

If the new list sits in a git project, tell the user once that it isn't committed, and leave that choice to them.

## When the user sets something aside

1. **Save the substance first.** The list holds one line. If the draft, the findings or the plan exist only in this
   chat, write them to a file beside the list, in `backlog/`, and put its path in `--details`. A chat, a memory note
   or a task card is not storage. An item that is complete in one line needs no details.
2. **Uncommitted work needs a copy.** A worktree gets cleaned up one day. Run `patch` from the checkout that has the
   work, then put the branch and the patch in `--details`. Don't commit, stage or stash anything unless the user asks.
3. **Add one line for each thing they would pick up on its own.** Write `--what` so it makes sense in three months to
   someone who never saw this chat. A long list of findings is one line that links to its file.
4. **Reuse the types already on the list.** Keep them few, such as App, Site, Growth, Ops.
   Write paths from the list's folder (`backlog/csv-export.patch`), not from the root of the computer.
5. **Say what you saved in one line,** with the ID. Then leave it alone. Don't start it, and don't bring it up again
   unless they ask.

If the list is committed to a repo that other people can see, they can read it too. Keep secrets and private details out.

## When the user asks what is in it

Run `list` and show it short, grouped by type, with the dates. If they ask what to do next, pick one and say why.
Before starting an item, check it is still needed. The code, the open pull requests or another session may have
moved on since it was added. If work with a patch gets picked up and set aside again, run `patch` again with the same
name, so the copy isn't the old one.

## When something is finished or dropped

`close` it and say what happened: the pull request, the page, or "dropped, changed our mind". Closed items stay in
the file, so nobody adds the same idea twice without knowing.

## When the script refuses

If the script says `BACKLOG.md` is not a list this skill wrote, the project had one before the skill. Ask the user:
move its items into the new format, or keep it and use another file (`--file`, or `BACKLOG_FILE`).

If the script stops because it can't read a line, someone edited the file by hand. Fix that line, then run it again.
Never rewrite the file from memory.
