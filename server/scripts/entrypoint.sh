#!/bin/bash
set -e

# Without this, clients would be emailed links to localhost.
: "${PUBLIC_URL:?Set PUBLIC_URL to the full https:// address of the site}"

python src/manage.py migrate --no-input

# Run one command instead of the site, for example RUN_TASK=seed_demo
if [ -n "$RUN_TASK" ]; then
    exec python src/manage.py $RUN_TASK
fi

# Threads let pages load while a drafting job waits for Claude.
# There is no access log, because addresses contain private client links.
# Connections stay open longer than an AWS load balancer keeps them (60 seconds),
# otherwise it reuses closed ones and visitors see random 502 errors.
exec gunicorn koya_proposals.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 2 \
    --threads 8 \
    --timeout 120 \
    --keep-alive 75 \
    --no-control-socket \
    --worker-tmp-dir /dev/shm
