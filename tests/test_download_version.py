"""GET /download?version: a fingerprint that changes exactly when something a sync downloads changes."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import emergency
import main
from tests.test_emergency import CONTACTS, PERSONS

AUTH = ("admin", "test-password")
UPLOADS = Path(os.environ["UPLOAD_DIR"])


@pytest.fixture
def client():
    for path in [UPLOADS / "Persons.csv", UPLOADS / emergency.FILENAME, *UPLOADS.glob("*.json")]:
        path.unlink(missing_ok=True)
    with TestClient(main.app) as c:
        yield c


def version(client) -> str:
    r = client.get("/download?version", auth=AUTH)
    assert r.status_code == 200
    assert "no-store" in r.headers["cache-control"]
    return r.json()["version"]


def tag(client, name: str, body: dict):
    r = client.post("/upload/tags", auth=AUTH,
                    files=[("files", (name, json.dumps(body).encode(), "application/json"))])
    assert r.status_code == 200, r.text


def test_needs_credentials(client):
    assert client.get("/download?version").status_code == 401
    assert client.get("/download?version", auth=("admin", "wrong")).status_code == 401


def test_changes_exactly_when_downloads_change(client):
    seen = [version(client)]                                     # nothing uploaded yet

    def changed():
        v = version(client)
        assert v not in seen
        assert version(client) == v                              # stable between requests
        seen.append(v)

    client.post("/upload", auth=AUTH, files={"file": ("Persons.csv", PERSONS, "text/csv")})
    changed()
    client.post("/upload", auth=AUTH, files={"file": ("Persons.csv", PERSONS, "text/csv")})
    assert version(client) == seen[-1]                           # same file again: unchanged

    client.post("/upload?emergency_contacts", auth=AUTH,
                files={"file": ("Emergency-Contacts.csv", CONTACTS, "text/csv")})
    changed()

    tag(client, "tag_a.json", {"name": "A", "persons": [1]})
    changed()
    tag(client, "tag_a.json", {"name": "A", "persons": [1, 2]})  # edited
    changed()
    tag(client, "tag_b.json", {"name": "B", "persons": []})
    changed()
    assert client.delete("/upload/tags/tag_b.json", auth=AUTH).status_code == 200
    assert version(client) == seen[-2]                           # back to the earlier set

    assert client.delete("/upload/emergency_contacts", auth=AUTH).status_code == 200
    changed()
    assert client.delete("/upload/persons", auth=AUTH).status_code == 200
    changed()
