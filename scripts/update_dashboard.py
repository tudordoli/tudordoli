"""Generate a GitHub activity SVG using GitHub's GraphQL API, no dependencies."""
import datetime as dt
import html
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "assets" / "activity.svg"
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    repositories(privacy: PUBLIC, ownerAffiliations: [OWNER]) { totalCount }
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
  }
}
"""


def fetch():
    now = dt.datetime.now(dt.timezone.utc)
    variables = {"login": os.environ["PROFILE_LOGIN"],
                 "from": (now - dt.timedelta(days=364)).isoformat(),
                 "to": now.isoformat()}
    req = Request("https://api.github.com/graphql",
                  data=json.dumps({"query": QUERY, "variables": variables}).encode(),
                  headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                           "Content-Type": "application/json", "User-Agent": "profile-dashboard"})
    with urlopen(req, timeout=30) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError(json.dumps(data["errors"]))
    user = data["data"]["user"]
    if user is None:
        raise RuntimeError("GitHub user not found")
    return user


def render(user=None):
    def text(x, y, value, size=12, color="#9fb3c5", extra=""):
        return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" {extra}>'
                f'{html.escape(str(value))}</text>')

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="900" height="270" viewBox="0 0 900 270" role="img" aria-label="GitHub contribution dashboard">',
             '<rect x="1" y="1" width="898" height="268" rx="12" fill="#0c131d" stroke="#334554"/>',
             '<g font-family="ui-monospace,SFMono-Regular,Consolas,Liberation Mono,monospace">',
             text(24, 29, 'GITHUB / ACTIVITY TELEMETRY', 12, '#36d6ad', 'letter-spacing="1.5"'),
             text(876, 29, 'ROLLING 365 DAYS', 11, extra='text-anchor="end"'),
             '<path d="M24 43H876" stroke="#334554"/>']
    if user is None:
        parts += [text(450, 122, 'AWAITING FIRST WORKFLOW RUN', 19, '#f1f5f9', 'text-anchor="middle"'),
                  text(450, 150, 'Actions > Update profile activity > Run workflow', 12, extra='text-anchor="middle"')]
    else:
        c = user['contributionsCollection']
        cal = c['contributionCalendar']
        metrics = [('CONTRIBUTIONS', cal['totalContributions']), ('COMMITS', c['totalCommitContributions']),
                   ('PULL REQUESTS', c['totalPullRequestContributions']), ('PUBLIC REPOS', user['repositories']['totalCount'])]
        for i, (label, value) in enumerate(metrics):
            x = 25 + i * 216
            parts += [text(x, 65, label, 11), text(x, 97, f'{value:,}', 25, '#f1f5f9', 'font-weight="700"')]
        weeks = cal['weeks']
        max_count = max((d['contributionCount'] for w in weeks for d in w['contributionDays']), default=0)
        palette = ['#1b2935', '#164a48', '#197b68', '#25ad89', '#45e4b7']
        step = min(15.3, 818 / max(1, len(weeks)))
        cell = min(12, step - 2)
        for i, week in enumerate(weeks):
            for day in week['contributionDays']:
                count = day['contributionCount']
                level = 0 if count == 0 else min(4, 1 + int(4 * (count / max(1, max_count)) ** .65))
                x, y = 48 + i * step, 132 + day['weekday'] * 14
                parts.append(f'<rect x="{x:.2f}" y="{y}" width="{cell:.2f}" height="11" rx="2" fill="{palette[level]}"><title>{html.escape(day["date"])}: {count} contributions</title></rect>')
        for weekday, label in [(1, 'M'), (3, 'W'), (5, 'F')]:
            parts.append(text(25, 141 + weekday * 14, label, 10))
        parts.append(text(25, 250, 'Updated ' + dt.datetime.now(dt.timezone.utc).date().isoformat() + ' UTC', 10))
        parts.append(text(750, 250, 'LESS', 10))
        for i, color in enumerate(palette):
            parts.append(f'<rect x="{781+i*13}" y="241" width="10" height="10" rx="2" fill="{color}"/>')
        parts.append(text(876, 250, 'MORE', 10, extra='text-anchor="end"'))
    parts += ['</g>', '</svg>']
    return '\n'.join(parts) + '\n'


if __name__ == '__main__':
    import sys
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(render(None if '--placeholder' in sys.argv else fetch()), encoding='utf-8')
