#!/usr/bin/env python3
"""Post rendered slideshows to TikTok (Photo Mode) through the Upload-Post API.

Usage (from the repo root):
  python3 post.py check                     # API key, plan, connected TikTok accounts, privacy options
  python3 post.py submit POST_DIR [--now] [--draft] [--private] [--dry-run] [--force]
  python3 post.py status POST_DIR           # refresh post.json from the service
  python3 post.py upcoming [--days 7]       # scheduled posts + free slots from config (JSON)
  python3 post.py cancel POST_DIR           # cancel a scheduled post

POST_DIR is slideshows/posts/<YYYY-MM-DD>-<slug>/ holding spec.json and the
rendered slide-NN.jpg files. submit writes post.json there.

API key: in Claude's cloud environment the network proxy injects it for
api.upload-post.com, so nothing is needed locally. Elsewhere set
UPLOAD_POST_API_KEY. Docs: https://docs.upload-post.com/api/upload-photo
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://api.upload-post.com/api"
WORKSPACE = Path("slideshows")
TITLE_MAX, DESC_MAX, MAX_PHOTOS, MAX_BYTES = 90, 4000, 35, 20 * 1024 * 1024
PRIVACY = {"PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"}
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


# ---------------------------------------------------------------- HTTP

def _auth() -> str:
    # The cloud proxy replaces this header with the stored secret; a dummy value is fine there.
    return "Apikey " + os.environ.get("UPLOAD_POST_API_KEY", "injected-by-proxy")


def request(method: str, path: str, *, query: dict | None = None, body: bytes | None = None,
            headers: dict | None = None, timeout: int = 120) -> tuple[int, dict]:
    url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", _auth())
    req.add_header("Accept", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    except urllib.error.URLError as e:
        return 0, {"success": False, "error": f"network error: {e.reason}"}
    try:
        data = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        data = {"raw": raw[:500].decode("utf-8", "replace")}
    if not isinstance(data, dict):
        data = {"data": data}
    return code, data


def multipart(fields: list[tuple[str, str]], files: list[tuple[str, Path]]) -> tuple[bytes, str]:
    boundary = "----slideshow" + uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n".encode()
        out += str(value).encode() + b"\r\n"
    for name, path in files:
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; filename=\"{path.name}\"\r\n"
                f"Content-Type: image/jpeg\r\n\r\n").encode()
        out += path.read_bytes() + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


# ---------------------------------------------------------------- helpers

def emit(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def load_config() -> dict:
    p = WORKSPACE / "config.json"
    if not p.is_file():
        sys.exit(f"missing {p}; run from the repo root")
    return json.loads(p.read_text())


def profile_for(cfg: dict, account: str) -> str:
    accounts = cfg.get("posting", {}).get("accounts", {})
    prof = accounts.get(account)
    if not prof or prof.startswith("TODO"):
        sys.exit(f"posting.accounts.{account} is not set in slideshows/config.json "
                 f"(it must be the Upload-Post profile username; `post.py check` lists them)")
    return prof


def parse_when(value: str, tz: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz))
    return dt


def utc_z(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_post(post_dir: Path) -> dict:
    p = post_dir / "post.json"
    return json.loads(p.read_text()) if p.is_file() else {}


def write_post(post_dir: Path, rec: dict) -> None:
    (post_dir / "post.json").write_text(json.dumps(rec, indent=2, ensure_ascii=False, default=str) + "\n")


def validate_slides(post_dir: Path, spec: dict) -> tuple[list[Path], list[str]]:
    from PIL import Image

    problems = []
    files = sorted(post_dir.glob("slide-*.jpg"))
    n = len(spec.get("slides", []))
    if not files:
        problems.append("no slide-*.jpg files: run render.py first")
    elif len(files) != n:
        problems.append(f"{len(files)} rendered slides but spec has {n}: re-render")
    if len(files) > MAX_PHOTOS:
        problems.append(f"{len(files)} images; TikTok allows at most {MAX_PHOTOS}")
    newest_spec = (post_dir / "spec.json").stat().st_mtime
    for f in files:
        if f.stat().st_size > MAX_BYTES:
            problems.append(f"{f.name} is over 20 MB")
        with Image.open(f) as im:
            if im.format != "JPEG":
                problems.append(f"{f.name} is {im.format}, TikTok needs JPEG/WebP")
            if im.width > 1080 or im.height > 1920:
                problems.append(f"{f.name} is {im.width}x{im.height}; max 1080x1920")
        if f.stat().st_mtime < newest_spec - 1:
            problems.append(f"{f.name} is older than spec.json: re-render")
            break
    return files, problems


# ---------------------------------------------------------------- commands

def cmd_check(args) -> int:
    cfg = load_config()
    code, me = request("GET", "/uploadposts/me")
    if code != 200:
        emit({"ok": False, "step": "api key", "http": code, "response": me,
              "hint": "401 means the API key is missing or wrong" if code == 401 else None})
        return 1
    code, users = request("GET", "/uploadposts/users")
    profiles = []
    for p in users.get("profiles", []) if code == 200 else []:
        tk = (p.get("social_accounts") or {}).get("tiktok")
        profiles.append({
            "profile": p.get("username"),
            "tiktok": (tk.get("username") or tk.get("handle") or tk.get("display_name")) if isinstance(tk, dict) else None,
            "tiktok_connected": isinstance(tk, dict) and bool(tk),
            "reauth_required": isinstance(tk, dict) and bool(tk.get("reauth_required") or p.get("reauth_required")),
            "capabilities": tk.get("capabilities") if isinstance(tk, dict) else None,
        })
    accounts = {}
    want_priv = cfg.get("posting", {}).get("privacy", "PUBLIC_TO_EVERYONE")
    for name, prof in cfg.get("posting", {}).get("accounts", {}).items():
        if not prof or prof.startswith("TODO"):
            accounts[name] = {"ok": False, "problem": "not set in config.json"}
            continue
        c, s = request("GET", "/uploadposts/tiktok/settings", query={"profile": prof})
        opts = s.get("privacy_level_options") if c == 200 else None
        accounts[name] = {
            "profile": prof,
            "ok": c == 200 and (opts is None or want_priv in opts),
            "privacy_level_options": opts,
            "problem": None if c == 200 else s,
        }
        if c == 200 and opts is not None and want_priv not in opts:
            accounts[name]["problem"] = f"config privacy {want_priv} not available for this account"
    emit({
        "ok": all(a.get("ok") for a in accounts.values()) and bool(accounts),
        "plan": me.get("plan"),
        "api_usage": me.get("api_usage"),
        "profiles_at_service": profiles,
        "configured_accounts": accounts,
    })
    return 0


def cmd_submit(args) -> int:
    cfg = load_config()
    posting = cfg.get("posting", {})
    post_dir = Path(args.post_dir)
    spec = json.loads((post_dir / "spec.json").read_text())
    prev = read_post(post_dir)
    if prev.get("status") in {"scheduled", "submitted", "posted"} and not args.force:
        emit({"ok": False, "error": f"already {prev['status']} (job {prev.get('job_id') or prev.get('request_id')}); "
                                    "cancel it first or pass --force"})
        return 1

    files, problems = validate_slides(post_dir, spec)
    title = (spec.get("title") or "").strip()
    caption = (spec.get("caption") or "").strip()
    if not title:
        problems.append("spec has no title")
    if len(title) > TITLE_MAX:
        problems.append(f"title is {len(title)} chars; max {TITLE_MAX}")
    if len(caption) > DESC_MAX:
        problems.append(f"caption is {len(caption)} chars; max {DESC_MAX}")
    privacy = "SELF_ONLY" if args.private else spec.get("privacy", posting.get("privacy", "PUBLIC_TO_EVERYONE"))
    if privacy not in PRIVACY:
        problems.append(f"privacy {privacy!r} must be one of {sorted(PRIVACY)}")

    tz = posting.get("timezone", "UTC")
    when = None
    if not args.now:
        if not spec.get("scheduled_at"):
            problems.append("spec has no scheduled_at (or pass --now)")
        else:
            when = parse_when(spec["scheduled_at"], tz)
            if when < datetime.now(timezone.utc) + timedelta(minutes=5):
                problems.append(f"scheduled_at {spec['scheduled_at']} is in the past or <5 min away (use --now)")
            if when > datetime.now(timezone.utc) + timedelta(days=364):
                problems.append("scheduled_at is more than a year away")
    if problems:
        emit({"ok": False, "problems": problems})
        return 1

    profile = profile_for(cfg, spec.get("account", "main"))
    fields: list[tuple[str, str]] = [
        ("user", profile),
        ("platform[]", "tiktok"),
        ("tiktok_title", title),
        ("tiktok_description", caption),  # without it a titled photo post goes out with no caption
        ("privacy_level", privacy),
        ("post_mode", "MEDIA_UPLOAD" if args.draft else "DIRECT_POST"),
        ("auto_add_music", str(bool(spec.get("auto_add_music", posting.get("auto_add_music", True)))).lower()),
        ("disable_comment", str(not spec.get("allow_comments", posting.get("allow_comments", True))).lower()),
        ("photo_cover_index", str(int(spec.get("cover_index", 0)))),
        ("tiktok_is_ai_generated", str(bool(spec.get("is_aigc", posting.get("is_aigc", False)))).lower()),
        # fail loudly instead of silently landing in the TikTok inbox when the daily cap is hit
        ("disable_inbox_fallback", "true"),
    ]
    # TikTok's "your brand" disclosure. Skipped on private test posts: commercial toggles can force
    # a post public, which would defeat the point of a SELF_ONLY test.
    if spec.get("disclose_brand", True) and privacy != "SELF_ONLY":
        fields += [("disclose_commercial", "true"), ("brand_organic_toggle", "true")]
    if when:
        fields.append(("scheduled_date", utc_z(when)))
    else:
        fields.append(("async_upload", "true"))

    digest = hashlib.sha256(b"".join(f.read_bytes() for f in files) + json.dumps(fields).encode()).hexdigest()[:16]
    idem = f"{post_dir.name}-{digest}"
    if args.dry_run:
        emit({"ok": True, "dry_run": True, "endpoint": f"POST {API}/upload_photos", "idempotency_key": idem,
              "fields": dict(fields) | {"photos[]": [f.name for f in files]}})
        return 0

    body, ctype = multipart(fields, [("photos[]", f) for f in files])
    code, resp = request("POST", "/upload_photos", body=body,
                         headers={"Content-Type": ctype, "Idempotency-Key": idem}, timeout=300)
    ok = code in (200, 201, 202) and resp.get("success", True) is not False
    rec = {
        "service": "upload-post",
        "profile": profile,
        "account": spec.get("account", "main"),
        "submitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scheduled_at": utc_z(when) if when else None,
        "privacy": privacy,
        "mode": "draft" if args.draft else "direct",
        "job_id": resp.get("job_id"),
        "request_id": resp.get("request_id"),
        "status": ("scheduled" if when else "submitted") if ok else "failed",
        "http": code,
        "response": resp,
        "history": prev.get("history", []) + ([{k: prev.get(k) for k in ("status", "job_id", "request_id", "submitted_at")}] if prev else []),
    }
    write_post(post_dir, rec)
    emit({"ok": ok, "status": rec["status"], "job_id": rec["job_id"], "request_id": rec["request_id"],
          "scheduled_at": rec["scheduled_at"], "http": code, "response": resp if not ok else None})
    return 0 if ok else 1


def _extract_url(results) -> str | None:
    for r in results or []:
        if isinstance(r, dict) and (r.get("platform") in (None, "tiktok")):
            for k in ("post_url", "url", "platform_post_url", "publicUrl"):
                if r.get(k):
                    return r[k]
    return None


def cmd_status(args) -> int:
    post_dir = Path(args.post_dir)
    rec = read_post(post_dir)
    if not rec:
        emit({"ok": False, "error": "no post.json: not submitted yet"})
        return 1
    if rec.get("job_id"):
        code, resp = request("GET", "/uploadposts/status", query={"job_id": rec["job_id"]})
        if code == 404 or resp.get("status") == "not_found":
            # not run yet: confirm it is still waiting in the schedule
            code, resp = request("GET", f"/uploadposts/schedule/{rec['job_id']}")
            if code == 200:
                resp = {"status": "scheduled", **resp}
            elif code == 404:
                resp = {"status": "not_found", "message": "job is neither running nor scheduled (cancelled or expired?)"}
    elif rec.get("request_id"):
        code, resp = request("GET", "/uploadposts/status", query={"request_id": rec["request_id"]})
    else:
        emit({"ok": False, "error": "post.json has no job_id/request_id", "record": rec})
        return 1

    remote = resp.get("status")
    results = resp.get("results") or []
    tiktok = next((r for r in results if isinstance(r, dict) and r.get("platform") == "tiktok"), None)
    if remote == "completed":
        rec["status"] = "posted" if (tiktok is None or tiktok.get("success")) else "failed"
    elif remote in ("failed", "not_found"):
        rec["status"] = "failed" if remote == "failed" else "missing"
    elif remote in ("scheduled", "in_progress", "pending", "queued", "processing"):
        rec["status"] = "scheduled" if remote == "scheduled" else "submitted"
    url = _extract_url(results)
    if url:
        rec["tiktok_url"] = url
    rec["last_status"] = resp
    rec["checked_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_post(post_dir, rec)
    emit({"ok": code == 200, "status": rec["status"], "tiktok_url": rec.get("tiktok_url"), "service": resp})
    return 0


def cmd_upcoming(args) -> int:
    cfg = load_config()
    posting = cfg.get("posting", {})
    tz = ZoneInfo(posting.get("timezone", "UTC"))
    now = datetime.now(tz)
    horizon = now + timedelta(days=args.days)
    days = [d.lower()[:3] for d in posting.get("days", DAYS)]
    times = posting.get("times", ["19:00"])
    accounts = list(posting.get("accounts", {"main": ""}).keys())
    max_per_day = int(posting.get("max_per_day", 2))

    local = []
    for spec_path in sorted((WORKSPACE / "posts").glob("*/spec.json")):
        try:
            spec = json.loads(spec_path.read_text())
        except Exception:
            continue
        rec = read_post(spec_path.parent)
        if not spec.get("scheduled_at"):
            continue
        when = parse_when(spec["scheduled_at"], str(tz)).astimezone(tz)
        if when < now - timedelta(hours=1) or when > horizon:
            continue
        local.append({"dir": str(spec_path.parent), "account": spec.get("account", "main"),
                      "when": when, "status": rec.get("status", "draft"), "job_id": rec.get("job_id"),
                      "format": spec.get("format"), "title": spec.get("title")})

    remote_ids, remote_extra = set(), []
    code, sched = request("GET", "/uploadposts/schedule")
    if code == 200:
        jobs = sched.get("scheduled_posts") or sched.get("jobs") or sched.get("data") or sched.get("posts") or []
        for j in jobs if isinstance(jobs, list) else []:
            jid = j.get("job_id") or j.get("id")
            remote_ids.add(jid)
            if jid and jid not in {p["job_id"] for p in local}:
                remote_extra.append({k: j.get(k) for k in ("job_id", "scheduled_date", "profile_username", "title", "post_type")})
    for p in local:
        p["at_service"] = (p["job_id"] in remote_ids) if code == 200 and p["job_id"] else None

    taken = {(p["account"], p["when"].strftime("%Y-%m-%d %H:%M")) for p in local if p["status"] != "failed"}
    per_day: dict[tuple[str, str], int] = {}
    for p in local:
        if p["status"] != "failed":
            key = (p["account"], p["when"].strftime("%Y-%m-%d"))
            per_day[key] = per_day.get(key, 0) + 1

    free = []
    day = now.date()
    while datetime.combine(day, datetime.min.time(), tz) <= horizon:
        if DAYS[day.weekday()] in days:
            for t in times:
                hh, mm = map(int, t.split(":"))
                slot = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
                if slot < now + timedelta(minutes=30) or slot > horizon:
                    continue
                for acct in accounts:
                    if (acct, slot.strftime("%Y-%m-%d %H:%M")) in taken:
                        continue
                    if per_day.get((acct, slot.strftime("%Y-%m-%d")), 0) >= max_per_day:
                        continue
                    free.append({"account": acct, "scheduled_at": slot.isoformat()})
        day += timedelta(days=1)

    emit({
        "timezone": str(tz),
        "now": now.isoformat(timespec="minutes"),
        "planned": [{**p, "when": p["when"].isoformat()} for p in sorted(local, key=lambda p: p["when"])],
        "free_slots": free,
        "service_schedule_checked": code == 200,
        "scheduled_at_service_not_in_repo": remote_extra,
    })
    return 0


def cmd_cancel(args) -> int:
    post_dir = Path(args.post_dir)
    rec = read_post(post_dir)
    if not rec.get("job_id"):
        emit({"ok": False, "error": "no scheduled job_id in post.json"})
        return 1
    code, resp = request("DELETE", f"/uploadposts/schedule/{rec['job_id']}")
    ok = code in (200, 204)
    if ok:
        rec["status"] = "cancelled"
        rec["cancelled_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        write_post(post_dir, rec)
    emit({"ok": ok, "http": code, "response": resp})
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    s = sub.add_parser("submit")
    s.add_argument("post_dir")
    s.add_argument("--now", action="store_true", help="publish immediately instead of at scheduled_at")
    s.add_argument("--draft", action="store_true", help="send to TikTok drafts/inbox instead of posting")
    s.add_argument("--private", action="store_true", help="post as SELF_ONLY (test post)")
    s.add_argument("--dry-run", action="store_true", help="validate and print the request without sending")
    s.add_argument("--force", action="store_true", help="submit even if post.json says it was already sent")
    for name in ("status", "cancel"):
        sub.add_parser(name).add_argument("post_dir")
    u = sub.add_parser("upcoming")
    u.add_argument("--days", type=int, default=7)
    args = ap.parse_args()
    return {"check": cmd_check, "submit": cmd_submit, "status": cmd_status,
            "upcoming": cmd_upcoming, "cancel": cmd_cancel}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
