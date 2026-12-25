import base64
import json
import os
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
GIF_PATH = BASE_DIR / "yunogasai_small.gif"
OUT_PATH = BASE_DIR / "profile_card.svg"
USERNAME = os.getenv("GITHUB_USERNAME") or os.getenv("GITHUB_REPOSITORY_OWNER") or "firesoup"
TOKEN = os.getenv("GITHUB_TOKEN", "")
SAMPLE_STATS = {"repos": "8", "commits": "108", "added": "+12,450", "deleted": "-3,210"}

PROFILE = {
    "OS": "Linux Mint / Kali / Windows 11",
    "Host": "Malaysia (UTC+8)",
    "Kernel": "CS (Network Engineering)",
    "Focus": "NetSec, Reverse Engineering, Web & App Dev",
    "Shell": "Bash, Zsh, PowerShell",
    "Net": "Wireshark, Nmap, eNSP, Huawei/Cisco CLI",
    "Tools": "Ghidra, Cheat Engine, VSCode, Antigravity, Git",
    "Languages": "C++, Java, Python, JS, HTML/CSS, SQL",
    "Interests": "Self-Hosting, Hardware/Firmware, AI & UI/UX",
    "Hobbies": "CTFs, Games, Anime",
}

HIGHLIGHTS = {
    "red": ["Kali", "Ghidra"],
    "hobby": ["Cheat Engine"],
    "amber": ["Bash", "Huawei/Cisco CLI", "C++, Java, Python, JS", "AI & UI/UX"],
    "bold": ["CS (Network Engineering)"],
    "dim": [" / "],
}


def gql(query, **variables):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "firesoup-profile-card",
        },
    )
    # gitHub errors can include private repo names
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.load(response)
    except Exception:
        raise RuntimeError("GitHub request failed.") from None
    if result.get("errors") or not result.get("data"):
        raise RuntimeError("GitHub returned incomplete data.")
    return result["data"]


def repository_lines(repo_id, user_id):
    added = deleted = 0
    cursor = None
    while True:
        repo = gql("""
            query($repoId: ID!, $userId: ID!, $cursor: String) {
              node(id: $repoId) {
                ... on Repository {
                  defaultBranchRef { target {
                    ... on Commit {
                      history(first: 100, after: $cursor, author: {id: $userId}) {
                        nodes { additions deletions author { name user { login } } }
                        pageInfo { hasNextPage endCursor }
                      }
                    }
                  } }
                }
              }
            }
        """, repoId=repo_id, userId=user_id, cursor=cursor)["node"]
        branch = repo["defaultBranchRef"]
        if not branch:
            break

        history = branch["target"]["history"]
        for commit in history["nodes"]:
            author = commit.get("author") or {}
            login = (author.get("user") or {}).get("login") or ""
            name = author.get("name") or ""
            if login.lower().endswith("[bot]") or name.lower().endswith("[bot]"):
                continue
            added += commit["additions"]
            deleted += commit["deletions"]
        if not history["pageInfo"]["hasNextPage"]:
            break
        cursor = history["pageInfo"]["endCursor"]
    return added, deleted


def fetch_github_stats(username):
    if not TOKEN:
        return dict.fromkeys(SAMPLE_STATS, "NA")

    user = gql("""
        query($login: String!) {
          user(login: $login) {
            id
            repositories(ownerAffiliations: OWNER) { totalCount }
            contributionsCollection { contributionYears }
          }
        }
    """, login=username)["user"]

    commits = 0
    for year in user["contributionsCollection"]["contributionYears"]:
        totals = gql("""
            query($login: String!, $start: DateTime!, $end: DateTime!) {
              user(login: $login) {
                contributionsCollection(from: $start, to: $end) {
                  totalCommitContributions restrictedContributionsCount
                }
              }
            }
        """, login=username, start=f"{year}-01-01T00:00:00Z", end=f"{year}-12-31T23:59:59Z")
        year_stats = totals["user"]["contributionsCollection"]
        commits += year_stats["totalCommitContributions"] + year_stats["restrictedContributionsCount"]

    added = deleted = 0
    cursor = None
    while True:
        page = gql("""
            query($login: String!, $cursor: String) {
              user(login: $login) {
                repositories(first: 100, after: $cursor, isFork: false,
                             ownerAffiliations: [OWNER, COLLABORATOR]) {
                  nodes { id isPrivate }
                  pageInfo { hasNextPage endCursor }
                }
              }
            }
        """, login=username, cursor=cursor)["user"]["repositories"]
        for repo in page["nodes"]:
            try:
                plus, minus = repository_lines(repo["id"], user["id"])
                added += plus
                deleted += minus
            except (RuntimeError, KeyError, TypeError):
                private = not repo or repo.get("isPrivate", True)
                print("Skipped private repo." if private else "Skipped public repo.")
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    return {
        "repos": f"{user['repositories']['totalCount']:,}",
        "commits": f"{commits:,}",
        "added": f"+{added:,}",
        "deleted": f"-{deleted:,}",
    }


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def highlight(value):
    text = esc(value)
    for style, phrases in HIGHLIGHTS.items():
        for phrase in phrases:
            word = esc(phrase)
            text = text.replace(word, f'<tspan class="{style}">{word}</tspan>')
    return text


