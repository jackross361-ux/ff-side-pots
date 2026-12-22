import os, json, smtplib, urllib.request
from datetime import datetime
from email.message import EmailMessage

LEAGUE_ID = os.getenv("LEAGUE_ID", "324965")
SEASON_YEAR = int(os.getenv("SEASON_YEAR", datetime.now().year))
ESPN_S2 = os.getenv("ESPN_S2", "")
SWID = os.getenv("SWID", "")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
EMAIL_TO = os.getenv("EMAIL_TO", "")
GMAIL_USER = os.getenv("GMAIL_USER", "")
GMAIL_APP_PASS = os.getenv("GMAIL_APP_PASS", "")

WEEKLY_SCHEDULE = {
    1: ("Show Me Your TDs", "1_ShowMeYourTDs", "TDs"),
    2: ("Undrafted", "2_Undrafted_True", "pts"),
    3: ("Three's Company", "3_ThreesCompany", "pts"),
    4: ("Shoulda, Woulda, Coulda", "4_ShouldaWouldaCoulda_Bench", "pts"),
    5: ("WR's Only", "5_WRsOnly", "pts"),
    6: ("Get Fucked", "6_GetFucked_Blowout", "pts"),
    7: ("Gruden Grinder's", "7_GrudenGrinders_AllQB", "pts"),
    8: ("Hi-Lo", "8_HiLo", "pts"),
    9: ("Flex on 'Em", "9_FlexOnEm", "pts"),
    10: ("MVP", "10_MVP_Starters", "pts"),
    11: ("Hindsight is 20/20", "11_Hindsight2020", "pts"),
    12: ("PRIME TIME", "12_PrimeTime", "pts"),
    13: ("RB's Only", "13_RBsOnly", "pts"),
    14: ("It's a Team Game", "14_ItsATeamGame_Wins", "wins"),
    15: ("Special Teams", "15_SpecialTeams_K_DEF_FLX", "pts"),
    16: ("Starters Only", "16_StartersOnly_Off", "pts"),
}

STARTER_SLOTS = {0, 2, 4, 6, 16, 17, 23}
OFF_STARTER_SLOTS = {0, 2, 4, 6, 23}
W12_PRIMETIME_PRO_TEAMS = {9, 14, 3, 8, 21, 6, 12, 2, 7, 23, 13, 5, 29, 27}

def fetch_json(url, extra_headers=None):
    headers = {"User-Agent": "Mozilla/5.0"}
    if ESPN_S2 and SWID:
        headers["Cookie"] = f"espn_s2={ESPN_S2}; SWID={SWID}"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))

def get_player_meta():
    url = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{SEASON_YEAR}/players?view=players_wl"
    players = fetch_json(url, {"X-Fantasy-Filter": json.dumps({"filterActive": {"value": True}})})
    return {p["id"]: {"pos": p.get("defaultPositionId"), "proTeam": p.get("proTeamId")} for p in players}

