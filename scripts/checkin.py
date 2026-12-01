#!/usr/bin/env python3
"""Send one Blue Track check-in to the dedicated publisher over HTTPS."""
import argparse
import getpass
import http.client
import io
import json
import os
import re
import sys
import tarfile
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HOST = "blue.xikaka.ai"
API_PATH = "/api/checkin"
KEY_FILE = Path.home() / ".config/blue-track/api_key"
CHALLENGE_START = date(2025, 11, 1)
BEIJING = timezone(timedelta(hours=8))


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("login", help="verify and save the API key from stdin or a hidden prompt")
    commands.add_parser("status")
    commands.add_parser("day").add_argument("day")
    commands.add_parser("lookup", help="list archived runs for a date visible on a check-in").add_argument(
        "date", metavar="YYYY-MM-DD|MM-DD", help="training date, with the year omitted if it is not visible")
    commands.add_parser("pending-fit").add_argument("--limit", type=int, default=50)
    update = commands.add_parser("apply")
    update.add_argument("--day", help="training day in Asia/Shanghai, YYYY-MM-DD")
    update.add_argument("--run", help="attach to this known COROS activity ID")
    update.add_argument("--set-main", help="use this COROS ID as the main run of the given day")
    update.add_argument("--records", type=Path, action="append", default=[], help="COROS list response text")
    update.add_argument("--details", type=Path, action="append", default=[], help="COROS details JSONL")
    update.add_argument("--fit", nargs=2, metavar=("ACTIVITY_ID", "FILE"), action="append", default=[])
    update.add_argument("--media", nargs=3, metavar=("photo|video", "FILE", "ALT"), action="append", default=[],
                        help="publish an original photo or video; workout screenshots only identify the run")
    update.add_argument("--remove-media", action="append", default=[], metavar="DIGEST",
                        help="unlink this media from the given day; originals stay archived")
    update.add_argument("--note")
    update.add_argument("--weather")
    update.add_argument("--check", action="store_true", help="validate without publishing")
    return cli


def post(key, data, mime, length):
    connection = http.client.HTTPSConnection(HOST, timeout=900)
    try:
        connection.request("POST", API_PATH, body=data, headers={
            "Authorization": "Bearer " + key, "Content-Type": mime, "Content-Length": str(length),
        })
        response = connection.getresponse()
        body = response.read()
        if response.status != 200:
            try:
                message = json.loads(body)["error"]
            except (ValueError, KeyError, TypeError):
                message = response.reason
            raise ValueError(f"HTTP {response.status}: {message}")
        return json.loads(body)
    finally:
        connection.close()


def post_json(key, manifest):
    body = json.dumps(manifest, ensure_ascii=False).encode()
    return post(key, body, "application/json", len(body))


def training_dates(label, today):
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", label):
        day = date.fromisoformat(label)
        if not CHALLENGE_START <= day <= today:
            raise ValueError("Date is outside the challenge period")
        return [day]
    if not re.fullmatch(r"[0-9]{2}-[0-9]{2}", label):
        raise ValueError("Use YYYY-MM-DD or MM-DD for the training date")
    # Validate the month and day with a leap year before checking possible years.
    month_day = date.fromisoformat("2000-" + label)
    days = []
    for year in range(CHALLENGE_START.year, today.year + 1):
        try:
            day = month_day.replace(year=year)
        except ValueError:
            continue
        if CHALLENGE_START <= day <= today:
            days.append(day)
    return days


def lookup(key, label):
    days = []
    for day in training_dates(label, datetime.now(BEIJING).date()):
        result = post_json(key, {"action": "day", "day": day.isoformat()})
        runs = [
            {"id": row["id"], "startedAt": datetime.fromtimestamp(row["start"], BEIJING).isoformat(),
             "distanceKm": row["meters"] / 1000, "main": row["main"]}
            for row in result["activities"]
        ]
        days.append({"day": day.isoformat(), "activities": runs})
    return {"days": days}


def login():
    key = (getpass.getpass("Blue Track API Key: ") if sys.stdin.isatty() else sys.stdin.readline()).strip()
    result = post_json(key, {"action": "status"})
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=KEY_FILE.parent, mode="w", delete=False) as temp:
        temp.write(key + "\n")
    os.replace(temp.name, KEY_FILE)
    return result


def send(args):
    if args.action == "login":
        return login()
    key = os.environ.get("BLUE_TRACK_API_KEY") or (KEY_FILE.read_text().strip() if KEY_FILE.is_file() else None)
    if not key:
        raise ValueError("Run checkin.py login with the API key first")
    if args.action == "lookup":
        return lookup(key, args.date)
    manifest = {k: v for k, v in vars(args).items() if k not in ("records", "details", "fit", "media") and v is not None}
    files = []

    def add(kind, path, **fields):
        path = Path(path)
        if not path.is_file():
            raise ValueError(f"Missing input file: {path}")
        files.append(path)
        return dict(kind=kind, **fields)

    if args.action == "apply":
        if any(kind not in ("photo", "video") for kind, _, _ in args.media):
            raise ValueError("Use workout screenshots to match the date. Upload only the original photo or video.")
        manifest["files"] = ([add("records", p) for p in args.records] + [add("details", p) for p in args.details] +
                             [add("fit", p, id=i) for i, p in args.fit] +
                             [add("media", p, media=k, alt=a) for k, p, a in args.media])
    if not files:
        return post_json(key, manifest)
    with tempfile.TemporaryFile() as bundle:
        with tarfile.open(fileobj=bundle, mode="w") as tar:
            body = json.dumps(manifest, ensure_ascii=False).encode()
            info = tarfile.TarInfo("request.json")
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
            for index, path in enumerate(files):
                with path.open("rb") as source:
                    info = tarfile.TarInfo(str(index))
                    info.size = os.fstat(source.fileno()).st_size
                    tar.addfile(info, source)
        size = bundle.tell()
        bundle.seek(0)
        return post(key, bundle, "application/x-tar", size)


if __name__ == "__main__":
    try:
        print(json.dumps(send(parser().parse_args()), ensure_ascii=False))
    except (ValueError, OSError, http.client.HTTPException) as exc:
        sys.exit(str(exc))
