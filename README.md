# cold-email-sender

A two-step cold email sender in Python, on the [Resend](https://resend.com) API. It sends a first email, waits a few days, then follows up once with people who haven't opened it. No dependencies outside the standard library.

This is a cleaned-up version of a script I ran from cron on a Linux server. The contacts and copy here are placeholders.

## What it does

- Sends up to a daily cap, then picks up where it left off the next day
- Records every send right away, so a crash or a re-run doesn't email someone twice
- Checks Resend for bounces and spam complaints before each run and skips those addresses. If that check fails, nothing goes out
- Follows up once, only with people who haven't opened, clicked or opted out
- Previews by default. It only sends with `--send`

## Try it

```bash
python3 sender.py first                       # preview with sample contacts
python3 sender.py unsub someone@example.com   # suppress an address
python3 -m unittest discover tests
```

To send, copy `config.example.json`, fill in your own sender and mailing address, write your templates, and set `RESEND_API_KEY`:

```bash
python3 sender.py first --send --config config.json --contacts contacts.csv
python3 sender.py followup --send --config config.json --contacts contacts.csv
```

## Limits

- Replies aren't read automatically. When someone replies STOP, run `unsub`.
- Open tracking is unreliable, because some mail apps block it and others open everything.
- You're responsible for consent. Check CASL in Canada and CAN-SPAM in the US before emailing anyone.

Built by [Eli Agbodovie](https://www.linkedin.com/in/eli-agbodovie). MIT license.
