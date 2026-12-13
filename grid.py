import csv, os, sys
sys.path.insert(0, os.path.expanduser("~/ff-side-pots"))
import side_pots as sp

base_url = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{sp.SEASON_YEAR}/segments/0/leagues/{sp.LEAGUE_ID}?view=mMatchupScore&view=mTeam&view=mDraftDetail&view=mSettings"
meta = sp.fetch_json(base_url)
teams = sorted(
    [(t["id"], (t["code"] if not t.get("name") else t["name"].strip())) for t in meta["teams"]],
    key=lambda x: x[1].lower()
)
drafted = {p["playerId"] for p in meta.get("draftDetail", {}).get("picks", [])}
weeks = list(range(1, min(meta.get("scoringPeriodId", 15) - 1, 16) + 1))
p_meta = sp.get_player_meta()

win_counts = {tid: 0 for tid, _ in teams}
hdr = f"{'Week / Side Pot':<26} " + " ".join(f"{name[:10]:>10}" for _, name in teams)
print("\n" + hdr)
print("-" * len(hdr))

with open(os.path.expanduser("~/ff-side-pots/side_pots_grid.csv"), "w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Week / Side Pot"] + [name for _, name in teams])

    for w in weeks:
        w_data = sp.fetch_json(f"{base_url}&view=mRoster&view=mBoxscore&scoringPeriodId={w}")
        scores = sp.score_week(w, w_data, drafted, p_meta)
        title, key, unit = sp.WEEKLY_SCHEDULE[w]
        is_int = unit in ("TDs", "wins")

        winner_tid = max(scores.items(), key=lambda kv: (kv[1][key][0], kv[1][key][1]))[0]
        win_counts[winner_tid] += 1

        row_label = f"W{w}: {title}"
        cells, csv_cells = [], []
        for tid, _ in teams:
            val = scores.get(tid, {}).get(key, (0,))[0]
            s = f"{int(val)}" if is_int else f"{val:.1f}"
            cells.append(f"{(s + '*' if tid == winner_tid else s):>10}")
            csv_cells.append(s + ("*" if tid == winner_tid else ""))

        print(f"{row_label[:26]:<26} " + " ".join(cells))
        writer.writerow([row_label] + csv_cells)

    print("-" * len(hdr))
    print(f"{'Total Side-Pot Wins':<26} " + " ".join(f"{win_counts[tid]:>10}" for tid, _ in teams))
    writer.writerow(["Total Side-Pot Wins"] + [win_counts[tid] for tid, _ in teams])

print("\n* = Weekly winner | Saved to ~/ff-side-pots/side_pots_grid.csv")
