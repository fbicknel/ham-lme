#!/usr/bin/env bash
# Source this script in a dedicated acceptance-test terminal.
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
    echo "Usage: source scripts/acceptance-setup.sh [existing-test-directory]" >&2
    exit 2
fi

_ham_acceptance_setup() {
    local root
    if (( $# > 1 )); then
        echo "Expected at most one existing test directory" >&2
        return 2
    fi
    if (( $# == 1 )); then
        root=$(cd -- "$1" && pwd -P) || return
        if [[ "$root" != /tmp/ham-lme-acceptance.* || ! -d "$root/pipx" || ! -d "$root/data" ]]; then
            echo "Not an existing isolated acceptance directory" >&2
            return 2
        fi
    else
        root=$(mktemp -d /tmp/ham-lme-acceptance.XXXXXX) || return
    fi
    export TESTROOT="$root"
    export XDG_DATA_HOME="$root/data"
    export XDG_CONFIG_HOME="$root/config"
    export XDG_CACHE_HOME="$root/cache"
    export PIPX_HOME="$root/pipx"
    export PIPX_BIN_DIR="$root/bin"
    export PATH="$PIPX_BIN_DIR:$PATH"
    hash -r
    cd -- "$root" || return
    printf 'Acceptance environment: %s\n' "$TESTROOT"
    printf 'Install the desired wheel with pipx install --python /path/to/python /path/to/wheel\n'
}
_ham_acceptance_setup "$@"
