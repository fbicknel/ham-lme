#!/bin/sh
# Remove only ham-lme, never its shared installation infrastructure.
set -eu
clean=no
case "${1:-}" in
    --realclean) clean=yes; shift ;;
    --help|-h) echo "Usage: ham-lme uninstall [--realclean]"; exit 0 ;;
esac
[ "$#" -eq 0 ] || { echo "Usage: ham-lme uninstall [--realclean]" >&2; exit 2; }
[ "$(id -u)" -ne 0 ] || { echo "Run as a regular user, not root." >&2; exit 1; }
: "${HOME:?HOME must be set}"
PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
export PATH
data="${XDG_DATA_HOME:-$HOME/.local/share}/ham-lme"
config="${XDG_CONFIG_HOME:-$HOME/.config}/ham-lme"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/ham-lme"
printf 'Uninstall ham-lme? [y/N] '
if ! read -r answer </dev/tty || { [ "$answer" != y ] && [ "$answer" != Y ]; }; then
    echo "Cancelled."
    exit 1
fi
printf 'Really uninstall ham-lme? [y/N] '
if ! read -r answer </dev/tty || { [ "$answer" != y ] && [ "$answer" != Y ]; }; then
    echo "Cancelled."
    exit 1
fi
if [ "$clean" = yes ]; then
    for dir in "$data" "$config" "$cache"; do
        case "$dir" in
            /*/ham-lme) ;;
            *) echo "Unsafe application path: $dir" >&2; exit 1 ;;
        esac
        case "$dir/" in
            */../*|*/./*) echo "Unsafe application path: $dir" >&2; exit 1 ;;
        esac
    done
    printf 'Permanently remove ham-lme and these directories?\n%s\n%s\n%s\nType DELETE to confirm: ' "$data" "$config" "$cache"
    if ! read -r answer </dev/tty || [ "$answer" != DELETE ]; then
        echo "Cancelled."
        exit 1
    fi
fi
if command -v pipx >/dev/null 2>&1; then
    pipx_home=$(pipx environment --value PIPX_HOME)
    if [ -d "$pipx_home/venvs/ham-lme" ]; then
        pipx uninstall ham-lme
    fi
fi
if command -v uv >/dev/null 2>&1; then
    uv_home=$(uv tool dir)
    if [ -d "$uv_home/ham-lme" ]; then
        uv tool uninstall ham-lme
    fi
fi
if command -v ham-lme >/dev/null 2>&1; then
    echo "ham-lme remains on PATH; remove the unmanaged installation separately." >&2
    exit 1
fi
if [ "$clean" = yes ]; then
    rm -rf -- "$data" "$config" "$cache"
    echo "Application data, configuration and cache removed."
else
    echo "Application data, configuration and cache preserved."
fi
echo "Shared tools and Python preserved."
echo "To reinstall ham-lme, run:"
echo "curl --proto '=https' --proto-redir '=https' -fsSL https://raw.githubusercontent.com/fbicknel/ham-lme/main/install.sh | sh"
echo "Then open a new terminal if needed and run: ham-lme"
if [ "$clean" = yes ]; then
    echo "Deleted learner history cannot be restored by reinstalling."
fi
