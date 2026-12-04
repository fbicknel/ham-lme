#!/bin/sh
# Install the latest published stable ham-lme release as the current user.
set -eu
repo=fbicknel/ham-lme
app=ham-lme
python=${PYTHON:-}
backend=uv
setup=yes
local_wheel=
while [ "$#" -gt 0 ]; do
case "${1:-}" in
    --no-setup) setup=no; shift ;;
    --local-wheel) [ "$#" -ge 2 ] && [ -z "$local_wheel" ] || exit 2
        local_wheel=$2; [ -n "$local_wheel" ] || exit 2; shift 2 ;;
    *) echo "Usage: install.sh [--no-setup] [--local-wheel PATH]" >&2; exit 2 ;;
esac
done
if [ -n "$local_wheel" ]; then
    [ -f "$local_wheel" ] || { echo "Local wheel not found" >&2; exit 1; }
    echo "Using explicitly supplied local wheel; verify its signed distribution first."
fi
[ "$(id -u)" -ne 0 ] || { echo "Run as a regular user, not root." >&2; exit 1; }
for cmd in curl; do
    command -v "$cmd" >/dev/null 2>&1 || { echo "Missing prerequisite: $cmd" >&2; exit 1; }
done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Prefer an existing pipx installation of this application, not merely pipx
# being installed. Refuse ambiguous ownership instead of replacing a tool.
if command -v pipx >/dev/null 2>&1; then
    pipx_home=$(pipx environment --value PIPX_HOME)
    if [ -d "$pipx_home/venvs/$app" ]; then
        backend=pipx
        if [ -z "$python" ]; then
            python="$pipx_home/venvs/$app/bin/python"
        fi
    fi
fi
if [ "$backend" = uv ]; then
    if ! command -v uv >/dev/null 2>&1; then
        if [ -x "${XDG_BIN_HOME:-$HOME/.local/bin}/uv" ]; then
            PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
            export PATH
        else
            echo "Installing uv for the current user..."
            curl --proto '=https' --proto-redir '=https' -fsSL https://astral.sh/uv/install.sh -o "$tmp/uv-install.sh"
            UV_INSTALL_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}" UV_NO_MODIFY_PATH=1 sh "$tmp/uv-install.sh"
            PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$PATH"
            export PATH
        fi
    fi
    if [ -z "$python" ]; then
        echo "Acquiring Python 3.13..."
        uv python install 3.13
        python=$(uv python find --managed-python 3.13)
    fi
fi
"$python" -c 'import sys; assert sys.version_info >= (3,13), "Python 3.13 or newer required"'
"$python" -c 'import tkinter, curses' || {
    echo "Python lacks Tkinter or curses. Install a compatible interpreter and rerun with PYTHON=/path/to/python." >&2
    exit 1
}
if [ -n "$local_wheel" ]; then
    wheel=${local_wheel##*/}
    "$python" -c 'import re,sys; sys.exit(not bool(re.fullmatch(r"ham_lme-[0-9]+\.[0-9]+\.[0-9]+-py3-none-any\.whl",sys.argv[1])))' "$wheel"
    cp -- "$local_wheel" "$tmp/$wheel"
else
curl --proto '=https' --proto-redir '=https' -fsSL "https://api.github.com/repos/$repo/releases/latest" -o "$tmp/release.json"
"$python" - "$tmp/release.json" "$repo" > "$tmp/assets" <<'PY'
import json, sys, re
from urllib.parse import urlsplit
with open(sys.argv[1]) as f:
    release = json.load(f)
tag = release["tag_name"]
if release["draft"] or release["prerelease"] or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
    raise SystemExit("No supported stable release")
wheel = "ham_lme-" + tag[1:] + "-py3-none-any.whl"
for name in (wheel, "SHA256SUMS"):
    matches = [a for a in release["assets"] if a["name"] == name]
    if len(matches) != 1:
        raise SystemExit("Missing release asset: " + name)
    url = matches[0]["browser_download_url"]
    expected = f"https://github.com/{sys.argv[2]}/releases/download/{tag}/{name}"
    if url != expected:
        raise SystemExit("Unexpected release asset URL")
    print(url)
PY
wheel_url=$(sed -n '1p' "$tmp/assets")
sum_url=$(sed -n '2p' "$tmp/assets")
wheel=${wheel_url##*/}
curl --proto '=https' --proto-redir '=https' -fsSL "$wheel_url" -o "$tmp/$wheel"
curl --proto '=https' --proto-redir '=https' -fsSL "$sum_url" -o "$tmp/SHA256SUMS"
"$python" - "$tmp" "$wheel" <<'PY'
import hashlib, pathlib, re, sys
root, name = pathlib.Path(sys.argv[1]), sys.argv[2]
matches = [line.split()[0] for line in (root / "SHA256SUMS").read_text().splitlines()
           if re.fullmatch(r"[0-9a-fA-F]{64} [ *]" + re.escape(name), line)]
if len(matches) != 1 or hashlib.sha256((root / name).read_bytes()).hexdigest() != matches[0].lower():
    raise SystemExit("Wheel checksum verification failed")
print("Wheel checksum verified.")
PY
fi
if [ "$backend" = pipx ]; then
    # Do not pass the environment's own interpreter to a force reinstall.
    if [ -z "${PYTHON:-}" ]; then
        python=$("$python" -c 'import sys; print(sys._base_executable)')
    fi
    pipx install --force --python "$python" "$tmp/$wheel"
    pipx ensurepath
    bin_dir=$(pipx environment --value PIPX_BIN_DIR)
else
    uv tool install --force --python "$python" "$tmp/$wheel"
    uv tool update-shell
    bin_dir=$(uv tool dir --bin)
fi
if [ "$setup" = yes ]; then
    if [ -r /dev/tty ] && ( : </dev/tty ) 2>/dev/null; then
        "$bin_dir/$app" setup </dev/tty
    else
        echo "Run $app setup in an interactive terminal."
    fi
fi
echo "Installation complete."
echo "If ham-lme is not found in your current shell, open a new login session or run:"
# Quote the actual backend directory for POSIX shells, including spaces.
quoted_dir=$(printf '%s' "$bin_dir" | sed "s/'/'\\\\''/g")
printf "  export PATH='%s':\"\$PATH\"\n" "$quoted_dir"
