# What the container runs first (main.bicep puts this text on its command line): fetch the program that
# cloud/deploy.sh put in storage, app/app.tar.gz, and become it. Standard library only.
import io, json, os, sys, tarfile, time, urllib.parse, urllib.request
t0 = time.time()
q = urllib.parse.urlencode({"resource": "https://storage.azure.com", "api-version": "2019-08-01"})
r = urllib.request.Request(os.environ["IDENTITY_ENDPOINT"] + "?" + q, headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]})
token = json.load(urllib.request.urlopen(r, timeout=30))["access_token"]
r = urllib.request.Request(os.environ["BLOBS"].rstrip("/") + "/app/app.tar.gz", headers={"Authorization": "Bearer " + token, "x-ms-version": "2023-11-03"})
tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(r, timeout=120).read())).extractall("/tmp/app")
os.environ.update(PYTHONPATH="/tmp/app/site", OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", PYTHONUNBUFFERED="1", STARTED=str(t0))
os.execv(sys.executable, [sys.executable, "/tmp/app/cloud/render_day.py"])
