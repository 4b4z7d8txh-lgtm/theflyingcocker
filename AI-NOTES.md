# AI notes in Obsidian

> Plain-language summary: an AI model (Claude for now) reads your **personal**
> notes and writes its own notes in one Obsidian folder called **AI**. It
> can't change your other notes. **Work notes are off limits** (2026-12-30).

```
vault ──nightly backup──► private GitHub repo, branch main ──► AI reads
vault/AI/ ◄──every 15 min── same repo, branch "ai", folder AI/ ◄── AI writes
```

**Status 2026-12-30:** built and tested on a test copy. Not yet installed on
the server *(update this line when it is)*.

## For the AI (any model)

1. Never read work notes. Don't clone the whole vault: list names first
   (`git clone --depth 1 --filter=blob:none --no-checkout`, then
   `git ls-tree`), then use `git sparse-checkout set --no-cone` with only the
   allowed folders.
2. The rules and the list of allowed folders are in the private vault repo:
   branch `ai`, file `AI/AGENTS.md`. Read it first. If it's missing, ask.
3. Write only to branch `ai`, only `.md` files under `AI/`. Never push to `main`.
4. This repo is public: no vault content in it.

## Install (once, as `root`, after this is in `main`)

```
curl -fsSL https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main/ai-notes-setup.sh -o /root/ai-notes-setup.sh && bash /root/ai-notes-setup.sh
```

It reuses the backup's GitHub key and address, so there's nothing to type.

## Good to know

- A note you edit in `AI` is never overwritten. The new version arrives
  next to it, ending in `(new from AI)`. A note you delete stays deleted
  until the AI changes it again. The program never deletes anything.
- The nightly backup still copies the **whole** vault, work notes included, to
  the private GitHub repo. The rule stops the AI reading them; it doesn't
  remove them from GitHub.

## Actions → Apple Reminders

The Sunday task also updates `AI/Reminders.md` (branch `ai`): one action per
line, `Title | YYYY-MM-DD`, date optional, nothing else in the file. A
Shortcuts automation on the owner's iPhone reads it from the GitHub API
(read-only token, kept only in the shortcut) and adds the lines missing from
the Reminders list "Personal OS". It compares titles, so never reword a line
that is already there. One-way: ticking a reminder doesn't tick Obsidian.
*(Phone side not yet confirmed, 2026-12-30.)*

| What | Command |
|---|---|
| Did it run? (read-only) | `tail -n 20 /var/log/ai-notes.log` |
| Run now | `flock /run/ai-notes.lock ai-notes-to-obsidian` |
| Turn it off | `rm /etc/cron.d/ai-notes` |

Files: program `/usr/local/bin/ai-notes-to-obsidian`, data `/opt/ai-notes/`,
schedule `/etc/cron.d/ai-notes`.
