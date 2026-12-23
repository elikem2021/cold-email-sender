#!/usr/bin/env python3
"""Two-step cold email sender on the Resend API. Standard library only.

  python3 sender.py first                 # preview today's first emails
  python3 sender.py first --send          # send them
  python3 sender.py followup --send       # follow up with people who haven't opened
  python3 sender.py unsub a@b.com         # never email this address again
"""
import argparse
import csv
import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from string import Template

API = "https://api.resend.com"
ROOT = Path(__file__).resolve().parent
REQUIRED = ("from", "reply_to", "sender_name", "mailing_address")


def load(path, default):
    """A missing file is a fresh start. A corrupt one must stop the run, not trigger re-sends."""
    return json.loads(path.read_text()) if path.exists() else default


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1))
    tmp.replace(path)


def first_name(row):
    name = (row.get("first_name") or "").strip()
    if name and len(name) <= 30 and name.replace("-", "").replace("'", "").isalpha():
        return name[:1].upper() + name[1:]
    return "there"


def render(template, row, cfg):
    """First line of a template is the subject, the rest is the body."""
    text = Template(template).substitute(
        first_name=first_name(row),
        company=(row.get("company") or "").strip() or "your company",
        city=(row.get("city") or "").strip() or "your area",
        sender_name=cfg["sender_name"],
        mailing_address=cfg["mailing_address"],
    )
    subject, body = text.split("\n", 1)
    return subject.removeprefix("Subject:").strip(), body.strip()


def pick_first(contacts, sent, suppressed, cap):
    out, taken = [], set()
    for row in contacts:
        email = (row.get("email") or "").strip().lower()
        if "@" in email and email not in sent and email not in suppressed and email not in taken:
            taken.add(email)
            out.append(email)
    return out[:cap]


def pick_followup(sent, followed, suppressed, opened, now, min_days, cap):
    return [e for e, ts in sent.items()
            if now - datetime.fromisoformat(ts) >= timedelta(days=min_days)
            and e not in followed and e not in suppressed and e not in opened][:cap]


class Resend:
    def __init__(self, key):
        self.key = key

    def call(self, method, path, payload=None):
        req = urllib.request.Request(
            API + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": f"Bearer {self.key}", "Content-Type": "application/json",
                     "User-Agent": "cold-email-sender/1.0"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return json.loads(r.read() or "{}")

    def events(self, since):
        """Return (bad, opened) recipients for everything sent since a date."""
        bad, opened, after = {}, set(), None
        while True:
            page = self.call("GET", "/emails?limit=100" + (f"&after={after}" if after else ""))
            rows = page.get("data") or []
            for e in rows:
                event = (e.get("last_event") or "").lower()
                for to in e.get("to") or []:
                    if event in ("bounced", "complained"):
                        bad[to.lower()] = event
                    elif event in ("opened", "clicked"):
                        opened.add(to.lower())
            if not rows or not page.get("has_more") or (rows[-1].get("created_at") or "")[:10] < since:
                return bad, opened
            after = rows[-1]["id"]
            time.sleep(0.2)


def run(step, args, cfg):
    data = Path(args.data)
    contacts = list(csv.DictReader(open(args.contacts, newline="")))
    by_email = {(r.get("email") or "").strip().lower(): r for r in contacts}
    sent = load(data / "sent.json", {})
    followed = load(data / "followed_up.json", {})
    suppressed = load(data / "suppressed.json", {})
    now, opened, client = datetime.now(timezone.utc), set(), None

    key = os.environ.get("RESEND_API_KEY", "").strip()
    if args.send:
        if not key:
            raise SystemExit("RESEND_API_KEY is not set")
        client = Resend(key)
        # If bounces can't be checked, this raises and nothing is sent.
        bad, opened = client.events((now - timedelta(days=cfg.get("event_lookback_days", 30))).date().isoformat())
        suppressed = {**bad, **suppressed}
        save(data / "suppressed.json", suppressed)

    cap = cfg.get("daily_cap", 50)
    if step == "first":
        log, log_path = sent, data / "sent.json"
        batch = pick_first(contacts, sent, suppressed, cap)
    else:
        log, log_path = followed, data / "followed_up.json"
        batch = pick_followup(sent, followed, suppressed, opened, now, cfg.get("followup_after_days", 3), cap)
    template = (ROOT / "templates" / f"{step}.txt").read_text()
    print(f"[{step}] contacts={len(contacts)} already_sent={len(log)} suppressed={len(suppressed)} today={len(batch)}")

    done = 0
    for email in batch:
        subject, body = render(template, by_email.get(email, {}), cfg)
        if not args.send:
            print(f"\n--- PREVIEW to {email}\nSubject: {subject}\n\n{body}")
            continue
        try:
            client.call("POST", "/emails", {
                "from": cfg["from"], "to": [email], "reply_to": cfg["reply_to"], "subject": subject, "text": body,
                "headers": {"List-Unsubscribe": f"<mailto:{cfg['reply_to']}?subject=unsubscribe>"}})
        except urllib.error.HTTPError as e:
            print(f"  failed {email}: HTTP {e.code}")
            if e.code == 429:
                time.sleep(30)
            continue
        log[email] = now.isoformat()
        save(log_path, log)  # after every send, so a crash can't cause a duplicate
        done += 1
        time.sleep(cfg.get("seconds_between", 1))
    print(f"[{step}] sent {done}" if args.send else f"\n[{step}] preview only, nothing sent")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["first", "followup", "unsub"])
    ap.add_argument("emails", nargs="*", help="addresses to suppress (unsub only)")
    ap.add_argument("--send", action="store_true", help="really send; the default is a preview")
    ap.add_argument("--contacts", default=str(ROOT / "contacts.example.csv"))
    ap.add_argument("--config", default=str(ROOT / "config.example.json"))
    ap.add_argument("--data", default=str(ROOT / "data"))
    args = ap.parse_args(argv)
    if args.step == "unsub":
        path = Path(args.data) / "suppressed.json"
        suppressed = load(path, {})
        for e in args.emails:
            suppressed[e.strip().lower()] = "asked to stop"
        save(path, suppressed)
        print(f"{len(args.emails)} suppressed, {len(suppressed)} total")
        return
    cfg = json.loads(Path(args.config).read_text())
    missing = [k for k in REQUIRED if not cfg.get(k)]
    if missing:
        raise SystemExit(f"config is missing: {', '.join(missing)}")
    if args.send and "example.com" in cfg["from"]:
        raise SystemExit("config still has the example sender; use your own before sending")
    run(args.step, args, cfg)


if __name__ == "__main__":
    main()
