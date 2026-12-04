#!/bin/sh
# Repository entry point; installed users run ham-lme uninstall.
exec sh "$(dirname "$0")/src/ham_lme/uninstall.sh" "$@"
