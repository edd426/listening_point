#!/bin/bash
# Put The Listening Point's cloud render in Azure, or update it. Run on the Mac, signed in with `az login`.
#   bash cloud/deploy.sh               everything
#   bash cloud/deploy.sh --code        only the program (after changing the renderer)
#   WHATIF=1 bash cloud/deploy.sh      only say what would change
# It makes one app registration for this Mac (its secret goes straight to the login Keychain) and writes
# cloud.json, which tools/nightly.py reads. Neither the secret nor your address is printed or kept in git.
set -euo pipefail
cd "$(dirname "$0")/.."
GROUP=rg-listening-point
LOCATION=${LOCATION:-northeurope}     # Sweden Central had no room for a new environment on 2026-12-22
APP="Listening Point Mac"
SERVICE=listening-point-azure
APPDIR="$HOME/Library/Application Support/The Listening Point"
out() { az deployment group show -g "$GROUP" -n listening-point --query "properties.outputs.$1.value" -o tsv; }

send_code() {
  # the renderer, the job, and the pinned libraries built for the container's Linux
  local b; b=$(mktemp -d)
  mkdir -p "$b/tools" "$b/cloud"
  rsync -a --exclude __pycache__ --exclude tests renderers shorekit "$b/"
  cp tools/azblob.py tools/shore_sync.py tools/listener.py "$b/tools/"
  cp cloud/render_day.py "$b/cloud/"
  python3 -m pip --version >/dev/null 2>&1 && pip="python3 -m pip" || pip="./venv/bin/python -m pip"
  $pip install -q --no-compile --target "$b/site" --python-version 3.9 --implementation cp --only-binary=:all: \
    --platform manylinux2014_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux_2_28_x86_64 -r requirements.txt
  find "$b/site" -type d -name tests -prune -exec rm -rf {} +
  COPYFILE_DISABLE=1 tar -czf "$b.tar.gz" -C "$b" renderers shorekit tools cloud site
  az storage blob upload --auth-mode login --account-name "$(out account)" -c app -n app.tar.gz -f "$b.tar.gz" --overwrite --no-progress -o none || { rm -rf "$b" "$b.tar.gz"; return 1; }
  echo "sent the program: $(du -h "$b.tar.gz" | cut -f1 | tr -d ' '), commit $(git describe --always --dirty)"
  rm -rf "$b" "$b.tar.gz"
}
if [ "${1:-}" = "--code" ]; then send_code; exit 0; fi

client=$(az ad app list --display-name "$APP" --query "[0].appId" -o tsv)
if [ -z "$client" ]; then
  client=$(az ad app create --display-name "$APP" --sign-in-audience AzureADMyOrg --query appId -o tsv)
  echo "made the app registration $APP"
fi
principal=$(az ad sp list --filter "appId eq '$client'" --query "[0].id" -o tsv)
[ -n "$principal" ] || principal=$(az ad sp create --id "$client" --query id -o tsv)

az group create -n "$GROUP" -l "$LOCATION" -o none
verb=create
[ -z "${WHATIF:-}" ] || verb=what-if
az deployment group "$verb" -g "$GROUP" -n listening-point -f cloud/main.bicep \
  -p macPrincipalId="$principal" \
     ownerObjectId="$(az ad signed-in-user show --query id -o tsv)" alertEmail="$(az account show --query user.name -o tsv)" \
  $([ "$verb" = create ] && echo "-o none")
[ "$verb" = create ] || exit 0

if ! security find-generic-password -s "$SERVICE" -a "$client" >/dev/null 2>&1; then
  # through stdin, so the secret is never an argument, a file or a line of output
  az ad app credential reset --id "$client" --display-name "$(hostname -s)" --years 1 --query password -o tsv 2>/dev/null \
    | python3 -c '
import subprocess, sys
s, a = sys.argv[1:]
k = sys.stdin.read().strip()
assert k and "\"" not in k and "\\" not in k, "no usable secret came back"
r = subprocess.run(["security", "-i"], input=f"add-generic-password -U -s {s} -a {a} -T /usr/bin/security -w \"{k}\"\n", text=True, capture_output=True)
sys.exit(r.returncode)' "$SERVICE" "$client"
  echo "the Mac's key is in the Keychain ($SERVICE); it lasts a year"
fi

BLOBS=$(out blobUrl) JOB=$(out jobId) TENANT=$(az account show --query tenantId -o tsv) CLIENT=$client python3 - "$APPDIR/cloud.json" <<'PY'
import json, os, sys
path = sys.argv[1]
old = json.load(open(path)) if os.path.exists(path) else {}
new = {"blobs": os.environ["BLOBS"], "job": os.environ["JOB"], "tenant": os.environ["TENANT"], "client": os.environ["CLIENT"],
       "mode": old.get("mode", "beside")}
with open(path, "w") as f:
    json.dump(new, f, indent=1)
print("cloud.json written; mode", new["mode"])
PY
for try in 1 2 3 4 5 6; do      # a role just given takes a minute or two to count
  if send_code; then exit 0; fi
  sleep 20
done
echo "the program was not sent; run: bash cloud/deploy.sh --code" >&2
exit 1
