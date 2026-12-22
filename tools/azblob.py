"""A small Azure client (standard library only) for the two ends of the cloud render: cloud/render_day.py,
which draws a day in a container, and tools/cloud.py, which fetches it to the Mac. Blobs are read and
written with Entra tokens; the storage account refuses keys. Tokens and secrets are never printed.
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

STORAGE = "https://storage.azure.com"
ARM = "https://management.azure.com"
VERSION = "2023-11-03"


class AzureError(Exception):
    """An answer that will not change by trying again soon. `status` is the HTTP status (0: no answer)."""

    def __init__(self, status, what):
        super().__init__(f"{what}: HTTP {status}" if status else what)
        self.status = status


def _open(req, what, timeout, tries=3):
    """The response's (status, headers, body). Tries again on no answer, 429 and 5xx."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            status, err = e.code, None
            e.close()
            if status == 304:
                return 304, {}, b""
            if status != 429 and status < 500:
                raise AzureError(status, what) from None
        except (urllib.error.URLError, OSError) as e:
            status, err = 0, getattr(e, "reason", e)
        if n + 1 < tries:
            time.sleep(2 ** n)
    raise AzureError(status, what if err is None else f"{what}: {err}")


class Tokens:
    """Bearer tokens by resource, kept until five minutes before they expire. `ask(resource)` returns the
    token endpoint's JSON."""

    def __init__(self, ask):
        self.ask, self.kept = ask, {}

    def __call__(self, resource):
        token, until = self.kept.get(resource, (None, 0))
        if time.time() > until - 300:
            d = self.ask(resource)
            until = float(d["expires_on"]) if "expires_on" in d else time.time() + float(d["expires_in"])
            token = d["access_token"]
            self.kept[resource] = token, until
        return token


def managed_identity():
    """The container's own identity (Container Apps gives the endpoint and its header in the environment)."""
    def ask(resource):
        q = urllib.parse.urlencode({"resource": resource, "api-version": "2019-08-01"})
        req = urllib.request.Request(os.environ["IDENTITY_ENDPOINT"] + "?" + q,
                                     headers={"X-IDENTITY-HEADER": os.environ["IDENTITY_HEADER"]})
        return json.loads(_open(req, "the job's identity", 20)[2])
    return Tokens(ask)


def client_secret(tenant, client, read_secret, login="https://login.microsoftonline.com"):
    """The Mac's own app registration; read_secret() returns its secret when a token is needed."""
    def ask(resource):
        body = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": client,
                                       "client_secret": read_secret(), "scope": resource + "/.default"}).encode()
        return json.loads(_open(urllib.request.Request(f"{login}/{tenant}/oauth2/v2.0/token", data=body), "signing in", 20)[2])
    return Tokens(ask)


class Blobs:
    def __init__(self, url, tokens):
        self.url, self.tokens = url.rstrip("/"), tokens

    def _request(self, method, name, data=None, headers=None):
        h = {"Authorization": "Bearer " + self.tokens(STORAGE), "x-ms-version": VERSION, **(headers or {})}
        return urllib.request.Request(f"{self.url}/{urllib.parse.quote(name)}", data=data, method=method, headers=h)

    def get(self, name, timeout=120):
        """The blob's bytes (name is container/path), or None when there is no such blob."""
        try:
            return _open(self._request("GET", name), "reading " + name, timeout)[2]
        except AzureError as e:
            if e.status == 404:
                return None
            raise

    def put(self, name, data, kind="application/octet-stream", timeout=300):
        _open(self._request("PUT", name, data, {"x-ms-blob-type": "BlockBlob", "Content-Type": kind}), "writing " + name, timeout)

    def get_json(self, name, default=None):
        data = self.get(name)
        return default if data is None else json.loads(data)

    def put_json(self, name, obj):
        self.put(name, (json.dumps(obj, sort_keys=True) + "\n").encode(), "application/json")


def start_job(job_id, tokens, arm=ARM):
    """Start one run of a Container Apps job (job_id: its full resource id)."""
    req = urllib.request.Request(f"{arm}{job_id}/start?api-version=2024-03-01", data=b"", method="POST",
                                 headers={"Authorization": "Bearer " + tokens(ARM), "Content-Type": "application/json"})
    _open(req, "starting the cloud render", 60)
