#!/bin/bash
set -e

# Without this, clients would be emailed links to localhost
: "${PUBLIC_URL:?Set PUBLIC_URL to the address of the frontend}"

# migrate
python src/manage.py migrate

if [ -n "$RUN_TASK" ]; then
    PYTHONPATH=src exec python src/manage.py $RUN_TASK
else
    # Threads keep pages loading while Claude writes. Keep-alive must be longer than
    # the AWS load balancer's 60 seconds, or visitors see random 502 errors.
    PYTHONPATH=src exec gunicorn --timeout 300 --workers 2 --threads 8 --keep-alive 75 \
        koya_proposals.wsgi:application --bind 0.0.0.0:80
fi
