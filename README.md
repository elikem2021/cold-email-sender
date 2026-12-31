# cold-email-sender

A two-step cold email sequence for reps, without a sales engagement platform.

It sends a first email, waits a few days, then follows up once with people who haven't opened it. It runs on Python and the [Resend](https://resend.com) API.

## What it does

- Sends up to a daily cap and picks up where it left off the next day
- Never emails the same person twice by mistake
- Skips bounces, spam complaints and opt-outs
- Follows up once with people who haven't opened
- Shows a preview unless you add `--send`

## Run it

```bash
python3 sender.py first                       # preview with sample contacts
python3 sender.py unsub someone@example.com   # opt someone out, including reply requests
```

To send, copy `config.example.json` to `config.json`, add your sender and mailing address, write your templates, and set `RESEND_API_KEY`:

```bash
python3 sender.py first --send --config config.json --contacts contacts.csv
python3 sender.py followup --send --config config.json --contacts contacts.csv
```

Follow the consent rules where your contacts live, such as CASL in Canada and CAN-SPAM in the US.

Built by [Eli Agbodovie](https://www.linkedin.com/in/eli-agbodovie). MIT licensed.
