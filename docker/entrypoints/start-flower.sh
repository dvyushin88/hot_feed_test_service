#!/bin/sh

until cd /app
do
    echo "Waiting for server volume..."
done

celery -A config flower -l INFO --port=5555