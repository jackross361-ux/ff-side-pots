import html, os, sys
from datetime import datetime
sys.path.insert(0, os.path.expanduser("~/ff-side-pots"))
import side_pots as sp

base_url = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{sp.SEASON_YEAR}/segments/0/leagues/{sp.LEAGUE_ID}?view=mMatchupScore&view=mTeam&view=mDraftDetail&view=mSettings"
meta = sp.fetch_json(base_url)
teams = sorted(
    [(t["id"], (t["code"] if not t.get("name") else t["name"].strip())) for t in meta["teams"]],
    key=lambda x: x[1].lower()
)
team_map = dict(teams)
drafted = {p["playerId"] for p in meta.get("draftDetail", {}).get("picks", [])}
weeks = list(range(1, min(meta.get("scoringPeriodId", 15) - 1, 16) + 1))
p_meta = sp.get_player_meta()

win_counts = {tid: [] for tid, _ in teams}
grid_rows = []

for w in weeks:
    w_data = sp.fetch_json(f"{base_url}&view=mRoster&view=mBoxscore&scoringPeriodId={w}")
    scores = sp.score_week(w, w_data, drafted, p_meta)
    title, key, unit = sp.WEEKLY_SCHEDULE[w]
    is_int = unit in ("TDs", "wins")
    winner_tid = max(scores.items(), key=lambda kv: (kv[1][key][0], kv[1][key][1]))[0]
    win_counts[winner_tid].append(f"W{w}")

    cells = []
    for tid, _ in teams:
        val, _, note = scores.get(tid, {}).get(key, (0, 0, ""))
        s = f"{int(val)}" if is_int else f"{val:.1f}"
        cls = ' class="win"' if tid == winner_tid else ""
        tip = f' title="{html.escape(note)}"' if note else ""
        cells.append(f"<td{cls}{tip}>{s}</td>")
    grid_rows.append(f"<tr><td class='wk'><strong>W{w}:</strong> {html.escape(title)}</td>{''.join(cells)}</tr>")

lb_rows = []
for tid, wins in sorted(win_counts.items(), key=lambda x: len(x[1]), reverse=True):
    lb_rows.append(f"<tr><td>{html.escape(team_map[tid])}</td><td><strong>{len(wins)}</strong></td><td>{', '.join(wins) or '—'}</td></tr>")

headers = "".join(f"<th>{html.escape(name)}</th>" for _, name in teams)
updated = datetime.now().strftime("%b %d, %Y at %I:%M %p")

page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{sp.SEASON_YEAR} Fantasy Side Pots</title>
<style>
  body{{font-family:system-ui,-apple-system,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:20px}}
  .wrap{{max-width:1200px;margin:auto}}
  h1{{margin:0 0 4px;font-size:1.8rem}} .sub{{color:#94a3b8;margin:0 0 24px;font-size:.9rem}}
  h2{{margin:28px 0 12px;font-size:1.2rem;color:#38bdf8}}
  .card{{background:#1e293b;border-radius:12px;padding:16px;overflow-x:auto;box-shadow:0 4px 20px rgba(0,0,0,.3)}}
  table{{width:100%;border-collapse:collapse;font-size:.9rem;white-space:nowrap}}
  th,td{{padding:10px 12px;text-align:right;border-bottom:1px solid #334155}}
  th{{background:#0f172a;color:#94a3b8;font-weight:600;position:sticky;top:0}}
  td:first-child,th:first-child{{text-align:left}}
  .wk{{position:sticky;left:0;background:#1e293b;border-right:1px solid #334155}}
  .win{{background:rgba(34,197,94,.2);color:#4ade80;font-weight:700;border-radius:4px}}
  tr:hover td{{background:rgba(255,255,255,.03)}} tr:hover td.win{{background:rgba(34,197,94,.3)}}
</style>
</head>
<body><div class="wrap">
  <h1>🏈 {sp.SEASON_YEAR} Weekly Side Pots</h1>
  <p class="sub">Weeks 1–{weeks[-1]} • Last updated {updated} • Green = Weekly Winner</p>
  <h2>📊 Season Win Totals</h2>
  <div class="card"><table><thead><tr><th>Team</th><th>Wins</th><th>Weeks Won</th></tr></thead><tbody>{''.join(lb_rows)}</tbody></table></div>
  <h2>📅 Week-by-Week Grid</h2>
  <div class="card"><table><thead><tr><th>Week / Side Pot</th>{headers}</tr></thead><tbody>{''.join(grid_rows)}</tbody></table></div>
</div></body></html>"""

out_path = os.path.expanduser("~/ff-side-pots/index.html")
with open(out_path, "w") as f:
    f.write(page)
print(f"Built {out_path}")
