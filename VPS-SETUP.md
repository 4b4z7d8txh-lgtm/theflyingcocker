# VPS runbook — The Flying Cocker

How the live site is hosted, how its parts fit together, and how to deploy
changes. Server facts below were confirmed on the server on 2026-11-05 unless
marked *(unconfirmed)*.

> Plain-language summary: the website lives on a Linux server (a Fasthosts VPS).
> Nginx serves four addresses: the main site (`www.`), the notes vault (`ob.`),
> workflows (`wf.`) and the Zotero library (`zo.`). One login on `www.` gets you
> into all of them (Zotero's own file sync at `zo.…/dav/` has its own password).

Related guides in this repo:
- **[SUBDOMAINS.md](SUBDOMAINS.md)**: how `wf.`/`ob.`, Docker, nginx and the sign-on helper were set up.
- **[OBSIDIAN-SYNC.md](OBSIDIAN-SYNC.md)**: phone + work-laptop sync (Self-hosted LiveSync via CouchDB) and backups.
- **[ZOTERO-SYNC.md](ZOTERO-SYNC.md)**: Zotero attachment-file sync over WebDAV (`zo.`) and its backups.
- **[ZOTERO-OBSIDIAN.md](ZOTERO-OBSIDIAN.md)**: Zotero notes and highlights copied into the Obsidian vault every 15 minutes.
- **[AI-NOTES.md](AI-NOTES.md)**: AI-written notes copied into the vault's `AI` folder; which notes an AI may read.
- **[MINECRAFT-SERVER.md](MINECRAFT-SERVER.md)**: the Bedrock game server (`mc.`).
- **[SETUP.md](SETUP.md)**: Firebase setup.

---

## Source of truth

- **Repo:** `4b4z7d8txh-lgtm/theflyingcocker`, branch **`main`**.
- `main` is the GitHub default branch and the only branch. The old
  `claude/...` branches were checked (nothing missing from `main`) and
  deleted on 2026-11-11. **Only deploy from `main`.**
- The server downloads files from the public raw GitHub URL with `curl`. No
  keys are needed.

## The server at a glance

| Thing | Value |
|-------|-------|
| Host | Fasthosts VPS, Ubuntu 24.04 LTS |
| Web server | Nginx 1.24 |
| HTTPS | Certbot / Let's Encrypt (auto-renews) |
| Log in | SSH as `root` |
| OpenSSH | Ubuntu's own package, `1:9.6p1-3ubuntu13.20` (checked 2026-12-30). Keep using `apt`: Ubuntu adds security fixes to 9.6, so don't build 10.x by hand. |
| Files owned by | user `deployuser`, group `www-data` |
| Owner's terminal | **Phone.** Pasted text loses its line breaks, so every command given to the owner must be a **single line** (join steps with `;` or `&&`). |

## Subdomains

| Address | Nginx file | Static pages (repo → server) | `/app/` goes to | Other |
|---|---|---|---|---|
| `theflyingcocker.co.uk`, `www.` | `/etc/nginx/sites-enabled/default` | repo root → `/var/www/html` | — | `/auth/` → sign-on helper on `127.0.0.1:8787` (`/etc/nginx/snippets/fc-auth-endpoints.conf`) |
| `ob.theflyingcocker.co.uk` | `/etc/nginx/sites-enabled/ob.theflyingcocker.co.uk` | `subdomains/ob/` → `/var/www/ob` | Obsidian in Docker, `127.0.0.1:3000` | `/couchdb/` → CouchDB in Docker, `127.0.0.1:5984` (LiveSync) |
| `wf.theflyingcocker.co.uk` | `/etc/nginx/sites-enabled/wf.theflyingcocker.co.uk` | `subdomains/wf/` → `/var/www/wf` | n8n in Docker, `127.0.0.1:5678` | `/app/webhook/` and `/app/webhook-test/` have their own rule (n8n webhooks) |
| `zo.theflyingcocker.co.uk` *(set up by `zotero-webdav-setup.sh`, live since 2026-11-11)* | `/etc/nginx/sites-enabled/zo.theflyingcocker.co.uk` | `subdomains/zo/` → `/var/www/zo` | Zotero in Docker (`zotero-web`), `127.0.0.1:3010` *(added by `zotero-web-setup.sh`, not yet run)* | `/dav/` → WebDAV server in Docker (`zotero-webdav`), `127.0.0.1:8090`, own password, members gate off (`/etc/nginx/snippets/fc-zotero-dav.conf`). Files in `/opt/zotero-webdav/data` |

`subdomains/shared/landing.css` is deployed as `assets/landing.css` in
`/var/www/ob`, `/var/www/wf` and `/var/www/zo`.
Also present: `/etc/nginx/snippets/fc-admin-gate.conf` (the members-only gate).

### What's in `/var/www/html`

```
index.html                 <- login page (Firebase sign-in, then sign-on cookie, then ?next=)
members.html               <- members home: nav (Home, Minecraps, Workflows, Vault, Library) + Firestore content
minecraps.html             <- members page: family Minecraft server info
assets/firebase-config.js  <- Firebase web config (public by design)
assets/session.js          <- single sign-on: /auth/session, /auth/logout, safe ?next=
assets/members-guard.js    <- shared login gate used by every members page
assets/members.css         <- shared members styling
assets/img/portrait.jpg    <- no longer shown on any page
index.html.mockup.bak      <- old mockup (not linked)
```

New members page: copy `minecraps.html`, call `guardMembersPage()`, and add it
to the `<nav>` in every members page.

## Single sign-on (one login for every subdomain)

1. Login on `www.` (`index.html`) with Firebase email/password.
2. `assets/session.js` sends the Firebase ID token to `POST /auth/session`. The
   sign-on helper sets an `fc_session` cookie valid on all `*.theflyingcocker.co.uk`.
3. On `ob.`/`wf.`, nginx checks every request with `auth_request` → `location = /_auth`
   → `http://127.0.0.1:8787/auth/verify` (204 = in, 401 = out).
4. Not signed in → `location @fc_login` → `https://www.theflyingcocker.co.uk/?next=https://<host><path>`.
   After login, `index.html` returns there (only `https://*.theflyingcocker.co.uk`).
5. Sign out calls `POST /auth/logout` and signs out of Firebase.

**Sign-on helper (fc-auth)**
- Source in repo: `auth-service/`. Live copy: `/opt/fc-auth/` (Node, `server.js`,
  listens on `127.0.0.1:8787` only). The systemd unit is `fc-auth.service`.
- POSTs are refused (403) unless `Origin` is the `www.` site. **Log in at
  `https://www.theflyingcocker.co.uk`, not the address without `www`.**
- `/opt/fc-auth/service-account.json` is a Firebase **secret key**. Never print,
  copy or commit it (`.gitignore` blocks `service-account*.json`).

## Firebase

- Project id `theflyingcocker`. Email/Password sign-in, public sign-up off.
  Add members in Firebase console → Authentication → Users.
- Members home content: Firestore `members/home` (`heading`, `body`).
- If login says "unauthorized domain": add the domain in Authentication →
  Settings → Authorized domains.

---

## Deploying changes

Pushing to GitHub does **not** update the live site. Run on the server as
`root`. Each command is a single line, so it can be pasted from a phone.

**Main site** (edit the file list to what changed):
```bash
cd /var/www/html && for f in index.html members.html minecraps.html assets/session.js assets/members-guard.js assets/members.css assets/firebase-config.js; do mkdir -p "$(dirname "$f")"; curl -fsSL "https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main/$f" -o "$f" && echo "updated $f" || echo "FAILED $f"; done; chown -R deployuser:www-data /var/www/html; echo Done
```

**Subdomain landing pages** (`ob` or `wf`): see SUBDOMAINS.md §8 for the
exact source → destination paths.

**`zo.` landing page:**
```bash
cd /var/www/zo && mkdir -p assets && curl -fsSL https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main/subdomains/zo/index.html -o index.html && curl -fsSL https://raw.githubusercontent.com/4b4z7d8txh-lgtm/theflyingcocker/main/subdomains/shared/landing.css -o assets/landing.css && chown -R deployuser:www-data /var/www/zo && echo Done
```

Then test in a **private/incognito tab**, because phones cache pages heavily.

**Gotcha:** every setup and deploy line downloads from `main`. If `curl` says
**404**, that file isn't merged into `main` yet (run `/wrap-up` first).

**Rule:** the repo must match the server. If a change is made directly on the
server, put it in the repo too. Otherwise the next deploy silently overwrites it.
This happened on 2026-11-05: a deploy from an out-of-date branch replaced the
live login and members pages and broke the sign-on until they were rebuilt.
After the switch to `main`, run the main-site deploy above once so the
server matches `main` again.

---

## Open items

0. **Finish the switch to `main` (from the 2026-11-05 chat):**
   - ~~Make `main` the GitHub default branch~~ — done 2026-11-11.
   - Deploy `main` to `/var/www/html` once (command under "Deploying changes").
     Until then, the live `index.html` and `members.html` are the rebuilt
     versions from `claude/landing-page-login-rghgnd` (they work, but differ from
     `main`). After deploying, check: log in at `www.`, see the top menu (Home,
     Minecraps, Workflows, Vault), and confirm Vault and Workflows open.
1. ~~Vault shows Obsidian's Quick Start~~ **Done 2026-11-13:** the browser
   Obsidian on `ob.` now syncs with the phone through LiveSync (see
   OBSIDIAN-SYNC.md §3; setup choices: Join → compare time and take newer →
   delete files deleted elsewhere). Gotchas: "Failed to parse setup URI" =
   link damaged by the work mailbox; Obsidian's own ✕ quits the app on the
   server (reopen: right-click the empty screen → Obsidian, or
   `docker restart` the linuxserver/obsidian container). Leave by closing
   the browser tab, then Sign out on the members page. Nightly vault
   backup checked 2026-12-02: runs every night ("backup OK" in
   `/var/log/obsidian-backup.log`, files in `/root/backups/obsidian`).
   **But the GitHub copy was never connected**: `/root/obsidian-sync/backup-repo`
   was missing, so the private repo `4b4z7d8txh-lgtm/obsidian-vault` only
   had its "Initial commit" (2 Nov). Fix given 2026-12-02: make the deploy
   key, add it on GitHub with write access, save the repo address, run the
   backup once. **Connected and working** (checked 2026-12-30: newest commit
   is "Backup 2026-12-25"; nights with no changes make no commit). Claude can
   read the vault by adding that private repo to a chat (**personal notes
   only**, see AI-NOTES.md).
   **Gotcha:** the copy is one-way (server → GitHub). Never push to that
   repo's `main`: the edit won't reach Obsidian, and the nightly push would
   then be rejected. Never put vault content in this repo, which is public.
2. **Second password on the vault** (after the website login): probably the
   Obsidian container's own login *(unconfirmed)*. Owner wants one login.
3. The ob./wf. landing pages and `minecraps.html` still mention "Flying Cocker"
   in their body text (not in the header). The owner asked to remove the name
   from every page. Confirm with the owner whether the body text counts.
4. Security hardening: ufw firewall, key-only SSH, `unattended-upgrades`.
   **Gotcha (post-quantum SSH, e.g. the Termius checklist email):** never add
   `KexAlgorithms mlkem768x25519-sha256` on Ubuntu 24.04. OpenSSH 9.6 rejects
   it and SSH won't start again (lockout). It needs OpenSSH 9.9+, and
   `ssh-mldsa44-ed25519` keys need 10.6+. Revisit after an Ubuntu upgrade.
   **Key-only SSH, in progress (2026-12-30):** the owner made an ED25519 key in
   Termius, and it now connects without asking for a password. Next step, with
   a chat reminder set for 2027-01-06: first check the Fasthosts web console
   opens (the way back in), then run this **from the window that logged in with
   the key** and keep it open. It changes nothing if that window didn't use the
   key. Tested on a test machine, not yet run on the server:
   ```bash
   F=/etc/ssh/sshd_config.d/00-key-only.conf; read -r IP PORT _ <<<"$SSH_CONNECTION"; if journalctl -t sshd -o cat --since -1day | grep -qF "Accepted publickey for root from $IP port $PORT "; then printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > $F; if sshd -t && sshd -T | grep -qx 'passwordauthentication no' && systemctl reload ssh; then echo "DONE - key-only login is on"; else rm -f $F; echo "NOT CHANGED - send me the output"; fi; else echo "NOT CHANGED - this window did not log in with the key"; fi
   ```
   Then test a second new connection. To undo:
   `rm -f /etc/ssh/sshd_config.d/00-key-only.conf; systemctl reload ssh`.
   After that: install the waiting Ubuntu updates (57 on 2026-12-30; may need
   a restart).
5. Optional: automate deploys (deploy key + script).
6. **Zotero file sync on `zo.`** (WebDAV): live since 2026-11-11 — DNS added,
   setup script ran, iPhone **Verify Server** OK. Still to do: set up Zotero
   desktop the same way and let it upload the PDFs (~100 MB), check with
   `ls /opt/zotero-webdav/data/zotero | wc -l; du -sh /opt/zotero-webdav/data`,
   then open a PDF on the phone. Optional after that: purge the old
   zotero.org file storage (ZOTERO-SYNC.md §5). Also run the main-site deploy
   (item 0) so the members menu shows **Library** *(unconfirmed whether done)*.
   Gotcha: the iPhone app's error `Zotero.AFResponseError error 1` meant the
   address was missing `/dav` and the zotero.org email was used as username.
   **Owner has no computer with Zotero desktop** (2026-11-12): PDFs upload
   from the iPhone app instead, so the desktop step doesn't apply.
6b. ~~Zotero in the browser~~ (`zo.…/app/`, `zotero-web-setup.sh`): **not
   needed** — owner only wants Zotero on the phone (2026-11-12). Not run;
   leave it unless asked.
6c. ~~Zotero notes → Obsidian~~ **Done 2026-11-17, working end to end** (ZOTERO-OBSIDIAN.md, added 2026-11-12): item 1 is now done (2026-11-13), so this is unblocked. Needs then a zotero.org key (library + notes
   access, read-only) and the setup line `zotero-obsidian-setup.sh`. Runs
   `/usr/local/bin/zotero-to-obsidian` every 15 min from
   `/etc/cron.d/zotero-to-obsidian`, writes into
   `/opt/obsidian/config/Desktop/Vault/Zotero/` (the only vault, confirmed
   2026-11-17; Obsidian/CouchDB containers are `obsidian-obsidian-1` and
   `couchdb-for-obsidian`). Key in
   `/opt/zotero-obsidian/config.json` (secret, never print). Untested against
   the real zotero.org yet (only a test copy of the API) — check the first run's log.
   **Ran 2026-11-17:** key OK, first run wrote `Zotero/HowtoTakeSmartNotes.md`,
   cron runs every 15 min. The note didn't reach the phone because LiveSync's
   **Sync mode** had become **"On events"** (both devices on LiveSync 1.0.50).
   "On events" never sends files the Zotero program writes on the server, so
   **Sync mode must be "LiveSync" on the website Obsidian and the phone.**
   **2026-12-03:** notes no longer have a `# Title` heading. Obsidian already
   shows the filename, so the heading showed the title twice. Filenames are
   unchanged because the graph uses them. After updating the program, run `--full` once to fix
   the existing notes ("My thoughts" are kept).
   CouchDB log showed only connection checks, no `_changes`/`_bulk_docs`
   (= no real sync). Fixed by setting Sync mode back to LiveSync on both and
   running **Sync now** (the 1.0.x name for "Replicate now"); confirmed
   working by the owner 2026-11-17.
6d. **AI notes → Obsidian** (AI-NOTES.md): built and tested on a test copy
   2026-12-30, **not yet installed**. Branch `ai` of the
   vault repo is ready (rules note + first brief). **Next:** the owner runs the
   setup line in AI-NOTES.md, then checks the `AI` folder shows in Obsidian.
   Personal notes only; work notes are off limits. The scheduled
   task "Weekly personal brief" (claude.ai/code/routines) rewrites
   `AI/Brief.md` every Sunday at 18:40 UK time, first run 2027-01-03. The
   `obsidian-vault` repo is attached to it. Test run 2026-12-30 OK: it opened
   personal folders only and pushed the brief to branch `ai`.
   To check: newest vault
   backup on GitHub is 2026-12-25; fine if no notes changed since, otherwise
   look at `/var/log/obsidian-backup.log`.
   Still to decide with the owner: whether the nightly
   backup should stop sending work notes to GitHub (older copies there would
   need a separate clean-up).
7. Later (owner's choice): rate limit or fail2ban on `zo.…/dav/` against
   password guessing — do it together with item 4.

## Handy read-only checks

```bash
nginx -t; nginx -T 2>/dev/null | grep -E "server_name|location|proxy_pass|root "; ss -ltnp | grep -E ":8787|:3000|:3010|:5984|:5678|:8090"; docker ps; free -h; systemctl status fc-auth --no-pager | head -5; ls -la /var/www/html /var/www/ob /var/www/wf /var/www/zo
```