def stat(x, y, right, label, value, style="bold"):
    cells = len(label) + 2 + len(value)
    size = min(15, (right - x) / (0.62 * cells))
    if value == "NA":
        style = "dim"
    return (
        f'<text x="{x}" y="{y}" font-size="{size:.1f}">{label}:'
        f'<tspan x="{right}" text-anchor="end" class="{style}">{value}</tspan></text>'
    )


def diff_bar(stats, width=24):
    if "NA" in (stats["added"], stats["deleted"]):
        return ""
    added = int(stats["added"].replace(",", ""))
    deleted = abs(int(stats["deleted"].replace(",", "")))
    if added + deleted == 0:
        return ""
    plus = round(width * added / (added + deleted))
    if added and deleted:
        plus = max(1, min(width - 1, plus))
    return f'<tspan class="plus">{"+" * plus}</tspan><tspan class="minus">{"-" * (width - plus)}</tspan>'


def render_card(stats, sample=False):
    gif = base64.b64encode(GIF_PATH.read_bytes()).decode("ascii")
    rows = []
    for i, (key, value) in enumerate(PROFILE.items()):
        rows.append(
            f'<text y="{153 + i * 20}"><tspan class="key">{esc(key)}:</tspan>'
            f'<tspan x="109" textLength="{len(value) * 9.25}" lengthAdjust="spacingAndGlyphs">'
            f'{highlight(value)}</tspan></text>'
        )

    colors = [
        "#343640", "#af2841", "#ce534e", "#d59532", "#43846e", "#5670a1", "#9059b0", "#b5b6be",
        "#686a77", "#ff6275", "#fda4af", "#fbbf24", "#8edcba", "#90b8eb", "#c084fc", "#f5f3ee",
    ]
    palette = "".join(
        f'<rect x="{i % 8 * 26}" y="{i // 8 * 13}" width="26" height="13" fill="{color}"/>'
        for i, color in enumerate(colors)
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="452" viewBox="0 0 1000 452"
     role="img" aria-labelledby="title desc" xml:lang="en">
  <title id="title">firesoup's GitHub profile</title>
  <desc id="desc">Linux terminal with animated ASCII art and {"sample " if sample else ""}GitHub stats.</desc>
  <style>
    .desktop {{ font: 13px 'Segoe UI', sans-serif; fill: #e0e3e8; }}
    .terminal {{
      font: 16px 'JetBrains Mono', 'Fira Code', Consolas, 'Liberation Mono', Menlo, monospace;
      font-variant-ligatures: none;
      fill: #e6e5e8;
    }}
    .key, .minus {{ fill: #ff6275; }}
    .key, .red, .hobby, .bold {{ font-weight: bold; }}
    .red {{ fill: #fda4af; }}
    .hobby {{ fill: #c084fc; }}
    .amber {{ fill: #fbbf24; }}
    .bold {{ fill: #fff; }}
    .plus {{ fill: #8edcba; }}
    .dim {{ fill: #a6a9b4; }}
    @keyframes blink {{ 50% {{ opacity: 0; }} }}
    @media (prefers-reduced-motion: no-preference) {{ .cursor {{ animation: blink 1.1s step-end infinite; }} }}
  </style>
  <defs>
    <g id="prompt">
      <path fill="#333740" d="M31 0H68L79 11 68 22H31Z"/>
      <path fill="#cf3049" d="M0 0H33L44 11 33 22H0Z"/>
      <path fill="#fff4e9" d="M17 2C19 7 12 8 14 12Q16 11 16 9C19 13 13 14 18 19C8 18 10 9 13 7Q13 10 14 9Q14 6 17 2M19 19C23 15 17 14 19 10Q21 8 20 5C28 13 25 18 19 19"/>
      <text x="55" y="16" text-anchor="middle" font-weight="bold">~</text>
      <text x="89" y="16" class="amber">$</text>
    </g>
  </defs>

  <rect x=".5" y=".5" width="999" height="451" rx="5" fill="black" stroke="#68717e"/>
  <g class="desktop" aria-hidden="true">
    <path fill="#30353d" d="M1 31V6Q1 1 6 1H994Q999 1 999 6V31Z"/>
    <rect x="11" y="8" width="20" height="16" rx="2" fill="#101216" stroke="#879099"/>
    <path fill="none" stroke="white" stroke-width="1.5" d="M15 12l4 4-4 4M21 19h6"/>
    <text x="500" y="21" text-anchor="middle" font-weight="600" font-size="14">Terminal</text>
    <path fill="none" stroke="#d7dbe1" stroke-width="1.6" d="M917 14l5 5 5-5M945 19l5-5 5 5M974 12l9 9m0-9-9 9"/>
    <rect x="1" y="31" width="998" height="26" fill="#242930"/>
    <text x="14" y="48" xml:space="preserve">File      Edit      View      Terminal      Tabs      Help</text>
    <rect x="988" y="57" width="11" height="389" fill="#16191d"/>
    <rect x="991" y="177" width="5" height="264" rx="2" fill="#60656e"/>
  </g>

  <g class="terminal">
    <use href="#prompt" x="20" y="70"/>
    <text x="129" y="86">screenfetch</text>
    <image x="20" y="110" width="380" height="217" href="data:image/gif;base64,{gif}"/>
    <g transform="translate(433 0)">
      <text y="120" font-size="18" font-weight="bold"><tspan class="key">firesoup</tspan>@<tspan class="amber">github</tspan></text>
      <text y="134" class="dim" font-size="18">---------------</text>
      {"".join(rows)}
      <text y="359" class="amber"><tspan font-weight="bold">Contact →</tspan><tspan x="109" class="dim">Email:</tspan><tspan x="176">austineten301@gmail.com</tspan></text>
      <g transform="translate(0 376)" shape-rendering="crispEdges">{palette}</g>
    </g>
    <g transform="translate(20 0)" class="dim">
      <g fill="black" stroke="#ffc16b" stroke-width="1.6" aria-hidden="true">
        <path fill="none" d="M4 351V357M4 354C4 350 14 354 14 349"/>
        <circle cx="4" cy="348" r="2.3"/><circle cx="4" cy="359" r="2.3"/><circle cx="14" cy="347" r="2.3"/>
      </g>
      <text x="26" y="359" class="amber" font-weight="bold">GitHub Stats</text>
      <text x="380" y="359" text-anchor="end" font-size="15" font-weight="bold" aria-hidden="true">{diff_bar(stats)}</text>
      {stat(0, 380, 134, "Repos", stats["repos"])}
      {stat(0, 401, 134, "Commits", stats["commits"])}
      {stat(156, 380, 380, "Lines Written", stats["added"], "plus")}
      {stat(156, 401, 380, "Lines Deleted", stats["deleted"], "minus")}
    </g>
    <use href="#prompt" x="20" y="417"/>
    <rect class="cursor" x="129" y="420" width="9" height="17" fill="white"/>
  </g>
</svg>
"""


if __name__ == "__main__":
    sample = os.getenv("CARD_SAMPLE_STATS") == "1"
    stats = SAMPLE_STATS if sample else fetch_github_stats(USERNAME)
    OUT_PATH.write_text(render_card(stats, sample), encoding="utf-8")
    print(f"Generated {OUT_PATH.name}" + (" with sample stats." if sample else "."))
