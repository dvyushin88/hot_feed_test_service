#!/bin/sh

until cd /app
do
    echo "Waiting for server volume..."
done

celery -A config worker -l INFO -c 3