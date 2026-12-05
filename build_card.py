import base64
import json
import os
import urllib.request
from pathlib import Path

GIF_PATH = Path("yunogasai_small.gif")
OUT_PATH = Path("profile_card.svg")
LEFT_COLS = 50
RIGHT_COLS = 68

USERNAME = os.getenv("GITHUB_USERNAME") or os.getenv("GITHUB_REPOSITORY_OWNER") or "firesoup"
TOKEN = os.getenv("GITHUB_TOKEN", "")

STYLES = {
    "user":      ("#ff2a4b", "700"),
    "host":      ("#f59e0b", "700"),
    "at":        ("#71717a", "400"),
    "bullet":    ("#e11d48", "700"),
    "key":       ("#fb7185", "700"),
    "val":       ("#e4e4e7", "400"),
    "hi":        ("#ffffff", "700"),
    "red":       ("#fda4af", "400"),
    "amber":     ("#fbbf24", "400"),
    "hobby":     ("#c084fc", "400"),
    "green":     ("#3fb950", "400"),
    "del_red":   ("#f85149", "400"),
    "dim":       ("#71717a", "400"),
    "dot":       ("#3f3f46", "400"),
    "dash":      ("#4c101d", "400"),
    "sec_amber": ("#f59e0b", "700"),
    "sec_red":   ("#ff2a4b", "700"),
}

def gql(query: str, variables: dict) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "firesoup-profile-card",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]

def fetch_github_stats(username: str) -> dict[str, str]:
    if not TOKEN:
        print("No GITHUB_TOKEN set — keeping stats as NA.")
        return {"repos": "NA", "commits": "NA", "added": "NA", "deleted": "NA"}

    base = gql(
        """
        query($login: String!) {
          user(login: $login) {
            id
            repositories(ownerAffiliations: OWNER) { totalCount }
            contributionsCollection { contributionYears }
          }
        }
        """,
        {"login": username},
    )["user"]

    user_id = base["id"]
    repos_count = base["repositories"]["totalCount"]
    years = base["contributionsCollection"]["contributionYears"]

    # Lifetime commits across all active years
    commits = 0
    for y in years:
        col = gql(
            """
            query($login: String!, $from: DateTime!, $to: DateTime!) {
              user(login: $login) {
                contributionsCollection(from: $from, to: $to) {
                  totalCommitContributions
                  restrictedContributionsCount
                }
              }
            }
            """,
            {"login": username, "from": f"{y}-01-01T00:00:00Z", "to": f"{y}-12-31T23:59:59Z"},
        )["user"]["contributionsCollection"]
        commits += col["totalCommitContributions"] + col["restrictedContributionsCount"]

    # Collect non-fork repos you own or collaborate on
    repo_list = []
    cursor = None
    while True:
        page = gql(
            """
            query($login: String!, $cursor: String) {
              user(login: $login) {
                repositories(
                  first: 100,
                  ownerAffiliations: [OWNER, COLLABORATOR],
                  isFork: false,
                  after: $cursor
                ) {
                  nodes {
                    name
                    isPrivate
                    owner { login }
                  }
                  pageInfo { hasNextPage endCursor }
                }
              }
            }
            """,
            {"login": username, "cursor": cursor},
        )["user"]["repositories"]
        repo_list.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    # Sum lines written (+) and deleted (-) from commits authored by your account
    added, deleted = 0, 0
    skipped_private = 0
    for r in repo_list:
        owner, name = r["owner"]["login"], r["name"]
        c_cursor = None
        try:
            while True:
                repo_data = gql(
                    """
                    query($owner: String!, $name: String!, $userId: ID!, $cursor: String) {
                      repository(owner: $owner, name: $name) {
                        defaultBranchRef {
                          target {
                            ... on Commit {
                              history(first: 100, after: $cursor, author: { id: $userId }) {
                                nodes {
                                  additions
                                  deletions
                                }
                                pageInfo { hasNextPage endCursor }
                              }
                            }
                          }
                        }
                      }
                    }
                    """,
                    {"owner": owner, "name": name, "userId": user_id, "cursor": c_cursor},
                )["repository"]

                branch = (repo_data or {}).get("defaultBranchRef")
                history = ((branch or {}).get("target") or {}).get("history")
                if not history:
                    break

                for node in history["nodes"]:
                    added += node["additions"]
                    deleted += node["deletions"]

                if not history["pageInfo"]["hasNextPage"]:
                    break
                c_cursor = history["pageInfo"]["endCursor"]
        except Exception as exc:
            if r["isPrivate"]:
                skipped_private += 1
            print(f"Skipped LoC for {owner}/{name}: {exc}")

    if skipped_private:
        print(
            f"Note: Skipped {skipped_private} private repo(s). "
            "Enable Contents: Read-only on PROFILE_TOKEN to include private LoC."
        )

    return {
        "repos": f"{repos_count:,}",
        "commits": f"{commits:,}",
        "added": f"+{added:,}",
        "deleted": f"-{deleted:,}",
    }

