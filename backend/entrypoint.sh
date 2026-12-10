#!/bin/sh
# Start the service. A host mounts the data disk as root, so take it over, hand
# it to the app user, and then drop privileges before the server starts.
set -e

if [ "$(id -u)" = "0" ]; then
    mkdir -p /data/uploads /data/schemes /data/applications /data/accounts
    chown -R ocr:ocr /data
    exec setpriv --reuid=ocr --regid=ocr --clear-groups "$@"
fi

exec "$@"
