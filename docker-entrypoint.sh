#!/bin/sh
set -eu

# A runtime-mounted /app/data directory replaces the directory whose ownership
# was set while the image was built. Prepare it before dropping privileges.
mkdir -p /app/data/avatars /app/data/widget-icons /app/data/crawls
chown -R appuser:appuser /app/data

exec runuser -u appuser -- "$@"