def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def tspan(text: str, style: str) -> str:
    color, weight = STYLES[style]
    w_attr = f' font-weight="{weight}"' if weight != "400" else ""
    return f'<tspan fill="{color}"{w_attr}>{esc(text)}</tspan>'

def header(y: int, parts: list[tuple[str, str]], cols: int) -> str:
    used = sum(len(t) for t, _ in parts) + 1
    dashes = "-" * max(2, cols - used)
    body = "".join(tspan(t, s) for t, s in parts) + tspan(" " + dashes, "dash")
    return f'    <text y="{y}" xml:space="preserve">{body}</text>'

def row(y: int, key: str, values: list[tuple[str, str]], cols: int) -> str:
    val_len = sum(len(t) for t, _ in values)
    dots = "." * max(2, cols - (2 + len(key) + 2 + val_len))
    body = (
        tspan(". ", "bullet")
        + tspan(key, "key")
        + tspan(f" {dots} ", "dot")
        + "".join(tspan(t, s) for t, s in values)
    )
    return f'    <text y="{y}" xml:space="preserve">{body}</text>'

def spacer(y: int) -> str:
    return f'    <text y="{y}" xml:space="preserve">{tspan(".", "dot")}</text>'

stats = fetch_github_stats(USERNAME)

left_lines = [
    header(0,  [("- ", "dash"), ("GitHub Stats", "sec_red")], LEFT_COLS),
    row(20,    "Repos:",         [(stats["repos"],   "dim" if stats["repos"]   == "NA" else "val")],     LEFT_COLS),
    row(39,    "Commits:",       [(stats["commits"], "dim" if stats["commits"] == "NA" else "val")],     LEFT_COLS),
    row(58,    "Lines Written:", [(stats["added"],   "dim" if stats["added"]   == "NA" else "green")],   LEFT_COLS),
    row(77,    "Lines Deleted:", [(stats["deleted"], "dim" if stats["deleted"] == "NA" else "del_red")], LEFT_COLS),
]

right_lines = [
    header(0,  [("firesoup", "user"), ("@", "at"), ("github", "host")], RIGHT_COLS),
    row(21,    "OS:", [("Linux Mint 21.2 ", "val"), ("/ ", "dim"), ("Kali Linux ", "red"), ("/ ", "dim"), ("Windows 11", "val")], RIGHT_COLS),
    row(40,    "Uptime:", [("Year 2 CS (Network Engineering)", "val")], RIGHT_COLS),
    row(59,    "Host:", [("Kota Kinabalu, Malaysia", "val")], RIGHT_COLS),
    row(78,    "Kernel:", [("Network Engineering, Cybersec & Software Dev", "hi")], RIGHT_COLS),
    row(97,    "Shell:", [("Bash, Zsh, PowerShell, ", "val"), ("Huawei/Cisco CLI", "amber")], RIGHT_COLS),
    row(116,   "IDE:", [("VSCode, Antigravity IDE, ", "val"), ("Atom (RIP)", "dim")], RIGHT_COLS),
    row(135,   "Focus:", [("NetSec, CTFs, Reverse Engineering, Web & App Dev", "val")], RIGHT_COLS),
    row(154,   "Arsenal:", [("Kali, Ghidra, ", "red"), ("Cheat Engine, ", "hobby"), ("Wireshark, Nmap, eNSP, Git", "val")], RIGHT_COLS),
    row(173,   "Languages.Programming:", [("C++, Java, Python, JavaScript, Bash", "amber")], RIGHT_COLS),
    row(192,   "Languages.Computer:", [("HTML, CSS, SQL, JSON", "val")], RIGHT_COLS),
    row(211,   "Languages.Real:", [("English, Malay", "val")], RIGHT_COLS),
    row(230,   "Hobbies:", [("CTFs, Games, Anime", "val")], RIGHT_COLS),
    row(249,   "Interests:", [("Self-Hosting, Hardware/Firmware, ", "val"), ("AI & UI/UX", "amber")], RIGHT_COLS),
    spacer(268),
    header(287, [("- ", "dash"), ("Contact", "sec_amber")], RIGHT_COLS),
    row(307,   "Email:", [("austineten301@gmail.com", "amber")], RIGHT_COLS),
    row(326,   "LinkedIn:", [("Austine Marcel", "val")], RIGHT_COLS),
]

