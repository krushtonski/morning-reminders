#!/usr/bin/env python3
"""
Kate's Daily Morning Brief
Runs unattended via GitHub Actions. Pulls Google Calendar events, Notion
weekly tasks, and remote Community Manager job listings, then emails the
result via Resend.

Required environment variables (set as GitHub Actions repo secrets):
  GOOGLE_CLIENT_ID
  GOOGLE_CLIENT_SECRET
  GOOGLE_REFRESH_TOKEN
  NOTION_TOKEN
  NOTION_PAGE_ID          (defaults to Kate's Weekly Tasks page below if unset)
  RESEND_API_KEY
  BRIEF_TO_EMAIL          (defaults to krushtie33@gmail.com if unset)
  BRIEF_FROM_EMAIL        (defaults to onboarding@resend.dev if unset)

See README.md in this repo for how to obtain each of these.
"""

import os
import sys
import json
import datetime
import zoneinfo
import urllib.request
import urllib.parse
import urllib.error

UK_TZ = zoneinfo.ZoneInfo("Europe/London")
NOTION_PAGE_ID_DEFAULT = "39c2ee63-2eae-802d-9f92-db1d9ad4c923"


def env(name, default=None, required=False):
    val = os.environ.get(name, default)
    if required and not val:
        print(f"ERROR: missing required environment variable {name}", file=sys.stderr)
        sys.exit(1)
    return val


def http_json(url, method="GET", headers=None, data=None):
    headers = headers or {}
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"HTTP {e.code} calling {url}: {e.read().decode('utf-8', 'ignore')}", file=sys.stderr)
        raise


# ---------------------------------------------------------------------------
# Google Calendar
# ---------------------------------------------------------------------------

def get_google_access_token():
    client_id = env("GOOGLE_CLIENT_ID", required=True)
    client_secret = env("GOOGLE_CLIENT_SECRET", required=True)
    refresh_token = env("GOOGLE_REFRESH_TOKEN", required=True)
    data = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token", data=data, method="POST"
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["access_token"]


def get_todays_calendar_events():
    try:
        token = get_google_access_token()
    except Exception as e:
        print(f"Calendar auth failed: {e}", file=sys.stderr)
        return None  # signals "not connected" to the template

    now = datetime.datetime.now(UK_TZ)
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = start_of_day + datetime.timedelta(days=1)

    events = []
    try:
        cal_list = http_json(
            "https://www.googleapis.com/calendar/v3/users/me/calendarList",
            headers={"Authorization": f"Bearer {token}"},
        )
        calendars = [c["id"] for c in cal_list.get("items", [])]
    except Exception as e:
        print(f"Could not list calendars: {e}", file=sys.stderr)
        calendars = ["primary"]

    for cal_id in calendars:
        params = urllib.parse.urlencode({
            "timeMin": start_of_day.isoformat(),
            "timeMax": end_of_day.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
        })
        url = f"https://www.googleapis.com/calendar/v3/calendars/{urllib.parse.quote(cal_id)}/events?{params}"
        try:
            result = http_json(url, headers={"Authorization": f"Bearer {token}"})
        except Exception as e:
            print(f"Skipping calendar {cal_id}: {e}", file=sys.stderr)
            continue
        for item in result.get("items", []):
            start = item.get("start", {}).get("dateTime") or item.get("start", {}).get("date")
            end = item.get("end", {}).get("dateTime") or item.get("end", {}).get("date")
            events.append({
                "summary": item.get("summary", "(no title)"),
                "start": start,
                "end": end,
                "calendar": cal_id,
            })

    events.sort(key=lambda e: e["start"] or "")
    return events


# ---------------------------------------------------------------------------
# Notion
# ---------------------------------------------------------------------------

def get_weekly_tasks():
    token = env("NOTION_TOKEN")
    if not token:
        return None
    page_id = env("NOTION_PAGE_ID", NOTION_PAGE_ID_DEFAULT)
    try:
        blocks = http_json(
            f"https://api.notion.com/v1/blocks/{page_id}/children?page_size=100",
            headers={
                "Authorization": f"Bearer {token}",
                "Notion-Version": "2022-06-28",
            },
        )
    except Exception as e:
        print(f"Notion fetch failed: {e}", file=sys.stderr)
        return None

    # Flatten rich_text runs into plain strings for a lightweight summary.
    lines = []
    for block in blocks.get("results", []):
        btype = block.get("type")
        content = block.get(btype, {})
        rich_text = content.get("rich_text", [])
        text = "".join(rt.get("plain_text", "") for rt in rich_text)
        if text.strip():
            lines.append(text.strip())
    return lines


