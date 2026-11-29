#!/bin/sh
# Install the latest published stable ham-lme release as the current user.
set -eu
repo=fbicknel/ham-lme
app=ham-lme
python=${PYTHON:-python3}
setup=yes
case "${1:-}" in
    --no-setup) setup=no; shift ;;
esac
[ "$#" -eq 0 ] || { echo "Usage: install.sh [--no-setup]" >&2; exit 2; }
[ "$(id -u)" -ne 0 ] || { echo "Run as a regular user, not root." >&2; exit 1; }
for cmd in curl pipx sha256sum "$python"; do
    command -v "$cmd" >/dev/null 2>&1 || { echo "Missing prerequisite: $cmd" >&2; exit 1; }
done
"$python" -c 'import sys; assert sys.version_info >= (3,13), "Python 3.13 or newer required"'
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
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
pipx install --force --python "$python" "$tmp/$wheel"
pipx ensurepath
bin_dir=$(pipx environment --value PIPX_BIN_DIR)
if [ "$setup" = yes ]; then
    if [ -r /dev/tty ] && ( : </dev/tty ) 2>/dev/null; then
        "$bin_dir/$app" setup </dev/tty
    else
        echo "Run $app setup in an interactive terminal."
    fi
fi
echo "Installation complete. Open a new terminal if necessary."
