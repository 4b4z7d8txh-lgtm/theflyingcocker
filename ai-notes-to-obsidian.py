#!/usr/bin/env python3
"""Copy the AI/ folder from the private vault repo (branch "ai") into Obsidian.

Runs from cron, installed by ai-notes-setup.sh. See AI-NOTES.md.
- Writes only .md files, only inside <vault>/AI/. Never deletes anything.
- A note changed in Obsidian is never overwritten: the new version arrives
  next to it as "<name> (new from AI).md".
- A note deleted in Obsidian stays deleted until the AI changes it again.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time

DIR = os.environ.get("AI_NOTES_DIR", "/opt/ai-notes")
BRANCH = "ai"
FOLDER = "AI"
MAX_BYTES = 1_000_000


def log(msg):
    print(time.strftime("%F %T"), msg, flush=True)


def git(*args):
    return subprocess.run(["git", "--git-dir", os.path.join(DIR, "repo.git"), *args],
                          check=True, capture_output=True, timeout=120).stdout


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save(path, data, owner=None):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".ai-notes-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644 if owner else 0o600)
        if owner:
            os.chown(tmp, *owner)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def make_dirs(vault, rel_dir, owner):
    """Create the folders one by one; refuse to pass through a link."""
    path = vault
    for part in rel_dir.split("/"):
        path = os.path.join(path, part)
        if os.path.islink(path):
            raise ValueError("folder is a link")
        if not os.path.isdir(path):
            os.mkdir(path, 0o755)
            os.chown(path, *owner)


def main():
    with open(os.path.join(DIR, "config.json")) as f:
        cfg = json.load(f)
    vault = cfg["vault"]
    if not os.path.isdir(os.path.join(vault, ".obsidian")):
        sys.exit(f"PROBLEM: no Obsidian vault at {vault}")
    st = os.stat(vault)
    owner = (st.st_uid, st.st_gid)

    git("fetch", "-q", "--depth", "1", cfg["repo"], f"+refs/heads/{BRANCH}:refs/heads/{BRANCH}")

    state_path = os.path.join(DIR, "state.json")
    state = {}
    if os.path.exists(state_path):
        with open(state_path) as f:
            state = json.load(f)

    written = 0
    for entry in git("ls-tree", "-r", "-z", f"refs/heads/{BRANCH}", "--", FOLDER + "/").split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, _, blob = meta.decode().split()
        rel = raw.decode("utf-8", "replace")
        parts = rel.split("/")
        if (mode != "100644" or not rel.endswith(".md") or parts[0] != FOLDER
                or any(p.startswith(".") for p in parts)):
            log(f"SKIPPED {rel!r} (only plain .md notes are copied)")
            continue
        data = git("cat-file", "blob", blob)
        if len(data) > MAX_BYTES:
            log(f"SKIPPED {rel!r} (too big)")
            continue
        new = digest(data)
        last = state.get(rel)
        if last == new:
            continue
        try:
            make_dirs(vault, os.path.dirname(rel), owner)
            target = os.path.join(vault, rel)
            if os.path.lexists(target):
                if os.path.islink(target) or not os.path.isfile(target):
                    raise ValueError("not an ordinary file")
                with open(target, "rb") as f:
                    current = digest(f.read())
                if current not in (last, new):
                    target = target[:-3] + " (new from AI).md"
                    log(f"KEPT your version of {rel!r}")
            save(target, data, owner)
        except (ValueError, OSError) as e:
            log(f"PROBLEM with {rel!r}: {e}")
            continue
        state[rel] = new
        save(state_path, json.dumps(state, indent=1).encode())
        written += 1
        log(f"wrote {os.path.relpath(target, vault)!r}")
    if written:
        log(f"done, {written} note(s)")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(time.strftime("%F %T ") + "PROBLEM: git: " + e.stderr.decode("utf-8", "replace").strip())
    except subprocess.TimeoutExpired:
        sys.exit(time.strftime("%F %T ") + "PROBLEM: GitHub took too long, will retry")
