import html
import json
import math
import os
import urllib.request
from datetime import datetime, timezone

USERNAME = os.environ.get("GH_USERNAME", "offhyuj-B")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUTPUT_FILE = "cyber-stats.svg"

QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
    }
    pullRequests {
      totalCount
    }
  }
}
"""

def fetch_github_data():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USERNAME}}).encode("utf-8"),
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "cyber-stats-generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]

def build_svg(user_data):
    repos = user_data["repositories"]
    repo_count = repos["totalCount"]
    stars = sum(n["stargazerCount"] for n in repos["nodes"])
    contrib = user_data["contributionsCollection"]
    commits = contrib["totalCommitContributions"] + contrib["restrictedContributionsCount"]
    prs = user_data["pullRequests"]["totalCount"]

    lang_totals = {}
    for repo in repos["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_totals[name] = lang_totals.get(name, 0) + edge["size"]

    total_bytes = sum(lang_totals.values())
    sorted_langs = sorted(lang_totals.items(), key=lambda x: x[1], reverse=True)

    # Top 5 linguagens para as barras
    top_bars = []
    if total_bytes > 0:
        for name, size in sorted_langs[:5]:
            top_bars.append((name, (size / total_bytes) * 100.0))
    else:
        top_bars = [("Python", 0.0), ("C#", 0.0), ("TypeScript", 0.0), ("SQL", 0.0)]

    # Eixos do Radar (mínimo 4 eixos, máximo 6)
    radar_langs = list(top_bars[:6])
    fallback_axes = ["Python", "C#", "TypeScript", "SQL", "HTML"]
    existing = {n.lower() for n, _ in radar_langs}
    for fb in fallback_axes:
        if len(radar_langs) >= 4:
            break
        if fb.lower() not in existing:
            radar_langs.append((fb, 0.0))
            existing.add(fb.lower())

    # --- Construção do Radar ---
    cx, cy, max_r = 215, 178, 76
    n_axes = len(radar_langs)
    max_pct = max((pct for _, pct in radar_langs), default=1.0) or 1.0

    grid_polygons = []
    for level in [0.25, 0.5, 0.75, 1.0]:
        r = max_r * level
        pts = []
        for i in range(n_axes):
            ang = -math.pi / 2 + (2 * math.pi * i / n_axes)
            pts.append(f"{cx + r * math.cos(ang):.1f},{cy + r * math.sin(ang):.1f}")
        stroke = "#4D121D" if level < 1.0 else "#7A1828"
        grid_polygons.append(
            f'<polygon points="{" ".join(pts)}" fill="none" stroke="{stroke}" stroke-width="1"/>'
        )

    axis_lines = []
    data_points = []
    vertex_dots = []
    axis_labels = []

    for i, (name, pct) in enumerate(radar_langs):
        ang = -math.pi / 2 + (2 * math.pi * i / n_axes)
        cos_a, sin_a = math.cos(ang), math.sin(ang)

        # Linha do eixo
        x_end, y_end = cx + max_r * cos_a, cy + max_r * sin_a
        axis_lines.append(
            f'<line x1="{cx}" y1="{cy}" x2="{x_end:.1f}" y2="{y_end:.1f}" stroke="#3D0F18" stroke-width="1"/>'
        )

        # Escala raiz quadrada para visualização equilibrada
        norm = (0.15 + 0.85 * math.sqrt(pct / max_pct)) if pct > 0 else 0.08
        r_val = max_r * norm
        px, py = cx + r_val * cos_a, cy + r_val * sin_a
        data_points.append(f"{px:.1f},{py:.1f}")
        vertex_dots.append(
            f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.5" fill="#FFFFFF" stroke="#FF1E38" stroke-width="2"/>'
        )

        # Rótulo do eixo
        lx = cx + (max_r + 18) * cos_a
        ly = cy + (max_r + 18) * sin_a
        if abs(cos_a) < 0.25:
            anchor = "middle"
            ly += -4 if sin_a < 0 else 10
        elif cos_a > 0:
            anchor = "start"
            ly += 4
        else:
            anchor = "end"
            ly += 4

        axis_labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#E6E6E6" font-size="11" font-weight="bold" '
            f'text-anchor="{anchor}" font-family="monospace">{html.escape(name.upper())}</text>'
        )

    # --- Construção das Barras (Paleta Cyberpunk: Vermelho, Branco, Carmesim) ---
    bar_colors = ["#FF1E38", "#FFFFFF", "#B8142A", "#FF6B7B", "#7A0D1C"]
    summary_segments = []
    bar_rows = []
    bar_x, bar_w = 448, 368

    curr_x = bar_x
    for idx, (name, pct) in enumerate(top_bars):
        color = bar_colors[idx % len(bar_colors)]
        seg_w = (bar_w * pct / 100.0) if total_bytes > 0 else (bar_w / len(top_bars))
        if idx == len(top_bars) - 1 and total_bytes > 0:
            seg_w = max(0.0, (bar_x + bar_w) - curr_x)
        summary_segments.append(
            f'<rect x="{curr_x:.1f}" y="60" width="{max(2.0, seg_w):.1f}" height="7" fill="{color}"/>'
        )
        curr_x += seg_w

        y_row = 98 + idx * 39
        fill_w = max(4.0, (bar_w * pct / 100.0)) if pct > 0 else 2.0
        pct_str = f"{pct:.1f}%" if pct < 10 else f"{pct:.0f}%"

        bar_rows.append(f"""
        <rect x="{bar_x}" y="{y_row - 9}" width="8" height="8" fill="{color}"/>
        <text x="{bar_x + 15}" y="{y_row}" fill="#F2F2F2" font-size="12" font-weight="bold" font-family="monospace">{html.escape(name.upper())}</text>
        <text x="{bar_x + bar_w}" y="{y_row}" fill="#FF1E38" font-size="12" font-weight="bold" text-anchor="end" font-family="monospace">{pct_str}</text>
        <rect x="{bar_x}" y="{y_row + 8}" width="{bar_w}" height="6" fill="#1A090D"/>
        <rect x="{bar_x}" y="{y_row + 8}" width="{fill_w:.1f}" height="6" fill="{color}"/>
        """)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="850" height="440" viewBox="0 0 850 440">
  <defs>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <pattern id="scanlines" width="4" height="4" patternUnits="userSpaceOnUse">
      <line x1="0" y1="0" x2="4" y2="0" stroke="#FF1E38" stroke-opacity="0.06" stroke-width="1"/>
    </pattern>
  </defs>

  <!-- Fundo principal -->
  <rect width="850" height="440" fill="#070506"/>
  <rect width="850" height="440" fill="url(#scanlines)"/>
  <rect x="2" y="2" width="846" height="436" fill="none" stroke="#2B0B11" stroke-width="2"/>

  <!-- Painel Esquerdo: Radar -->
  <rect x="16" y="16" width="398" height="306" fill="#0C0708" stroke="#FF1E38" stroke-opacity="0.55" stroke-width="1.2"/>
  <path d="M16 32 L16 16 L32 16 M398 16 L414 16 L414 32 M16 306 L16 322 L32 322 M398 322 L414 322 L414 306" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>
  <text x="32" y="42" fill="#FF1E38" font-size="13" font-weight="bold" font-family="monospace">// RADAR DE LINGUAGENS</text>
  <text x="398" y="42" fill="#737373" font-size="10" text-anchor="end" font-family="monospace">[SKILL_RADAR]</text>

  {"".join(grid_polygons)}
  {"".join(axis_lines)}
  <polygon points="{" ".join(data_points)}" fill="#FF1E38" fill-opacity="0.28" stroke="#FF1E38" stroke-width="2.2" filter="url(#glow)"/>
  {"".join(vertex_dots)}
  {"".join(axis_labels)}

  <text x="32" y="308" fill="#7A7A7A" font-size="10" font-family="monospace">Proporcao por linguagem // escala raiz quadrada</text>

  <!-- Painel Direito: Principais Linguagens -->
  <rect x="430" y="16" width="404" height="306" fill="#0C0708" stroke="#FF1E38" stroke-opacity="0.55" stroke-width="1.2"/>
  <path d="M430 32 L430 16 L446 16 M818 16 L834 16 L834 32 M430 306 L430 322 L446 322 M818 322 L834 322 L834 306" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>
  <text x="448" y="42" fill="#FF1E38" font-size="13" font-weight="bold" font-family="monospace">// PRINCIPAIS LINGUAGENS</text>
  <text x="816" y="42" fill="#737373" font-size="10" text-anchor="end" font-family="monospace">[LIVE_DATA]</text>

  <rect x="{bar_x}" y="60" width="{bar_w}" height="7" fill="#1A090D"/>
  {"".join(summary_segments)}
  {"".join(bar_rows)}

  <text x="448" y="308" fill="#7A7A7A" font-size="10" font-family="monospace">ATUALIZADO EM {today} // AUTO-SYNC</text>

  <!-- Painel Inferior: Métricas -->
  <rect x="16" y="336" width="818" height="88" fill="#0C0708" stroke="#FF1E38" stroke-opacity="0.55" stroke-width="1.2"/>
  <path d="M16 352 L16 336 L32 336 M818 336 L834 336 L834 352 M16 408 L16 424 L32 424 M818 424 L834 424 L834 408" fill="none" stroke="#FFFFFF" stroke-width="1.8"/>

  <line x1="220" y1="350" x2="220" y2="410" stroke="#2E0C12" stroke-width="1"/>
  <line x1="425" y1="350" x2="425" y2="410" stroke="#2E0C12" stroke-width="1"/>
  <line x1="630" y1="350" x2="630" y2="410" stroke="#2E0C12" stroke-width="1"/>

  <text x="38" y="364" fill="#9E9E9E" font-size="11" font-family="monospace">REPOSITORIOS</text>
  <text x="38" y="402" fill="#FFFFFF" font-size="26" font-weight="bold" font-family="monospace">{repo_count:02d}</text>

  <text x="242" y="364" fill="#9E9E9E" font-size="11" font-family="monospace">COMMITS (ULTIMO ANO)</text>
  <text x="242" y="402" fill="#FF1E38" font-size="26" font-weight="bold" font-family="monospace">{commits:02d}</text>

  <text x="447" y="364" fill="#9E9E9E" font-size="11" font-family="monospace">PULL REQUESTS</text>
  <text x="447" y="402" fill="#FFFFFF" font-size="26" font-weight="bold" font-family="monospace">{prs:02d}</text>

  <text x="652" y="364" fill="#9E9E9E" font-size="11" font-family="monospace">ESTRELAS RECEBIDAS</text>
  <text x="652" y="402" fill="#FF1E38" font-size="26" font-weight="bold" font-family="monospace">{stars:02d}</text>
</svg>
"""
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(svg)

if __name__ == "__main__":
    user = fetch_github_data()
    build_svg(user)
    print(f"Generated {OUTPUT_FILE} successfully.")
