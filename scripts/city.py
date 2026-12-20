"""Render the profile skyline from GitHub's contribution calendar."""
import json
import math
from pathlib import Path
import random
import subprocess

query = """
{user(login:"abhi0874") {
  createdAt
  contributionsCollection {
    contributionCalendar {totalContributions weeks {contributionDays {contributionCount}}}
  }
  repositories(privacy:PUBLIC, ownerAffiliations:OWNER, first:100) {
    totalCount nodes {stargazerCount}
  }
}}
"""
user = json.loads(subprocess.check_output(["gh", "api", "graphql", "-f", "query="+query]))["data"]["user"]
calendar = user["contributionsCollection"]["contributionCalendar"]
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
from base64 import b64encode
from datetime import datetime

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
since = datetime.fromisoformat(user['createdAt'].replace('Z','+00:00'))
font = Path('scripts/pixel.woff2').read_bytes()
panel = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 376" width="1080" height="376">
<style>@font-face{{font-family:Arcade;src:url(data:font/woff2;base64,{b64encode(font).decode()}) format("woff2")}}
text{{font-family:Arial,sans-serif;fill:#f7f9fc;font-weight:700}}
@keyframes flash{{50%{{opacity:.36}}}}
@media(prefers-reduced-motion:no-preference){{.spark{{animation:flash 2.4s infinite}}}}</style>
<rect width="1080" height="376" rx="23" fill="#101719"/>
<text x="40" y="58" style="font:21px Arcade,monospace;fill:#ffd389">TROPHY ROOM</text>
<text x="1040" y="57" text-anchor="end" font-size="23" style="fill:#bbc9c8">GitHub milestones</text>'''
items = [
    ('Joined GitHub',since.strftime('%b %Y'),'#8ecaff','M6 4v6m12-6v6M3 12h18M3 7h18v15H3Z'),
    ('Public repos',repos['totalCount'],'#61f6e7','M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10'),
    ('Stars earned',stars,'#ffd389','M12 2l3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1Z'),
    ('Active days',len(active),'#99e4ab','M2 14h5l3-9 4 15 3-9 2 3h3'),
    ('Best day',str(max((d["contributionCount"] for w in weeks for d in w["contributionDays"]),default=0))+' contributions','#fc957c','M6 3h12v6a6 6 0 0 1-12 0ZM6 5H2v2q0 5 6 5M18 5h4v2q0 5-6 5M12 15v6M7 21h10'),
    ('Next milestone',str((stars//25+1)*25)+' stars','#ffcf89','M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 4v3')
]
for i,(name,value,c,icon) in enumerate(items):
    x=33+i%3*342
    y=90+i//3*120
    size = 24 if len(str(value))>11 else 31
    panel+=f'''<g transform="translate({x},{y})">
    <rect width="328" height="107" rx="14" fill="{c}" fill-opacity=".05" stroke="{c}" stroke-opacity=".45"/>
    <circle cx="55" cy="54" r="33" fill="none" stroke="{c}" stroke-width="2" class="spark" style="animation-delay:-{i*.35}s"/>
    <path d="{icon}" transform="translate(35 34) scale(1.65)" fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>
    <text x="104" y="42" font-size="23" style="fill:{c}">{name}</text><text x="104" y="79" font-size="{size}">{value}</text></g>'''
panel += '<text x="540" y="355" text-anchor="middle" font-size="20" style="fill:#c4d1d1">Active days and best day cover the past 12 months.</text></svg>'
Path("assets/trophies.svg").write_text(panel+'\n')
