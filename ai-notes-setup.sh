#!/usr/bin/env bash
# -------------------------------------------------------------------------
# AI notes -> Obsidian (see AI-NOTES.md). Run as root:
#
#   curl -fsSL https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main/ai-notes-setup.sh -o /root/ai-notes-setup.sh && bash /root/ai-notes-setup.sh
#
# Every 15 minutes, copies the AI/ folder from branch "ai" of the private
# vault repo into the vault's AI/ folder. Uses the GitHub key and repo address
# the nightly backup already has. Safe to run again.
# -------------------------------------------------------------------------
set -euo pipefail

BASE=https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main
DIR=/opt/ai-notes
BIN=/usr/local/bin/ai-notes-to-obsidian
LOG=/var/log/ai-notes.log
KEY=/root/.ssh/obsidian_backup_ed25519
REPO_FILE=/root/obsidian-sync/backup-repo

fail() { echo; echo "STOPPED: $*"; echo "Send this output to Claude."; exit 1; }
trap 'fail "the command on line $LINENO of the script failed (see above)"' ERR

[ "$(id -u)" -eq 0 ] || fail "run this as root"
[ -s "$KEY" ] && [ -s "$REPO_FILE" ] || fail "the GitHub backup isn't connected (OBSIDIAN-SYNC.md, Backups)"

echo "1/3 Find the vault"
VAULTS=()
while IFS= read -r -d '' dot; do
  v=$(dirname "$dot")
  case "$v" in */.*) continue ;; esac
  VAULTS+=("$v")
done < <(find /opt/obsidian/config -maxdepth 4 -type d -name .obsidian -print0 2>/dev/null)
[ ${#VAULTS[@]} -eq 1 ] || fail "expected one vault, found ${#VAULTS[@]}: ${VAULTS[*]:-none}"
echo "vault: ${VAULTS[0]}"

echo "2/3 Install the program"
mkdir -p "$DIR"; chmod 700 "$DIR"
curl -fsSL "$BASE/ai-notes-to-obsidian.py" -o "$DIR/new.py" || fail "download failed (404 = not merged into main yet)"
python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' "$DIR/new.py" || fail "the downloaded program has an error"
install -m 755 "$DIR/new.py" "$BIN"; rm -f "$DIR/new.py"
[ -d "$DIR/repo.git" ] || git init -q --bare "$DIR/repo.git"
git --git-dir "$DIR/repo.git" config core.sshCommand "ssh -i $KEY -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new"
python3 -c 'import json,sys; json.dump({"vault": sys.argv[1], "repo": sys.argv[2]}, open(sys.argv[3], "w"))' "${VAULTS[0]}" "$(cat "$REPO_FILE")" "$DIR/config.json"

echo "3/3 First run, then every 15 minutes"
flock /run/ai-notes.lock "$BIN" 2>&1 | tee -a "$LOG" || fail "the first run had a problem (see above)"
echo "*/15 * * * * root flock -n /run/ai-notes.lock $BIN >> $LOG 2>&1" > /etc/cron.d/ai-notes
chmod 644 /etc/cron.d/ai-notes
printf '%s {\n  weekly\n  rotate 4\n  compress\n  missingok\n  notifempty\n}\n' "$LOG" > /etc/logrotate.d/ai-notes

echo
echo "ALL DONE. Open Obsidian and wait a minute: an AI folder appears."
