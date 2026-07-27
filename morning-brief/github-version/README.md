# Kate's Daily Morning Brief (GitHub Actions version)

Runs every weekday morning on GitHub's servers and emails you the brief —
no app needs to be open, and there's nothing to approve each run. Covers
calendar, Notion weekly tasks, and remote Community Manager job matches.
LinkedIn isn't included (see note at the bottom).

**Note:** this folder also has a stray duplicate file called
`.github-workflows-daily-brief.yml` at the top level — ignore/delete it,
the real workflow file is the one inside `.github/workflows/`.

## 1. Create the repo

1. Go to [github.com/new](https://github.com/new), create a new **private**
   repository (e.g. `morning-brief`).
2. Upload this folder's contents, keeping the structure as-is:
   - `daily_brief.py` — at the repo root
   - `.github/workflows/daily-brief.yml` — keep this exact path/folder structure

You can do this by dragging the files into GitHub's web uploader (it
preserves folder structure if you drag the whole `.github` folder), or via
`git add` / `git commit` / `git push` if you're comfortable with git.

No `requirements.txt` needed — the script only uses Python's built-in
libraries.

## 2. Get your three sets of credentials

### Resend (email sending)

You already have an account — it's what's connected to Claude right now.

1. Go to [resend.com](https://resend.com) and log in.
2. Go to **API Keys** in the dashboard.
3. Either reuse an existing key or create a new one, then copy it.

### Notion (weekly tasks)

1. Go to [notion.so/my-integrations](https://www.notion.so/my-integrations)
   and click **New integration**. Name it anything (e.g. "Morning Brief").
2. Copy the **Internal Integration Token** it gives you.
3. Open your "🎑 Weekly Tasks" page in Notion, click **Share** in the top
   right, and add the integration you just created so it can read the page.

### Google Calendar (this is the fiddly one — a one-time setup)

1. Go to the [Google Cloud Console](https://console.cloud.google.com/),
   create a project (or use an existing one).
2. Enable the **Google Calendar API** for that project (search for it under
   "APIs & Services" → "Library").
3. Under "APIs & Services" → "Credentials", create an **OAuth client ID**
   of type **Desktop app**. Note the **Client ID** and **Client Secret**.
4. Go to [Google's OAuth Playground](https://developers.google.com/oauthplayground/).
5. Click the gear icon (top right) → check "Use your own OAuth credentials"
   → paste in your Client ID and Client Secret from step 3.
6. In the left panel, find **Calendar API v3** and select the scope
   `https://www.googleapis.com/auth/calendar.readonly`.
7. Click **Authorize APIs**, sign in with your Google account, allow access.
8. Click **Exchange authorization code for tokens**.
9. Copy the **Refresh token** shown — this doesn't expire under normal use.

You should now have: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`,
`GOOGLE_REFRESH_TOKEN`, `NOTION_TOKEN`, `RESEND_API_KEY`.

## 3. Add them as repo secrets

In your new repo: **Settings → Secrets and variables → Actions → New
repository secret**. Add each of these one at a time (name must match
exactly):

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GOOGLE_REFRESH_TOKEN`
- `NOTION_TOKEN`
- `RESEND_API_KEY`
- `BRIEF_TO_EMAIL` — your email address, e.g. `krushtie33@gmail.com`

## 4. Test it

Go to the **Actions** tab in your repo, click **Daily Morning Brief** in the
sidebar, then **Run workflow** to trigger it manually and confirm you get
an email. If it fails, click into the run to see which step errored — the
error messages point at exactly which credential is wrong.

Once that works, it'll run automatically every weekday at 6am UTC
(7am UK time in summer — see the comment in the workflow file about the
one-hour winter shift).

## Note on LinkedIn

The Cowork version could browse your actual LinkedIn feed and check for
connections at hiring companies because it used your live, logged-in
browser session. A GitHub Actions job runs on a server with no browser and
no login — there's no safe or reliable way to replicate that here, and
scraping LinkedIn from a server violates their terms of service. This
version leaves LinkedIn out entirely. If you want that piece back, the
Cowork scheduled task is still the only option for it.
