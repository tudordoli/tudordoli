"""Render the original terminal-style SVG using public GitHub API data."""
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
import json
import os
import re
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
USER = 'tudordoli'
TOKEN = os.environ.get('GITHUB_TOKEN', '')
QUERY = '''query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      contributionCalendar { totalContributions }
    }
  }
}'''


def api(path, body=None):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'tudordoli-profile-stats',
               'X-GitHub-Api-Version': '2022-11-28'}
    if TOKEN:
        headers['Authorization'] = f'Bearer {TOKEN}'
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers['Content-Type'] = 'application/json'
    with urlopen(Request('https://api.github.com' + path, data=data, headers=headers), timeout=30) as r:
        return json.load(r)


def collect():
    now = datetime.now(timezone.utc)
    start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    user = api(f'/users/{USER}')
    stats = {'repos': user['public_repos']}
    languages = Counter()
    page = 1
    while True:
        repos = api(f'/users/{USER}/repos?type=owner&per_page=100&page={page}')
        for repo in repos:
            if not repo['fork'] and not repo['private'] and repo['name'] != USER:
                languages.update(api(f'/repos/{repo["full_name"]}/languages'))
        if len(repos) < 100:
            break
        page += 1
    if not TOKEN:
        raise RuntimeError('GITHUB_TOKEN is required for contribution statistics')
    result = api('/graphql', {'query': QUERY, 'variables': {'login': USER, 'from': start.isoformat(), 'to': now.isoformat()}})
    if result.get('errors'):
        raise RuntimeError('GitHub GraphQL error: ' + str(result['errors']))
    c = result['data']['user']['contributionsCollection']
    stats.update(commits=c['totalCommitContributions'], prs=c['totalPullRequestContributions'],
                 reviews=c['totalPullRequestReviewContributions'], contribs=c['contributionCalendar']['totalContributions'])
    return stats, languages, now.strftime('%Y-%m-%d')


def render(stats, languages, date):
    values = {k: f'{stats[k]:,}' if k in stats else '—' for k in ('repos','commits','prs','reviews','contribs')}
    total = sum(languages.values())
    top = languages.most_common(3)
    for i in range(3):
        if i < len(top) and total:
            lang, count = top[i]
            values.update({f'lang{i}': lang, f'pct{i}': f'{100*count/total:.1f}%', f'bar{i}': f'{100*count/total:.1f}'})
        else:
            values.update({f'lang{i}': '—', f'pct{i}': '—', f'bar{i}': '0'})
    values['status'] = '# updated ' + date + ' UTC' if date else '# awaiting first workflow run'
    template = (ROOT / 'scripts/gh-stats.template.svg').read_text()
    return re.sub(r'\{\{(\w+)\}\}', lambda m: escape(values[m[1]]), template)


if __name__ == '__main__':
    # Fail before writing if the API is unavailable: keep the last valid SVG.
    stats, languages, date = collect()
    (ROOT / 'assets/gh-stats.svg').write_text(render(stats, languages, date))
