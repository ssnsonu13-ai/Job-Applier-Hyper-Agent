#!/bin/sh
cd "$(dirname "$0")" || exit 1
if ! /bin/sh start.sh "$@"; then
    printf '\nCheck docs/INSTALL.md and confirm Python 3.11+ is installed. Press Return to close.\n'
    read -r unused
    exit 1
fi
