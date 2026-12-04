import base64
import json
import os
import urllib.request
from pathlib import Path

GIF_PATH = Path("yunogasai_small.gif")
OUT_PATH = Path("profile_card.svg")
COLS = 68

# Auto-detects your GitHub username in Actions; change "firesoup" if running locally with a different login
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
        return {"repos": "NA", "commits": "NA"}

    base = gql(
        """
        query($login: String!) {
          user(login: $login) {
            repositories(ownerAffiliations: OWNER) { totalCount }
            contributionsCollection { contributionYears }
          }
        }
        """,
        {"login": username},
    )["user"]

    repos = base["repositories"]["totalCount"]
    years = base["contributionsCollection"]["contributionYears"]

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

    return {"repos": f"{repos:,}", "commits": f"{commits:,}"}

def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def tspan(text: str, style: str) -> str:
    color, weight = STYLES[style]
    w_attr = f' font-weight="{weight}"' if weight != "400" else ""
    return f'<tspan fill="{color}"{w_attr}>{esc(text)}</tspan>'

def header(y: int, parts: list[tuple[str, str]]) -> str:
    used = sum(len(t) for t, _ in parts) + 1
    dashes = "-" * max(2, COLS - used)
    body = "".join(tspan(t, s) for t, s in parts) + tspan(" " + dashes, "dash")
    return f'    <text y="{y}" xml:space="preserve">{body}</text>'

def row(y: int, key: str, values: list[tuple[str, str]]) -> str:
    val_len = sum(len(t) for t, _ in values)
    dots = "." * max(2, COLS - (2 + len(key) + 2 + val_len))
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

lines = [
    header(0,   [("firesoup", "user"), ("@", "at"), ("github", "host")]),
    row(22,     "OS:", [("Linux Mint 21.2 ", "val"), ("/ ", "dim"), ("Kali Linux ", "red"), ("/ ", "dim"), ("Windows 11", "val")]),
    row(42,     "Uptime:", [("Year 2 CS (Network Engineering)", "val")]),
    row(62,     "Host:", [("Kota Kinabalu, Malaysia", "val")]),
    row(82,     "Kernel:", [("Network Engineering, Cybersec & Software Dev", "hi")]),
    row(102,    "Shell:", [("Bash, Zsh, PowerShell, ", "val"), ("Huawei/Cisco CLI", "amber")]),
    row(122,    "IDE:", [("VSCode, Antigravity IDE, ", "val"), ("Atom (RIP)", "dim")]),
    row(142,    "Focus:", [("NetSec, CTFs, Reverse Engineering, Web & App Dev", "val")]),
    row(162,    "Arsenal:", [("Kali, Ghidra, ", "red"), ("Cheat Engine, ", "hobby"), ("Wireshark, Nmap, eNSP, Git", "val")]),
    row(182,    "Languages.Programming:", [("C++, Java, Python, JavaScript, Bash", "amber")]),
    row(202,    "Languages.Computer:", [("HTML, CSS, SQL, JSON", "val")]),
    row(222,    "Languages.Real:", [("English, Malay", "val")]),
    row(242,    "Hobbies:", [("CTFs, Games, Anime", "val")]),
    row(262,    "Interests:", [("Self-Hosting, Hardware/Firmware, ", "val"), ("AI & UI/UX", "amber")]),
    spacer(282),
    header(302, [("- ", "dash"), ("Contact", "sec_amber")]),
    row(322,    "Email:", [("austineten301@gmail.com", "amber")]),
    row(342,    "LinkedIn:", [("Austine Marcel", "val")]),
    spacer(362),
    header(382, [("- ", "dash"), ("GitHub Stats", "sec_red")]),
    row(402,    "Repos:", [(stats["repos"], "dim" if stats["repos"] == "NA" else "val")]),
    row(422,    "Commits:", [(stats["commits"], "dim" if stats["commits"] == "NA" else "val")]),
]

b64 = base64.b64encode(GIF_PATH.read_bytes()).decode("ascii")

svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="996" height="505" viewBox="0 0 996 505">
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
  <rect x="0.5" y="0.5" width="995" height="504" rx="14" fill="#000000" stroke="#2d0a12" stroke-width="1"/>
  <rect x="1" y="1" width="994" height="503" rx="13" fill="url(#ambientGlow)"/>
  <rect x="14" y="1" width="968" height="2" rx="1" fill="url(#crimsonBar)"/>

  <!-- Left panel: Animated Yuno ASCII GIF (enlarged to match taller card) -->
  <image
    x="16" y="20" width="402" height="465"
    preserveAspectRatio="xMidYMid meet"
    href="data:image/gif;base64,{b64}"
  />

  <!-- Right panel: 68-char color-coded neofetch block -->
  <g transform="translate(436, 40)">
{chr(10).join(lines)}

    <!-- Prompt + Yuno palette swatches -->
    <text y="450" fill="#71717a" xml:space="preserve">firesoup@github:~$</text>
    <rect x="148" y="438" width="8" height="14" rx="1" fill="#ff2a4b" class="cursor"/>

    <rect x="366" y="439" width="18" height="12" rx="2" fill="#18181b" stroke="#27272a"/>
    <rect x="387" y="439" width="18" height="12" rx="2" fill="#450a0a"/>
    <rect x="408" y="439" width="18" height="12" rx="2" fill="#9f1239"/>
    <rect x="429" y="439" width="18" height="12" rx="2" fill="#e11d48"/>
    <rect x="450" y="439" width="18" height="12" rx="2" fill="#ff2a4b"/>
    <rect x="471" y="439" width="18" height="12" rx="2" fill="#ea580c"/>
    <rect x="492" y="439" width="18" height="12" rx="2" fill="#f59e0b"/>
    <rect x="513" y="439" width="18" height="12" rx="2" fill="#e4e4e7"/>
  </g>
</svg>
"""

OUT_PATH.write_text(svg, encoding="utf-8")
print(f"Generated {OUT_PATH} ({OUT_PATH.stat().st_size / (1024 * 1024):.2f} MB) | Stats: {stats}")