def get_nfl_week_info(week):
    sb = fetch_json(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard?seasontype=2&week={week}")
    winners, pt_teams = set(), set()
    for ev in sb.get("events", []):
        for comp in ev.get("competitions", []):
            broadcast = " ".join((b.get("names") or [""])[0] for b in comp.get("broadcasts", []))
            is_standalone = any(k in broadcast for k in ("Prime Video", "Netflix", "ESPN", "ABC", "NBC", "Peacock"))
            for c in comp.get("competitors", []):
                cid = int(c["id"])
                if c.get("winner"):
                    winners.add(cid)
                if is_standalone:
                    pt_teams.add(cid)
    return winners, (W12_PRIMETIME_PRO_TEAMS if week == 12 else pt_teams)

def count_tds(st):
    if not isinstance(st, dict):
        return 0
    tds = round(st.get("4", 0) / 4) + round(st.get("25", 0) / 6) + round(st.get("43", 0) / 6)
    return int(tds + sum(round(st.get(k, 0) / 6) for k in ("93", "101", "102", "103", "104")))

def optimal_lineup(roster, player_meta):
    by_pos = {1: [], 2: [], 3: [], 4: [], 5: [], 16: []}
    for e in roster:
        pos = player_meta.get(e["id"], {}).get("pos") or (16 if e["id"] < 0 else None)
        if pos in by_pos:
            by_pos[pos].append(e["p"])
    for k in by_pos:
        by_pos[k].sort(reverse=True)
    flex_pool = by_pos[2][2:] + by_pos[3][2:] + by_pos[4][1:]
    flex = max(flex_pool) if flex_pool else 0
    return round(sum(by_pos[1][:1]) + sum(by_pos[2][:2]) + sum(by_pos[3][:2]) + sum(by_pos[4][:1]) + flex + sum(by_pos[16][:1]) + sum(by_pos[5][:1]), 2)

def score_week(week, league_data, drafted_pids, player_meta):
    winners, pt_teams = get_nfl_week_info(week)
    week_scores = {}
    has_roster_activity = False
    for m in league_data.get("schedule", []):
        if m.get("matchupPeriodId") != week:
            continue
        sides = []
        if m.get("home"):
            sides.append((m["home"], m.get("away", {}).get("totalPoints", 0.0)))
        if m.get("away"):
            sides.append((m["away"], m.get("home", {}).get("totalPoints", 0.0)))
        for side, opp_pts in sides:
            tid = side["teamId"]
            pts = round(side.get("totalPoints", 0.0), 2)
            roster = []
            for ent in side.get("rosterForCurrentScoringPeriod", {}).get("entries", []):
                ppe = ent.get("playerPoolEntry", {})
                plr = ppe.get("player", {})
                stat_obj = next((x for x in plr.get("stats", []) if x.get("scoringPeriodId") == week and x.get("statSourceId") == 0), {})
                roster.append({"id": ent["playerId"], "name": plr.get("fullName", "Unknown"), "s": ent["lineupSlotId"], "p": round(ppe.get("appliedStatTotal", 0.0), 2), "st": stat_obj.get("appliedStats", {})})
            if side.get("rosterForCurrentScoringPeriod", {}).get("appliedStatTotal", 0.0) != 0 or any(e["p"] != 0 for e in roster):
                has_roster_activity = True
            starters = [e for e in roster if e["s"] in STARTER_SLOTS]
            bench = [e for e in roster if e["s"] == 20]
            get_pos = lambda e: player_meta.get(e["id"], {}).get("pos") or (16 if e["id"] < 0 else None)
            undrafted = [e for e in starters if e["id"] not in drafted_pids]
            best_undrafted = max(undrafted, key=lambda x: x["p"], default=None)
            best_bench = max(bench, key=lambda x: x["p"], default=None)
            sp = [e["p"] for e in starters]
            team_wins = sum(1 for e in starters if player_meta.get(e["id"], {}).get("proTeam") in winners)
            week_scores[tid] = {
                "1_ShowMeYourTDs": (sum(count_tds(e["st"]) for e in starters), pts, ""),
                "2_Undrafted_True": (best_undrafted["p"] if best_undrafted else 0.0, pts, best_undrafted["name"] if best_undrafted else ""),
                "3_ThreesCompany": (round(max((e["p"] for e in starters if e["s"] == 0), default=0.0) + max((e["p"] for e in starters if e["s"] == 2), default=0.0) + max((e["p"] for e in starters if e["s"] == 4), default=0.0), 2), pts, ""),
                "4_ShouldaWouldaCoulda_Bench": (best_bench["p"] if best_bench else 0.0, pts, best_bench["name"] if best_bench else ""),
                "5_WRsOnly": (round(sum(e["p"] for e in starters if get_pos(e) == 3), 2), pts, ""),
                "6_GetFucked_Blowout": (round(max(0.0, pts - opp_pts), 2), pts, ""),
                "7_GrudenGrinders_AllQB": (round(sum(e["p"] for e in roster if e["s"] != 21 and get_pos(e) == 1), 2), pts, ""),
                "8_HiLo": (round((max(sp) + min(sp)) if sp else 0.0, 2), pts, ""),
                "9_FlexOnEm": (round(sum(e["p"] for e in starters if e["s"] == 23), 2), pts, ""),
                "10_MVP_Starters": (pts, pts, ""),
                "11_Hindsight2020": (optimal_lineup(roster, player_meta), pts, ""),
                "12_PrimeTime": (round(sum(e["p"] for e in starters if player_meta.get(e["id"], {}).get("proTeam") in pt_teams), 2), pts, ""),
                "13_RBsOnly": (round(sum(e["p"] for e in starters if get_pos(e) == 2), 2), pts, ""),
                "14_ItsATeamGame_Wins": (team_wins, pts, f"{pts:.2f} starter pts tiebreaker"),
                "15_SpecialTeams_K_DEF_FLX": (round(sum(e["p"] for e in starters if e["s"] in {16, 17, 23}), 2), pts, ""),
                "16_StartersOnly_Off": (round(sum(e["p"] for e in starters if e["s"] in OFF_STARTER_SLOTS), 2), pts, ""),
            }
    return week_scores if has_roster_activity else {}

def deliver(subject, body):
    print(body)
    if NTFY_TOPIC:
        urllib.request.urlopen(urllib.request.Request(f"https://ntfy.sh/{NTFY_TOPIC}", data=body.encode("utf-8"), headers={"Title": subject}), timeout=15)
    if WEBHOOK_URL:
        urllib.request.urlopen(urllib.request.Request(WEBHOOK_URL, data=json.dumps({"content": body, "text": body}).encode("utf-8"), headers={"Content-Type": "application/json"}), timeout=15)
    if EMAIL_TO and GMAIL_USER and GMAIL_APP_PASS:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, GMAIL_USER, EMAIL_TO
        msg.set_content(body)
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(GMAIL_USER, GMAIL_APP_PASS)
            smtp.send_message(msg)

def main():
    base_url = f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/ffl/seasons/{SEASON_YEAR}/segments/0/leagues/{LEAGUE_ID}?view=mMatchupScore&view=mTeam&view=mDraftDetail&view=mSettings"
    meta = fetch_json(base_url)
    teams = {t["id"]: t["code"] if not t.get("name") else t["name"].strip() for t in meta["teams"]}
    drafted_pids = {p["playerId"] for p in meta.get("draftDetail", {}).get("picks", [])}
    scheduled_weeks = sorted(WEEKLY_SCHEDULE)
    if not scheduled_weeks:
        return
    player_meta = get_player_meta()
    win_counts = {tid: [] for tid in teams}
    lines = [f"{SEASON_YEAR} Weekly Side-Pot Winners (Weeks {scheduled_weeks[0]}-{scheduled_weeks[-1]})\n"]
    latest_active = None
    for w in scheduled_weeks:
        pot_title, pot_key, unit = WEEKLY_SCHEDULE[w]
        try:
            w_scores = score_week(w, fetch_json(f"{base_url}&view=mRoster&view=mBoxscore&scoringPeriodId={w}"), drafted_pids, player_meta)
        except Exception as exc:
            lines.append(f"Week {w} -- {pot_title}: pending (0 {unit} - {exc})")
            continue
        if not w_scores:
            lines.append(f"Week {w} -- {pot_title}: pending (0 {unit})")
            continue
        ranked = sorted(w_scores.items(), key=lambda kv: (kv[1][pot_key][0], kv[1][pot_key][1]), reverse=True)
        has_activity = any(cats[pot_key][0] > 0 or cats[pot_key][1] > 0 for _, cats in ranked)
        if not has_activity:
            lines.append(f"Week {w} -- {pot_title}: pending (0 {unit})")
            continue
        win_tid, win_cats = ranked[0]
        val, _, note = win_cats[pot_key]
        win_counts.setdefault(win_tid, []).append(f"W{w}")
        val_str = f"{int(val)} {unit}" if unit in ("TDs", "wins") else f"{val:.2f} {unit}"
        lines.append(f"Week {w} -- {pot_title}: {teams.get(win_tid, str(win_tid))} ({val_str}{' - ' + note if note else ''})")
        latest_active = (w, pot_title, pot_key, unit, ranked)
    if latest_active is not None:
        w, pot_title, pot_key, unit, ranked = latest_active
        lines.append(f"\nWeek {w} Full Standings ({pot_title}):")
        for rank, (tid, cats) in enumerate(ranked, 1):
            v, _, n = cats[pot_key]
            v_s = f"{int(v)} {unit}" if unit in ("TDs", "wins") else f"{v:.2f} {unit}"
            lines.append(f"  {rank}. {teams.get(tid, str(tid))}: {v_s}{' (' + n + ')' if n else ''}")
    recap_week = latest_active[0] if latest_active is not None else scheduled_weeks[-1]
    lines.append(f"\nWin Totals (Weeks {scheduled_weeks[0]}-{scheduled_weeks[-1]}):")
    for tid, wins in sorted(win_counts.items(), key=lambda x: len(x[1]), reverse=True):
        if wins:
            lines.append(f"* {teams.get(tid, str(tid))}: {len(wins)} ({', '.join(wins)})")
    deliver(f"Week {recap_week} Fantasy Side-Pot Recap", "\n".join(lines))

if __name__ == "__main__":
    main()
