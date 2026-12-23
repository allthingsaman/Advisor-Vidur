#!/usr/bin/env bash
# Send Vidur's code to the server. Tests first; then the plugin (with Vidur's code and the Vidur tab inside it), the
# timed-job scripts, the cards (voice and profile), the work log and the persona. The rest of Vidur's data on the server (~/.hermes/vidur/)
# is never touched.
#
#   scripts/deploy.sh            send, then check the code loads on the server
#   scripts/deploy.sh --restart  also restart Hermes' chat link (it waits for a reply in progress)
#                                (done by itself when the database layout changes: see step 5)
#   scripts/deploy.sh --persona  also replace a persona that was changed on the Vidur tab (it is kept as a backup)
set -euo pipefail

RESTART=0; PERSONA=0
for arg in "$@"; do
  case "$arg" in
    --restart) RESTART=1 ;;
    --persona) PERSONA=1 ;;
    *) echo "Unknown option: $arg (use --restart, --persona)"; exit 2 ;;
  esac
done

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOST="${VIDUR_HOST:-vidur}"
cd "$REPO"

echo "1. Tests"
python3 -m unittest -q 2>&1 | tail -1

# The chat link loads Vidur's code once, when it starts. When this code brings a new database layout, the first timed
# job upgrades the database and the chat link's old code then refuses it ("from a newer Vidur") until it restarts
# (6 Dec 2026). So the layout the chat link last started with (kept in ~/.hermes/vidur/chat-layout at each restart
# from here; before the first, the layout of the code on the server now) is compared with this code's.
LAYOUT_NEW="$(python3 -c 'from vidur import db; print(len(db.MIGRATIONS))')"
LAYOUT_OLD="$(ssh "$HOST" 'cat .hermes/vidur/chat-layout 2>/dev/null || /usr/bin/python3 -c "
import os, sys
sys.path.insert(0, os.path.expanduser(\"~/.hermes/plugins/vidur\"))
from vidur import db; print(len(db.MIGRATIONS))
" 2>/dev/null' || true)"

echo "2. Sending to $HOST"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/vidur"
cp plugin/plugin.yaml plugin/__init__.py "$STAGE/vidur/"
rsync -a --exclude __pycache__ vidur/ "$STAGE/vidur/vidur/"
rsync -a --exclude __pycache__ plugin/dashboard/ "$STAGE/vidur/dashboard/"
CHANGED="$(rsync -a --delete --itemize-changes "$STAGE/vidur/" "$HOST:.hermes/plugins/vidur/" | grep -v '^\.' || true)"
rsync -a --exclude __pycache__ scripts/server/ "$HOST:.hermes/scripts/"
# The cards: the on-camera voice card goes into every script pack made on the server ("G12 liya"); the LinkedIn voice
# card and the profile card into every LinkedIn draft. The laptop's copies are the ones Claude Code keeps up to date,
# so they are sent each time, locked. The career card and the resume (1.5.0) go to the jobs watch: the card to the AI
# that writes application notes, the resume only as the e-mail's attachment (a link to it in private/cards is followed).
# The Instagram style card (1.9.0: his rules for the posts, in his words) goes to the writer of every Instagram post,
# and so does the playbook (1.10.0: what makes a news post grow, from the research; it was left out of this list until
# 1.11.0, so it reached the server only on 7 Dec 2026 ~3:20 PM) and the meme card (1.11.0: Indian memes and trends).
# The meme writer's data (1.12.0): the template shelf's seed and the dated calendar of festivals and fan days; since
# 1.14.0 also the template library's checked cards (meme-library.jsonl, written by `memes library export`); since
# 12 Dec 2026 the Reel sounds card (reel-sounds.md: the kind of sound Indian meme Reels put under each vibe).
# The project cards (1.23.0): what each of his projects has, needs and can't use, read by the repo watch's judge.
# The work log goes too when there is one (scripts/worklog.sh sends it daily). Nothing else of the data folder is touched.
ssh "$HOST" 'mkdir -p .hermes/vidur/cards/projects && chmod 700 .hermes/vidur/cards .hermes/vidur/cards/projects .hermes/vidur/out 2>/dev/null; true'
for card in voice-on-camera.md linkedin-voice.md profile.md job-profile.md instagram-style.md \
            instagram-playbook.md instagram-memes.md meme-examples.md meme-templates.yaml india-calendar.yaml \
            meme-library.jsonl reel-sounds.md resume.pdf \
            projects/{clipkaro,postkaro,editkaro,designkaro,vidur,tulika,machines}.md; do
  if [ -f "private/cards/$card" ]; then
    rsync -aL --chmod=F600 "private/cards/$card" "$HOST:.hermes/vidur/cards/$card"
  fi
done
if [ -f private/worklog.md ]; then
  rsync -a --chmod=F600 private/worklog.md "$HOST:.hermes/vidur/worklog.md"
fi

# The persona (SOUL.md) is the block in section 9 of private/persona.md (your own, never in git) or, when there is no
# such file, of docs/persona.md (the example). When it differs from the server's, the old one is
# kept as SOUL.md.before-<date-time>, the new one goes in, and every running chat is told to rebuild its prompt on its
# next message: Hermes keeps the persona a chat started with, so without this he would have to send /new.
# A persona saved on the Vidur tab leaves the mark ~/.hermes/vidur/persona-from-tab: then it is not replaced (only with
# --persona), so a change made on the page is never lost. Bring it into that file to make it the one deployed.
SOUL="$STAGE/SOUL.md"
PERSONA_DOC=docs/persona.md
[ -f private/persona.md ] && PERSONA_DOC=private/persona.md
awk '/^## 9\. The persona file/{f=1;next} f&&/^```markdown/{g=1;next} g&&/^```$/{exit} g' "$PERSONA_DOC" > "$SOUL"
if [ -s "$SOUL" ] && ! ssh "$HOST" 'cat .hermes/SOUL.md' | cmp -s - "$SOUL"; then
  if ssh "$HOST" 'test -f .hermes/vidur/persona-from-tab' && [ "$PERSONA" = 0 ]; then
    echo "   persona NOT replaced: it was changed on the Vidur tab. Copy it into $PERSONA_DOC section 9,"
    echo "   or run scripts/deploy.sh --persona to replace it (the tab's version is then kept as a backup)."
  else
    ssh "$HOST" 'cp -p .hermes/SOUL.md ".hermes/SOUL.md.before-$(date +%Y%m%d-%H%M)"; rm -f .hermes/vidur/persona-from-tab'
    rsync -a --chmod=F600 "$SOUL" "$HOST:.hermes/SOUL.md"
    ssh "$HOST" 'export PATH=$HOME/.local/bin:$PATH; hermes sessions refresh-prompts' | head -1
    echo "   persona updated: every chat picks it up with its next message"
  fi
fi

# Hermes' Tool Search stays off (1.16.2): with it on, the chat said "I don't have that tool" instead of searching for
# Vidur's tools. Checked every time, so an update of Hermes can't turn it back on unseen.
"$REPO/scripts/hermes-tools.sh" | sed 's/^/   /'

echo "3. Check on the server"
ssh "$HOST" '/usr/bin/python3 -c "
import os, sys
sys.path.insert(0, os.path.expanduser(\"~/.hermes/plugins/vidur\"))
import vidur, vidur.report, vidur.publish.drafts, vidur.publish.writer, vidur.publish.linkedin, vidur.scout.watches, vidur.tab, vidur.buttons
from vidur import paths, settings
home = paths.home()
s = settings.load(home / paths.SETTINGS_FILE) if (home / paths.SETTINGS_FILE).exists() else None
print(\"   Vidur\", vidur.__version__, \"loads; data folder\", home, \"settings\", \"fine\" if s else \"missing\")
"'

# Hermes skips a plugin command that has the name of one of its own (it did so with /goal, /review and /image), so
# every Vidur command is checked against Hermes' list on the server.
ssh "$HOST" '/usr/bin/python3 - <<"EOF"
import pathlib, re
text = (pathlib.Path.home() / ".hermes/hermes-agent/hermes_cli/commands.py").read_text()
own = set()
for chunk in text.split("CommandDef(")[1:]:
    first = re.match(r"\s*.([\w-]+).", chunk)
    if first:
        own.add(first.group(1))
    a = re.search(r"aliases=\(([^)]*)\)", chunk.split("CommandDef(")[0])
    own.update(re.findall(r"[\w-]+", a.group(1)) if a else [])
plugin = (pathlib.Path.home() / ".hermes/plugins/vidur/__init__.py").read_text()
ours = re.findall(r"^\s*\(.([\w-]+)., (?:cmd_|_scout_list\()", plugin, re.M)
clash = sorted(set(ours) & own)
print("   Vidur commands:", len(ours), "; clash with Hermes:", ", ".join(clash) if clash else "none (" + str(len(own)) + " Hermes names)")
EOF'

# The configuration page loads the Vidur tab's API (and Vidur's code under it) once, when it starts: when the code
# changed, it is restarted. That page is separate from the chat link, so Telegram is not touched by this.
if [ -n "$CHANGED" ]; then
  echo "4. Restarting the configuration page (the Vidur tab's code changed)"
  ssh "$HOST" 'systemctl --user restart hermes-dashboard && sleep 4 && systemctl --user is-active hermes-dashboard' | sed 's/^/   /'
fi

if [ "$RESTART" = 0 ] && [ "$LAYOUT_OLD" != "$LAYOUT_NEW" ]; then
  echo "   the database layout changes (${LAYOUT_OLD:-none} -> $LAYOUT_NEW): the chat link must load the new code"
  RESTART=1
fi
if [ "$RESTART" = 1 ]; then
  echo "5. Restarting the chat link"
  ssh "$HOST" 'export PATH=$HOME/.local/bin:$PATH; hermes gateway restart' | tail -2
  ssh "$HOST" "echo $LAYOUT_NEW > .hermes/vidur/chat-layout"
fi
echo "Done."
