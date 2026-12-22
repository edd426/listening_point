#!/bin/bash
# Put The Listening Point's cloud render in Azure, or update it. Run on the Mac, signed in with `az login`.
#   bash cloud/deploy.sh               everything, with the image of the commit checked out here
#   IMAGE=ghcr.io/... bash cloud/deploy.sh
#   WHATIF=1 bash cloud/deploy.sh      only say what would change
# It makes one app registration for this Mac (its secret goes straight to the login Keychain) and writes
# cloud.json, which tools/nightly.py reads. Neither the secret nor your address is printed or kept in git.
set -euo pipefail
cd "$(dirname "$0")/.."
GROUP=rg-listening-point-prod
LOCATION=swedencentral
APP="Listening Point Mac"
SERVICE=listening-point-azure
APPDIR="$HOME/Library/Application Support/The Listening Point"
IMAGE=${IMAGE:-ghcr.io/edd426/listening_point:$(git rev-parse HEAD)}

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
  -p image="$IMAGE" macPrincipalId="$principal" \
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

out() { az deployment group show -g "$GROUP" -n listening-point --query "properties.outputs.$1.value" -o tsv; }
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