b64 = base64.b64encode(GIF_PATH.read_bytes()).decode("ascii")

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="996" height="420" viewBox="0 0 996 420">
  <defs>
    <linearGradient id="crimsonBar" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#450a0a"/>
      <stop offset="30%" stop-color="#e11d48"/>
      <stop offset="70%" stop-color="#ff2a4b"/>
      <stop offset="100%" stop-color="#f59e0b"/>
    </linearGradient>
    <radialGradient id="ambientGlow" cx="72%" cy="0%" r="65%">
      <stop offset="0%" stop-color="#e11d48" stop-opacity="0.11"/>
      <stop offset="100%" stop-color="#000000" stop-opacity="0"/>
    </radialGradient>
    <style>
      text {{
        font-family: 'JetBrains Mono', 'Fira Code', Consolas, 'Liberation Mono', Menlo, monospace;
        font-size: 13px;
        white-space: pre;
      }}
      @keyframes blink {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0; }}
      }}
      .cursor {{ animation: blink 1.1s step-end infinite; }}
    </style>
  </defs>

  <!-- Unified pitch-black card with crimson-amber accent border -->
  <rect x="0.5" y="0.5" width="995" height="419" rx="14" fill="#000000" stroke="#2d0a12" stroke-width="1"/>
  <rect x="1" y="1" width="994" height="418" rx="13" fill="url(#ambientGlow)"/>
  <rect x="14" y="1" width="968" height="2" rx="1" fill="url(#crimsonBar)"/>

  <!-- Left top: 16:9 Animated Yuno ASCII GIF -->
  <image
    x="24" y="25" width="390" height="220"
    preserveAspectRatio="xMidYMid meet"
    href="data:image/gif;base64,{b64}"
  />

  <!-- Left bottom: 50-char GitHub Stats block (exact width of GIF) -->
  <g transform="translate(24, 285)">
{chr(10).join(left_lines)}
  </g>

  <!-- Right panel: 68-char color-coded neofetch block -->
  <g transform="translate(442, 36)">
{chr(10).join(right_lines)}
  </g>

  <!-- Bottom footer: Prompt on left, Yuno palette swatches flush right -->
  <text x="24" y="396" fill="#71717a" xml:space="preserve">firesoup@github:~$</text>
  <rect x="172" y="384" width="8" height="14" rx="1" fill="#ff2a4b" class="cursor"/>

  <rect x="808" y="385" width="18" height="12" rx="2" fill="#18181b" stroke="#27272a"/>
  <rect x="829" y="385" width="18" height="12" rx="2" fill="#450a0a"/>
  <rect x="850" y="385" width="18" height="12" rx="2" fill="#9f1239"/>
  <rect x="871" y="385" width="18" height="12" rx="2" fill="#e11d48"/>
  <rect x="892" y="385" width="18" height="12" rx="2" fill="#ff2a4b"/>
  <rect x="913" y="385" width="18" height="12" rx="2" fill="#ea580c"/>
  <rect x="934" y="385" width="18" height="12" rx="2" fill="#f59e0b"/>
  <rect x="955" y="385" width="18" height="12" rx="2" fill="#e4e4e7"/>
</svg>
"""

OUT_PATH.write_text(svg, encoding="utf-8")
print(f"Generated {OUT_PATH} ({OUT_PATH.stat().st_size / (1024 * 1024):.2f} MB) | Stats: {stats}")
