#!/usr/bin/env bash
set -e

flask db upgrade

celery -A make_celery worker -B --loglevel=info \
  --without-gossip --without-mingle --without-heartbeat \
  --schedule /tmp/celerybeat-schedule &

gunicorn -w 1 --threads 100 -b 0.0.0.0:"$PORT" "app:create_app()" &

wait -n
exit $?