# ---------------------------------------------------------------------------
# Jobs (Remotive public API — no key required)
# ---------------------------------------------------------------------------

def get_job_matches():
    try:
        result = http_json(
            "https://remotive.com/api/remote-jobs?search=community%20manager&limit=10"
        )
    except Exception as e:
        print(f"Job search failed: {e}", file=sys.stderr)
        return []

    jobs = []
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
    for job in result.get("jobs", []):
        try:
            published = datetime.datetime.fromisoformat(
                job["publication_date"].replace("Z", "+00:00")
            )
        except Exception:
            published = None
        if published and published < cutoff:
            continue
        jobs.append({
            "title": job.get("title"),
            "company": job.get("company_name"),
            "location": job.get("candidate_required_location"),
            "url": job.get("url"),
        })
    return jobs[:6]


# ---------------------------------------------------------------------------
# Cadence reminders
# ---------------------------------------------------------------------------

def get_cadence_reminders(today):
    reminders = ["Do your 10 minutes of art."]
    if today.weekday() == 1:  # Tuesday
        reminders.insert(0, "Write & publish your post in the Led by Community community today.")
    if today.weekday() == 4:  # Friday
        reminders.insert(0, "Write & publish your weekly LinkedIn post today.")
    reminders.append("Check LinkedIn today and reply to one relevant post.")
    return reminders


# ---------------------------------------------------------------------------
# Compose + send
# ---------------------------------------------------------------------------

def format_events(events):
    if events is None:
        return "<p>Connect Google Calendar (set GOOGLE_* secrets) to see today's schedule here.</p>"
    if not events:
        return "<p>Nothing on the calendar today.</p>"
    rows = []
    for e in events:
        start = e["start"] or ""
        time_str = start[11:16] if "T" in start else "All day"
        rows.append(f"<li>{time_str} — {e['summary']}</li>")
    return "<ul>" + "".join(rows) + "</ul>"


def format_jobs(jobs):
    if not jobs:
        return "<p>No new remote Community Manager roles in the last 7 days — check back tomorrow.</p>"
    rows = []
    for j in jobs:
        rows.append(
            f"<li><b>{j['title']}</b> — {j['company']} · {j['location']}<br>"
            f'<a href="{j["url"]}">View listing →</a></li>'
        )
    return "<ul>" + "".join(rows) + "</ul>"


def format_weekly_tasks(lines):
    if lines is None:
        return "<p>Connect Notion (set NOTION_TOKEN) to see this here.</p>"
    if not lines:
        return "<p>No weekly tasks found.</p>"
    return "<ul>" + "".join(f"<li>{l}</li>" for l in lines[:15]) + "</ul>"


def build_email_html(today, events, weekly_tasks, jobs, reminders):
    date_str = today.strftime("%A, %-d %B %Y")
    return f"""
    <div style="font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:600px;color:#2b2b2b;line-height:1.5;">
      <h2 style="color:#ad1457;">🐱 Kate's Morning Brief — {date_str}</h2>

      <h3 style="color:#ad1457;font-size:14px;">📅 Today's calendar</h3>
      {format_events(events)}

      <h3 style="color:#ad1457;font-size:14px;">🎨 Reminders today</h3>
      <ul>{''.join(f'<li>{r}</li>' for r in reminders)}</ul>

      <h3 style="color:#ad1457;font-size:14px;">📝 Weekly tasks</h3>
      {format_weekly_tasks(weekly_tasks)}

      <h3 style="color:#ad1457;font-size:14px;">💼 Job matches (last 7 days)</h3>
      {format_jobs(jobs)}

      <p style="text-align:center;color:#e3c6d3;letter-spacing:10px;">🐾 🐾 🐾</p>
      <p style="color:#8a8a8a;font-size:12px;">Sent automatically via GitHub Actions.</p>
    </div>
    """


def send_email(html, today):
    api_key = env("RESEND_API_KEY", required=True)
    to_email = env("BRIEF_TO_EMAIL", "krushtie33@gmail.com")
    from_email = env("BRIEF_FROM_EMAIL", "onboarding@resend.dev")
    date_str = today.strftime("%A, %-d %B")

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps({
            "from": from_email,
            "to": [to_email],
            "subject": f"Morning Brief — {date_str}",
            "html": html,
        }).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        print(f"Email sent: {result.get('id')}")


def main():
    today = datetime.datetime.now(UK_TZ)
    events = get_todays_calendar_events()
    weekly_tasks = get_weekly_tasks()
    jobs = get_job_matches()
    reminders = get_cadence_reminders(today)

    html = build_email_html(today, events, weekly_tasks, jobs, reminders)
    send_email(html, today)


if __name__ == "__main__":
    main()
