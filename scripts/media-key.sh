#!/usr/bin/env bash
# The deploy key for the picture repo (instagram.media.repo, vidur/publish/media.py), made on the server once. It can
# write to that one repo and nothing else. Paste the line it prints into the repo's Settings → Deploy keys → Add deploy
# key, and tick "Allow write access". The private half never leaves the server.
#
#   scripts/media-key.sh            make the key if needed and print its public half
#   VIDUR_HOST=myserver scripts/media-key.sh
set -euo pipefail
HOST="${VIDUR_HOST:-vidur}"
ssh "$HOST" 'mkdir -p ~/.ssh && chmod 700 ~/.ssh
test -f ~/.ssh/vidur_media || ssh-keygen -q -t ed25519 -N "" -C "vidur-media deploy key" -f ~/.ssh/vidur_media
echo "Paste this as a deploy key (with write access) in the picture repo:"
cat ~/.ssh/vidur_media.pub'
