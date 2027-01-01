"""Refresh the profile artwork from GitHub’s calendar and public repositories."""
from base64 import b64encode
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape
import re
import json
import math
from pathlib import Path
import random
import subprocess

# Only the profile owner's public repositories enter the star and repo totals.
ACCOUNT_ID = "U_kgDOCQrw9g"
end = datetime.now(timezone.utc).replace(microsecond=0)
start = end - timedelta(days=365)
query = """
query($after: String, $author: ID!, $since: GitTimestamp!, $until: GitTimestamp!,
      $fromDate: DateTime!, $toDate: DateTime!) {
  user(login:"abhi0874") {
    id createdAt
    annual: contributionsCollection(from:$fromDate, to:$toDate) {
      commitContributionsByRepository(maxRepositories:100) {
        repository { id visibility }
        contributions(first:1) { totalCount }
      }
    }
    contributionsCollection {
      totalPullRequestContributions totalIssueContributions
      totalPullRequestReviewContributions totalRepositoryContributions
      contributionCalendar {totalContributions weeks {contributionDays {contributionCount}}}
    }
    repositories(privacy:PUBLIC, ownerAffiliations:OWNER, first:25, after:$after,
                 orderBy:{field:CREATED_AT, direction:ASC}) {
      totalCount pageInfo { hasNextPage endCursor }
      nodes {
        id name owner { id } visibility isFork stargazerCount
        defaultBranchRef {
          target {
            ... on Commit {
              history(first:1, author:{id:$author}, since:$since, until:$until) { totalCount }
            }
          }
        }
        languages(first:50, orderBy:{field:SIZE, direction:DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def fetch_page(cursor=None):
    args = ["gh", "api", "graphql", "-f", "query="+query,
            "-f", "author="+ACCOUNT_ID, "-f", "since="+start.isoformat(),
            "-f", "until="+end.isoformat(), "-f", "fromDate="+start.isoformat(),
            "-f", "toDate="+end.isoformat()]
    if cursor:
        args += ["-f", "after="+cursor]
    response = json.loads(subprocess.check_output(args))
    if response.get("errors"):
        raise ValueError("Incomplete GitHub response")
    user = response["data"]["user"]
    if user["id"] != ACCOUNT_ID:
        raise ValueError("Unexpected profile owner")
    return user


def collect_stats():
    user = fetch_page()
    repos = user["repositories"]
    page = repos
    while page["pageInfo"]["hasNextPage"]:
        cursor = page["pageInfo"]["endCursor"]
        if not cursor:
            raise ValueError("Missing GitHub repository cursor")
        page = fetch_page(cursor)["repositories"]
        repos["nodes"].extend(page["nodes"])

    nodes = repos["nodes"]
    if len(nodes) != repos["totalCount"] or len({r["id"] for r in nodes}) != len(nodes):
        raise ValueError("Repository list changed during refresh")

    # Include public open-source contributions credited by GitHub. A new push
    # can reach the default branch before the contribution calendar catches up.
    activity = user["contributionsCollection"]
    by_repo = {
        entry["repository"]["id"]: entry["contributions"]["totalCount"]
        for entry in user["annual"]["commitContributionsByRepository"]
        if entry["repository"]["visibility"] == "PUBLIC"
    }
    for repo in nodes:
        if repo["visibility"] != "PUBLIC" or repo["owner"]["id"] != ACCOUNT_ID:
            raise ValueError("Unexpected repository visibility or ownership")
        branch = repo["defaultBranchRef"]
        if branch and not repo["isFork"]:
            count = branch["target"]["history"]["totalCount"]
            by_repo[repo["id"]] = max(count, by_repo.get(repo["id"], 0))
    activity["totalCommitContributions"] = sum(by_repo.values())
    return user


def profile_calendar(fallback):
    """Match the public past-year graph when it differs from the API calendar."""
    try:
        page = subprocess.check_output([
            "curl", "--fail", "--silent", "--show-error", "--max-time", "10",
            "https://github.com/users/abhi0874/contributions",
        ]).decode("utf-8")
        # The graph's tooltips identify the day and week of each cell.
        entries = re.findall(
            r'for="contribution-day-component-(\d+)-(\d+)"[^>]*>(No|[\d,]+) contributions? on ',
            page,
        )
        heading = re.search(r'([\d,]+)\s+contributions?\s+in the last year', page)
        if not heading or not 365 <= len(entries) <= 371:
            raise ValueError("Incomplete public calendar")
        days = sorted((int(week), int(day), int(count.replace("No", "0").replace(",", "")))
                      for day, week, count in entries)
        if any(week * 7 + day != i for i, (week, day, _) in enumerate(days)):
            raise ValueError("Missing or duplicate calendar cells")
        total = sum(count for _, _, count in days)
        if total != int(heading[1].replace(",", "")):
            raise ValueError("Calendar total mismatch")
        weeks = [{"contributionDays": [{"contributionCount": count} for _, _, count in days[i:i+7]]}
                 for i in range(0, len(days), 7)]
        return {"weeks": weeks, "totalContributions": total}
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Using the GitHub API calendar: {error}")
        return fallback


user = collect_stats()
calendar = profile_calendar(user["contributionsCollection"]["contributionCalendar"])
repos = user["repositories"]
stars = sum(repo["stargazerCount"] for repo in repos["nodes"])
rng = random.Random(187)
svg = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="500" viewBox="0 0 1080 500">
<defs><linearGradient id="sky" x2="1" y2=".4"><stop stop-color="#102528"/><stop offset="1" stop-color="#0e1013"/></linearGradient>
<style>text{font-family:Arial,sans-serif;font-weight:700;fill:#fff}.label{font-size:22px;fill:#c4d1d1}
@keyframes glow{50%{opacity:.23}}@media(prefers-reduced-motion:no-preference){.light{animation:glow 2.6s infinite}}</style></defs>
<rect x="1" y="1" rx="22" width="1078" height="498" fill="url(#sky)"/>''']
for _ in range(125):
    svg.append(f'<circle cx="{rng.randrange(12,1068)}" cy="{rng.randrange(22,478)}" r="{rng.choice([.7,1.5])}" fill="#7e9ea5"/>')
svg.append('<text x="43" y="60" font-size="36">Contribution City</text>')
stats = [(calendar['totalContributions'],'contributions in a year'), (repos['totalCount'],'public repos'), (stars,'stars earned')]
for x,(n,title) in zip([46,340,539],stats):
    svg.append(f'<text x="{x}" y="127" font-size="47" style="fill:#61f6e7">{n}</text><text class="label" x="{x}" y="159">{title}</text>')

def face(points, fill):
    coords = ' '.join(f'{x},{y}' for x,y in points)
    svg.append(f'<polygon points="{coords}" fill="{fill}"/>')

weeks = calendar['weeks'][-26:]
for row in range(7):
    for index, week in reversed(list(enumerate(weeks))):
        if row >= len(week["contributionDays"]):
            continue
        n = week["contributionDays"][row]["contributionCount"]
        x = 45 + 34*index + row*23
        y = 346 - 5*index + row*18
        h = 5 if not n else min(171, int(20+35*math.sqrt(n)), y-199 if x<700 else 171)
        top = y-h
        roof, left, right = ('#33494e','#27373e','#162429')
        if n:
            roof,left,right = ('#62f9e6','#21898c','#175475') if n<4 else ('#ffd389','#be7437','#744427')
        face([(x-26,top-6),(x-5,top+10),(x-5,y+10),(x-26,y-6)],left)
        face([(x-5,top+10),(x+26,top+6),(x+26,y+6),(x-5,y+10)],right)
        face([(x-26,top-6),(x+5,top-10),(x+26,top+6),(x-5,top+10)],roof)
        if n:
            for dy in range(16,h,10):
                for dx in range(0,24,7):
                    shade = rng.choice([roof,roof,right,'#ffe598'])
                    svg.append(f'<rect x="{x+dx}" y="{top+dy-dx//7}" width="4" height="4" fill="{shade}"/>')
            if n>=4:
                svg.append(f'<path stroke="#ffdb93" d="M{x} {top}v-16"/><circle class="light" cx="{x}" cy="{top-16}" r="4" fill="#ffb451"/>')
svg.append('<text class="label" x="1036" y="462" text-anchor="end">26 weeks · One tower per active day</text></svg>')
Path('assets/city.svg').write_text('\n'.join(svg)+'\n')

# Give every active day a stop on a continuous route through the yearly grid.

weeks = calendar["weeks"]
active = []
tiles = []
for i, week in enumerate(weeks):
    for j, day in enumerate(week["contributionDays"]):
        count = day["contributionCount"]
        x, y = 10 + 20*i, 14 + 20*j
        color = '#223136'
        if count:
            active.append((i, j))
            color = ['#237a78','#42b6aa','#58efdf','#ffd183'][min(count,4)-1]
        tiles.append(f'<rect x="{x}" y="{y}" width="15" height="15" rx="3" fill="{color}"/>')

route = [(0, 3)]
for i, j in active + [(len(weeks)-1,3)]:
    a,b = route[-1]
    while a != i or b != j:
        if a != i:
            a += 1
        else:
            b += 1 if j > b else -1
        route.append((a,b))
line = ' '.join(f'{17+20*i},{21+20*j}' for i,j in route)
length = 20 * (len(route) - 1)
snake = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {len(weeks)*20+15} 164">
<rect width="100%" height="100%" rx="14" fill="#0c1418"/>
{''.join(tiles)}
<style>
@keyframes follow {{from {{stroke-dashoffset:120}} to {{stroke-dashoffset:-{length+120}}}}}
@media(prefers-reduced-motion:no-preference) {{.snake{{animation:follow {max(10,length/134):.2f}s linear infinite}}}}
</style>'''
for part in range(6,-1,-1):
    snake += f'<polyline points="{line}" fill="none" stroke="#ffcd78" stroke-opacity="{1-.1*part:.1f}" stroke-width="{14-part}" stroke-linecap="round" stroke-dasharray="1 {length+400}" stroke-dashoffset="{part*20}" class="snake" style="animation-delay:{part*.15}s"/>'
snake += '</svg>'
Path('assets/snake.svg').write_text(snake+'\n')

# Build the milestones from the same calendar as the skyline.
best_day = max((day["contributionCount"] for week in weeks for day in week["contributionDays"]), default=0)
print(f"Best day: {best_day} contributions | Active days: {len(active)}")
since = datetime.fromisoformat(user['createdAt'].replace('Z','+00:00'))
font = Path('scripts/pixel.woff2').read_bytes()
panel = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 376" width="1080" height="376">
<style>@font-face{{font-family:Arcade;src:url(data:font/woff2;base64,{b64encode(font).decode()}) format("woff2")}}
text{{font-family:Arial,sans-serif;fill:#f7f9fc;font-weight:700}}
@keyframes win{{0%,100%{{opacity:.5}}8%,96%{{opacity:1}}}}
@keyframes flash{{50%{{opacity:.36}}}}
@media(prefers-reduced-motion:no-preference){{.spark{{animation:flash 2.4s infinite}}.badge{{animation:win 9s ease-out infinite}}}}</style>
<rect width="1080" height="376" rx="23" fill="#101719"/>
<text x="40" y="58" style="font:21px Arcade,monospace;fill:#ffd389">TROPHY ROOM</text>
<text x="1040" y="57" text-anchor="end" font-size="23" style="fill:#bbc9c8">GitHub milestones</text>'''
items = [
    ('Joined GitHub',since.strftime('%b %Y'),'#8ecaff','M6 4v6m12-6v6M3 12h18M3 7h18v15H3Z'),
    ('Public repos',repos['totalCount'],'#61f6e7','M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10'),
    ('Stars earned',stars,'#ffd389','M12 2l3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z'),
    ('Active days',len(active),'#99e4ab','M2 14h5l3-9 4 15 3-9 2 3h3'),
    ('Best day',f'{best_day} contributions','#fc957c','M6 3h12v6a6 6 0 0 1-12 0ZM6 5H2v2q0 5 6 5M18 5h4v2q0 5-6 5M12 15v6M7 21h10'),
    ('Next milestone',str((stars//25+1)*25)+' stars','#ffcf89','M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 4v3')
]
for i,(name,value,c,icon) in enumerate(items):
    x=33+i%3*342
    y=90+i//3*120
    size = 24 if len(str(value))>11 else 31
    panel+=f'''<g class="badge" style="animation-delay:{i*.25}s" transform="translate({x},{y})">
    <rect width="328" height="107" rx="14" fill="{c}" fill-opacity=".05" stroke="{c}" stroke-opacity=".45"/>
    <circle cx="55" cy="54" r="33" fill="none" stroke="{c}" stroke-width="2" class="spark" style="animation-delay:-{i*.35}s"/>
    <path d="{icon}" transform="translate(35 34) scale(1.65)" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>
    <text x="104" y="42" font-size="23" style="fill:{c}">{name}</text><text x="104" y="79" font-size="{size}">{value}</text></g>'''
panel += '<text x="540" y="355" text-anchor="middle" font-size="20" style="fill:#c4d1d1">Active days and best day cover the past 12 months.</text></svg>'
Path("assets/trophies.svg").write_text(panel+'\n')

# The card order follows the README, independently of GitHub's pin order.
projects = [
    "DocRAG", "long-horizon-agent-harness", "guardrail",
    "text-to-sql-engine", "resolveflow-ai", "VeloceWay-AI-Travel-Planner",
]
counts = {repo["name"]: repo["stargazerCount"] for repo in repos["nodes"]}
for index, project in enumerate(projects):
    if project not in counts:
        continue
    card = Path(f"assets/cart{index}.svg")
    updated, matches = re.subn(
        r'(?<=id="stars">)\d+(?=</text>)', str(counts[project]), card.read_text()
    )
    if matches != 1:
        raise ValueError(f"Expected one star count in {card}")
    card.write_text(updated)

# Use GitHub's language bytes for the projects shown in the cards.
languages = Counter()
for repo in repos["nodes"]:
    if repo["name"] in projects:
        for edge in repo["languages"]["edges"]:
            languages[edge["node"]["name"]] += edge["size"]
total = sum(languages.values())
shares = languages.most_common(4)
remainder = total - sum(count for _, count in shares)
if remainder:
    shares.append(("Other", remainder))

panel = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 386" width="1080" height="386">
<style>text{font-family:Arial,sans-serif;fill:#f1f7f7;font-size:23px;font-weight:600}
.title{font-size:29px}.caption{font-size:20px;fill:#c4d1d1;font-weight:400}</style>
<rect width="1080" height="386" rx="23" fill="#101719"/>
<path d="M540 36V350" stroke="#354548"/>
<text class="title" x="35" y="53">Languages</text>
<text class="title" x="577" y="53">GitHub activity</text>''']
if not shares:
    panel.append('<text x="35" y="110">No language data available</text>')
offset = 0
palette = ['#61f6e7','#ffd389','#8ecaff','#fc957c','#95aaa9']
for index,(label,size) in enumerate(shares):
    fraction = size / total
    color = palette[index]
    y = 109+index*46
    panel.append(f'''<circle cx="145" cy="201" r="87" fill="none" stroke="{color}" stroke-width="32"
        transform="rotate(-90 145 201)" pathLength="100" stroke-dasharray="{fraction*100:.5f} 100"
        stroke-dashoffset="{-offset:.5f}"/>
    <circle cx="283" cy="{y-8}" r="7" fill="{color}"/>
    <text x="301" y="{y}">{escape(label)}</text>
    <text x="510" y="{y}" text-anchor="end">{fraction:.1%}</text>''')
    offset += fraction * 100

activity = user['contributionsCollection']
metrics = [
    ('Commits', 'totalCommitContributions'), ('Issues','totalIssueContributions'),
    ('PRs','totalPullRequestContributions'), ('Reviews','totalPullRequestReviewContributions'),
    ('Repos','totalRepositoryContributions')
]
values = [activity[key] for _,key in metrics]
maximum = math.log1p(max(values + [1]))
def point(index, radius):
    angle = 2*math.pi*index/5
    return f'{810+radius*math.sin(angle):.2f},{204-radius*math.cos(angle):.2f}'

for radius in [25,50,75,100]:
    polygon = ' '.join(point(i,radius) for i in range(5))
    panel.append(f'<polygon points="{polygon}" fill="none" stroke="#52666c" stroke-dasharray="4 4"/>')
for i, (label,_) in enumerate(metrics):
    x,y,anchor = [(810,89,"middle"),(920,179,"start"),(883,307,"start"),
                  (739,307,"end"),(700,179,"end")][i]
    panel.append(f'<path d="M810 204L{point(i,100)}" stroke="#405158"/>')
    panel.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}">{label} {values[i]}</text>')
points = ' '.join(point(i, 100*math.log1p(n)/maximum) for i,n in enumerate(values))
panel.append(f'<polygon points="{points}" stroke="#ffd389" stroke-width="4" fill="#ffd389" fill-opacity=".35"/>')
panel.append('''<text x="35" y="358" class="caption">Featured projects by code size</text>
<text x="577" y="358" class="caption">Past 12 months · Log scale</text></svg>''')
Path('assets/activity.svg').write_text('\n'.join(panel)+'\n')


def update_about_card(filename, x, y, width, label_size):
    """Keep the finished number visible if the viewer disables animation."""
    metrics = [
        ("GitHub since", since.year),
        ("Public repos", repos["totalCount"]),
        ("Stars earned", stars),
        ("Commits · 1 yr", user["contributionsCollection"]["totalCommitContributions"]),
    ]
    parts = ["<!-- statistics -->"]
    for index, (label, number) in enumerate(metrics):
        left = x + index * (width + 10)
        middle = width / 2
        parts.append(f'<g transform="translate({left} {y})">')
        parts.append(f'<rect width="{width}" height="96" rx="13" fill="#0b1317" stroke="#314244"/>')
        parts.append(f'<text x="{middle}" y="29" fill="#c4d1d1" font-family="G,sans-serif" '
                     f'font-size="{label_size}" text-anchor="middle">{label}</text>')
        parts.append(f'<clipPath id="value{index}"><rect y="39" width="{width}" height="48"/></clipPath>')
        parts.append(f'<g clip-path="url(#value{index})">')
        if index == 0:
            numbers = [number]
            parts.append('<g>')
        else:
            numbers = [round(number * (1 - (1 - step / 8) ** 2)) for step in range(9)]
            parts.append('<g class="digits">')
        for step, value in enumerate(reversed(numbers)):
            parts.append(f'<text x="{middle}" y="{76 - 48*step}" fill="#faf8f1" '
                         f'font-family="G,sans-serif" font-size="41" text-anchor="middle">{value}</text>')
        parts.append('</g></g></g>')
    parts.append("<!-- /statistics -->")
    path = Path("assets", filename)
    original = path.read_text()
    updated, count = re.subn("<!-- statistics -->.*?<!-- /statistics -->",
                             "\n".join(parts), original, flags=re.DOTALL)
    if count != 1:
        raise ValueError(f"Expected one statistics section in {filename}")
    if updated != original:
        path.write_text(updated)


update_about_card("about.svg", x=352, y=290, width=166, label_size=19)
update_about_card("about-mobile.svg", x=31, y=505, width=159, label_size=21)


# Some browsers ignore reduced-motion media queries inside embedded SVG images.
# Serve explicit stills through the README picture elements instead.
for artwork in ("chalkboard", "about", "about-mobile"):
    animated = Path("assets", f"{artwork}.svg").read_text()
    still = animated.replace("</defs>", "<style>*{animation:none!important}</style></defs>", 1)
    Path("assets", f"{artwork}-still.svg").write_text(still)


# Keep the original SVGs as editable templates. New URLs prevent a cached
# About card from showing old numbers after the workflow has committed.
readme = Path("README.md")
markdown = readme.read_text()
folder = Path("assets/counters")
folder.mkdir(exist_ok=True)
commits = user["contributionsCollection"]["totalCommitContributions"]
version = f'{repos["totalCount"]}-{stars}-{commits}'
for stem in ("about", "about-mobile", "about-still", "about-mobile-still"):
    image = folder / f"{stem}-{version}.svg"
    image.write_bytes(Path("assets", stem + ".svg").read_bytes())
    pattern = rf'"\./assets/(?:{stem}|counters/{stem}-\d+-\d+-\d+)\.svg"'
    markdown, matches = re.subn(pattern, f'"./{image.as_posix()}"', markdown)
    if matches != 1:
        raise ValueError(f"Expected one About link for {stem}")
    for old in folder.glob(f"{stem}-*.svg"):
        if old != image and re.fullmatch(rf"{stem}-\d+-\d+-\d+\.svg", old.name):
            old.unlink()
# Refresh the trophy URL when its visible values change.
trophy = folder / f"trophies-{repos['totalCount']}-{stars}-{len(active)}-{best_day}.svg"
trophy.write_bytes(Path("assets/trophies.svg").read_bytes())
markdown, matches = re.subn(r'"\./assets/(?:trophies|counters/trophies-\d+-\d+-\d+-\d+)\.svg"',
                            f'"./{trophy.as_posix()}"', markdown)
if matches != 1:
    raise ValueError("Expected one trophy link")
for old in folder.glob("trophies-*.svg"):
    if old != trophy and re.fullmatch(r"trophies-\d+-\d+-\d+-\d+\.svg", old.name):
        old.unlink()
readme.write_text(markdown)
print(f"Public repos {repos['totalCount']} | Stars earned {stars} | Public commits in 365 days {commits}")
