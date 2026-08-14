#!/usr/bin/env python3
"""Fetch the external comparison inputs into the ignored private data directory."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path


SOURCES = {
    "tarkov_dev_tasks_ru": "https://json.tarkov.dev/regular/tasks_ru",
    "spt_quests_4_1_2": (
        "https://raw.githubusercontent.com/sp-tarkov/server-csharp/4.1.2/"
        "Libraries/SPTarkov.Server.Assets/SPT_Data/database/templates/quests.json"
    ),
}


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def fetch(url: str) -> tuple[bytes, dict[str, str | None]]:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "raidex-shoreline-audit/1.0"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        raw = response.read()
        headers = {
            "etag": response.headers.get("ETag"),
            "last_modified": response.headers.get("Last-Modified"),
        }
    json.loads(raw)
    return raw, headers


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="data/private/sources")
    parser.add_argument("--legacy-dump", help="optional tracked Raidex GraphQL dump_ru.json")
    args = parser.parse_args()

    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "fetched_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "sources": {},
    }

    for name, url in SOURCES.items():
        raw, headers = fetch(url)
        path = out / f"{name}.json"
        path.write_bytes(raw)
        manifest["sources"][name] = {
            "url": url,
            "sha256": sha256(raw),
            "bytes": len(raw),
            **headers,
        }
        print(f"[source] {name}: {len(raw):,} bytes, sha256={sha256(raw)[:12]}")

    if args.legacy_dump:
        source = Path(args.legacy_dump).resolve()
        raw = source.read_bytes()
        json.loads(raw)
        target = out / "raidex_legacy_dump_ru.json"
        shutil.copyfile(source, target)
        manifest["sources"]["raidex_legacy_dump_ru"] = {
            "provenance": "Raidex tracked GraphQL dump; commit recorded by report builder",
            "sha256": sha256(raw),
            "bytes": len(raw),
        }
        print(f"[source] raidex_legacy_dump_ru: {len(raw):,} bytes, sha256={sha256(raw)[:12]}")

    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
