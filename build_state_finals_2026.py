"""
build_state_finals_2026.py  --  All MO Sports
Builds state_finals_2026.json for the Football State Championships page
(WPCode snippet "state-championships-snippet.html").

Everything comes from files already in this repo plus All_MO_Sports-Data:
  football_ratings_2026.json      OFF / DEF / OVR ratings and ranks
  football_games_2026_all.json    every 2026 score (record, PPG, form, common opponents,
                                  state title game final score once it's played)
  playoff_hub_2026.json           postseason results (finalists + playoff paths)
  matchup_previews_2026.json      head-to-head history and preview tags (optional)
  output/state_tournament_history.json  (All_MO_Sports-Data) title games, titles, Final Fours

Finalists = the two state semifinal winners in each class, so the page fills
itself in once the semifinals are final. Projections use the Matchup Predictor
formula (imported from build_matchup_previews_2026.py so they always match).

Run:  python3 build_state_finals_2026.py
      DATA_DIR=../All_MO_Sports-Data python3 build_state_finals_2026.py   (local data clone)
"""
import datetime
import json
from collections import defaultdict

from build_matchup_previews_2026 import (
    predictor_projection, make_slug, central_time, load_data_file, LEAGUE_AVERAGE)

SEASON = 2026
OUTPUT_PATH = "state_finals_2026.json"
RATINGS_PATH = "football_ratings_2026.json"
GAMES_PATH = "football_games_2026_all.json"
HUB_PATH = "playoff_hub_2026.json"
PREVIEWS_PATH = "matchup_previews_2026.json"
LOGO_URL = "https://raw.githubusercontent.com/AllMOSports/All_MO_Sports-Data/main/logos_main2/{slug}.png"

# Show-Me Bowl, per the 2026 MSHSAA Football Manual (Week 22 rotation). Edit if MSHSAA changes it.
VENUE = "Spratt Memorial Stadium, St. Joseph"
SCHEDULE = {
    6: ("2026-12-04", "11:00 AM"),
    2: ("2026-12-04", "3:00 PM"),
    4: ("2026-12-04", "7:00 PM"),
    5: ("2026-12-05", "11:00 AM"),
    1: ("2026-12-05", "3:00 PM"),
    3: ("2026-12-05", "7:00 PM"),
}
STREAM_URL = ""          # add the NFHS / broadcast link if you want a "Watch" link on every card

# Team colors (pulled from each school's logo in logos_main2). Anything missing falls
# back to DEFAULT_COLORS. Change any of these to the school's official color.
TEAM_COLORS = {
    "Thayer": "#2b2b2b", "Salisbury": "#5b3f7a",
    "Lamar": "#d63a24", "Centralia": "#4a4f57",
    "St. Pius X (Kansas City)": "#0c54b4", "St. Pius X (Festus)": "#b8893f",
    "Kearney": "#6b1fa0", "Lift for Life Academy Charter": "#c8102e",
    "Helias Catholic": "#0c3c6c", "Cardinal Ritter": "#7a1414",
    "Jackson": "#d00f0f", "Rockhurst": "#1f4fb0",
}
DEFAULT_COLORS = ("#1F6FC5", "#D85A30")
HISTORY_ALIASES = {"De Smet Jesuit": "DeSmet", "Father Tolton": "Father Tolton Regional Catholic"}

PLAYOFF_START = "2026-10-29"
ROUND_BY_WEEK = {10: "R1", 11: "DSF", 12: "DF", 13: "QF", 14: "SF"}
ONE_SCORE = 8


def load(path):
    with open(path) as f:
        return json.load(f)


def nice_date(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.strftime('%a')}, {d.strftime('%b')} {d.day}"


def short_name(name):
    base = name.replace(" Academy Charter", "").replace(" Catholic", "")
    if "(" in base:          # St. Pius X (Kansas City) -> SPX-KC style initials
        inner = base[base.index("(") + 1:base.index(")")]
        return "SPX " + "".join(w[0] for w in inner.split()).upper()
    words = [w for w in base.replace(".", "").split() if w.lower() not in ("with", "of", "the")]
    return (words[0][:4] if len(words) == 1 else "".join(w[0] for w in words))[:4].upper()


def ordinal_rank(n):
    return f"#{n}"


# --------------------------------------------------------------------------
def main():
    ratings_doc = load(RATINGS_PATH)
    R = {t["school"]: t for t in ratings_doc["teams"]}
    games = [g for g in load(GAMES_PATH) if g.get("score1") is not None and g.get("score2") is not None]
    hub = load(HUB_PATH)
    try:
        previews = load(PREVIEWS_PATH)
    except FileNotFoundError:
        previews = {"teams": {}, "games": []}
    sth = load_data_file("output/state_tournament_history.json")["teams"]

    # class rank / class size from OVR
    by_class = defaultdict(list)
    for t in ratings_doc["teams"]:
        by_class[t["classification"]].append(t)
    class_rank, class_size = {}, {}
    for c, lst in by_class.items():
        lst.sort(key=lambda t: -t["ovr_rating"])
        for i, t in enumerate(lst, 1):
            class_rank[t["school"]] = i
        class_size[c] = len(lst)

    # per-team game lists (team perspective), excluding forfeits from scoring stats
    tg = defaultdict(list)
    for g in sorted(games, key=lambda g: g["date"]):
        for me, op, ms, os_ in (("team1", "team2", "score1", "score2"), ("team2", "team1", "score2", "score1")):
            tg[g[me]].append({"date": g["date"], "week": g.get("week"), "opp": g[op], "pf": g[ms], "pa": g[os_],
                              "forfeit": g.get("forfeit", False), "ot": g.get("overtime", False)})

    # SOS = average OVR of rated opponents; ranked within class
    sos = {}
    for name in R:
        opp = [R[x["opp"]]["ovr_rating"] for x in tg[name] if x["opp"] in R]
        sos[name] = sum(opp) / len(opp) if opp else None
    sos_rank = {}
    for c, lst in by_class.items():
        ranked = sorted([t["school"] for t in lst if sos.get(t["school"]) is not None], key=lambda n: -sos[n])
        for i, n in enumerate(ranked, 1):
            sos_rank[n] = i

    # off / def rank within class
    off_rank_c, def_rank_c = {}, {}
    for c, lst in by_class.items():
        for i, t in enumerate(sorted(lst, key=lambda t: -t["off_rating"]), 1):
            off_rank_c[t["school"]] = i
        for i, t in enumerate(sorted(lst, key=lambda t: -t["def_rating"]), 1):
            def_rank_c[t["school"]] = i

    # finalists = state semifinal winners (week 14 postseason results) per class
    semis = [r for r in hub["results"] if r["date"] >= "2026-11-26" and r["date"] <= "2026-11-29"]
    finalists = defaultdict(list)
    for r in semis:
        a, b = r["teams"]
        w = a if r["score"][0] > r["score"][1] else b
        c = R.get(w, {}).get("classification")
        if c:
            finalists[c].append(w)
    postseason = [r for r in hub["results"] if r["date"] >= PLAYOFF_START]

    def history(name):
        rec = None
        for cand in (HISTORY_ALIASES.get(name, name), name.split(" with ")[0]):
            if "football" in sth.get(cand, {}):
                rec = sth[cand]["football"]
                break
        if not rec:
            return {"final_fours": 0, "title_games": 0, "title_wins": 0, "titles": 0, "last_title": None,
                    "last_title_game": None, "title_years": [], "runner_years": [],
                    "title_games_c": [], "runner_games_c": []}
        def years(key):
            return sorted({int(str(y["year"])[:4]) for y in rec.get(key, {}).get("years", [])})
        titles, runner = years("state_championships"), years("runner_up_finishes")
        finals_years = sorted(set(titles) | set(runner))
        return {
            "final_fours": len(years("final_four_appearances")),
            "title_games": len(finals_years), "title_wins": len(titles),
            "titles": len(titles), "last_title": titles[-1] if titles else None,
            "last_title_game": finals_years[-1] if finals_years else None,
            "title_years": titles, "runner_years": runner,
            # (year, class) pairs, so a "rematch of a title game" is only claimed when both
            # teams were in the same class's final that year
            "title_games_c": sorted({(int(str(y["year"])[:4]), y.get("class")) for y in rec.get("state_championships", {}).get("years", [])}),
            "runner_games_c": sorted({(int(str(y["year"])[:4]), y.get("class")) for y in rec.get("runner_up_finishes", {}).get("years", [])}),
        }

    def team_block(name, color):
        r = R[name]
        gl = tg[name]
        scored = [x for x in gl if not x["forfeit"]]
        w = sum(1 for x in gl if x["pf"] > x["pa"])
        l = len(gl) - w
        n = len(scored) or 1
        ppg = sum(x["pf"] for x in scored) / n
        papg = sum(x["pa"] for x in scored) / n
        close = [x for x in scored if abs(x["pf"] - x["pa"]) <= ONE_SCORE]
        close_w = sum(1 for x in close if x["pf"] > x["pa"])
        path = []
        for x in gl:
            if x["date"] < PLAYOFF_START:
                continue
            if not any(set(p["teams"]) == {name, x["opp"]} and p["date"] == x["date"] for p in postseason):
                continue
            path.append({"rd": ROUND_BY_WEEK.get(x["week"], "PO"), "opp": x["opp"], "score": f"{x['pf']}-{x['pa']}"})
        top10 = [x for x in scored if x["opp"] in class_rank and R[x["opp"]]["classification"] == r["classification"]
                 and class_rank[x["opp"]] <= 10 and x["opp"] != name]
        slug = (previews["teams"].get(name) or {}).get("slug") or make_slug(name)
        c = r["classification"]
        return {
            "name": name, "short": short_name(name), "slug": slug, "color": color,
            "record": f"{w}-{l}",
            "rank_label": f"#{class_rank[name]} in Class {c} · #{r['ovr_rank']} statewide",
            "form": "".join("W" if x["pf"] > x["pa"] else "L" for x in gl[-5:]),
            "path": path,
            "history_raw": history(name),
            "_stats": {"ppg": ppg, "papg": papg, "margin": ppg - papg, "off": r["off_rating"], "def": r["def_rating"],
                       "ovr": r["ovr_rating"], "sos": sos[name], "sos_rank": sos_rank.get(name),
                       "off_rank_c": off_rank_c[name], "def_rank_c": def_rank_c[name], "class_rank": class_rank[name],
                       "close": (close_w, len(close) - close_w),
                       "top10": (sum(1 for x in top10 if x["pf"] > x["pa"]), sum(1 for x in top10 if x["pf"] < x["pa"])),
                       "unbeaten": l == 0, "wins": w, "losses": l,
                       "playoff_margin": (sum(int(p["score"].split("-")[0]) - int(p["score"].split("-")[1]) for p in path) / len(path)) if path else None},
        }

    def history_tiles(h):
        return {
            "final_fours": str(h["final_fours"]),
            "title_record": f"{h['title_wins']}-{h['title_games'] - h['title_wins']}",
            "titles": str(h["titles"]),
            "last_title": str(h["last_title"]) if h["last_title"] else "Never",
        }

    def keys_for(t, cls):
        s, h = t["_stats"], t["history_raw"]
        facts = []
        if s["off_rank_c"] <= 3 and s["def_rank_c"] <= 3:
            facts.append(f"Top-3 offense (#{s['off_rank_c']}) and defense (#{s['def_rank_c']}) in Class {cls}.")
        elif s["def_rank_c"] <= 5:
            facts.append(f"The #{s['def_rank_c']} defense in Class {cls}, allowing {s['papg']:.1f} points a game.")
        elif s["off_rank_c"] <= 5:
            facts.append(f"The #{s['off_rank_c']} offense in Class {cls}, scoring {s['ppg']:.1f} points a game.")
        if s["playoff_margin"] is not None:
            facts.append(f"Winning playoff games by {s['playoff_margin']:.1f} points on average.")
        cw, cl = s["close"]
        if cw + cl >= 3:
            facts.append(f"{cw}-{cl} in one-score games this season.")
        tw, tl = s["top10"]
        if tw + tl >= 2:
            facts.append(f"{tw}-{tl} against Class {cls} top-10 teams.")
        if s["sos_rank"] and s["sos_rank"] <= 10:
            facts.append(f"Played the #{s['sos_rank']} schedule in Class {cls}.")
        return " ".join(facts[:2]) or f"{s['wins']}-{s['losses']} on the season."

    def storylines(A, B, prev_game):
        out = []
        for t in (A, B):
            s, h = t["_stats"], t["history_raw"]
            if s["unbeaten"]:
                out.append({"icon": "flame", "text": f"{t['name']} puts a {t['record']} record on the line"})
            if h["last_title"] == SEASON - 1:
                out.append({"icon": "trophy", "text": f"{t['name']} is the defending champion"})
            if (SEASON - 1) in h["runner_years"]:
                cls_prev = next((c for y, c in h["runner_games_c"] if y == SEASON - 1), "")
                out.append({"icon": "repeat", "text": f"{t['name']} is back after finishing runner-up in {cls_prev} in {SEASON - 1}".replace(" in  in", " in")})
            if h["title_games"] == 0:
                out.append({"icon": "star", "text": f"{t['name']}'s first state title game"})
            elif h["last_title_game"] and SEASON - h["last_title_game"] >= 10 and h["last_title_game"] != h["last_title"]:
                out.append({"icon": "clock", "text": f"{t['name']}'s first title game since {h['last_title_game']}"})
            if h["titles"] and h["last_title"] and SEASON - h["last_title"] >= 15:
                out.append({"icon": "clock", "text": f"{t['name']} chasing its first title since {h['last_title']}"})
        ha, hb = A["history_raw"], B["history_raw"]
        ta, ra_ = set(map(tuple, ha["title_games_c"])), set(map(tuple, ha["runner_games_c"]))
        tb, rb_ = set(map(tuple, hb["title_games_c"])), set(map(tuple, hb["runner_games_c"]))
        rematch = sorted((ta & rb_) | (tb & ra_))
        if rematch:
            y, c = rematch[-1]
            champ = A["name"] if (y, c) in ta else B["name"]
            out.insert(0, {"icon": "repeat", "text": f"Rematch of the {y} {c} title game, won by {champ}"})
        meet = [x for x in tg[A["name"]] if x["opp"] == B["name"]]
        if meet:
            x = meet[0]
            win = A["name"] if x["pf"] > x["pa"] else B["name"]
            out.append({"icon": "repeat", "text": f"Rematch: {win} won the {nice_date(x['date'])} meeting {max(x['pf'], x['pa'])}-{min(x['pf'], x['pa'])}"})
        h2h = (prev_game or {}).get("h2h")
        if h2h and not meet:
            if h2h["meetings"] == 1:
                gm = h2h["games"][0]
                win = A["name"] if gm["a"] > gm["b"] else B["name"]
                out.append({"icon": "history", "text": f"Rematch from {gm['season']}: {win} won {max(gm['a'], gm['b'])}-{min(gm['a'], gm['b'])}"})
            else:
                lead = A["name"] if h2h["wins"][0] > h2h["wins"][1] else B["name"]
                out.append({"icon": "history", "text": f"Series since {h2h['since']}: {lead} leads {max(h2h['wins'])}-{min(h2h['wins'])}"})
        ra, rb = R[A["name"]]["ovr_rank"], R[B["name"]]["ovr_rank"]
        if ra <= 10 and rb <= 10:
            out.append({"icon": "chart-line", "text": f"Top-10 clash: #{min(ra, rb)} vs #{max(ra, rb)} statewide"})
        for tag in (prev_game or {}).get("tags", []):
            if tag.get("kind") in ("upset",) or "best rating since" in tag.get("text", ""):
                out.append({"icon": "info-circle", "text": tag["text"].rstrip(".")})
        return out

    def common_opponents(A, B):
        oa = defaultdict(list)
        for x in tg[A]:
            oa[x["opp"]].append(x)
        rows = []
        for x in tg[B]:
            if x["opp"] in oa and x["opp"] not in (A, B):
                for y in oa[x["opp"]]:
                    rows.append({"opp": x["opp"],
                                 "a": f"{'W' if y['pf'] > y['pa'] else 'L'} {y['pf']}-{y['pa']}",
                                 "b": f"{'W' if x['pf'] > x['pa'] else 'L'} {x['pf']}-{x['pa']}"})
        return rows

    def final_score(A, B):
        for x in tg[A]:
            if x["opp"] == B and x["date"] >= "2026-12-01":
                return {"a": x["pf"], "b": x["pa"]}
        return None

    out_games = []
    for cls in sorted(SCHEDULE, key=lambda c: (SCHEDULE[c][0], datetime.datetime.strptime(SCHEDULE[c][1], "%I:%M %p"))):
        pair = finalists.get(cls, [])
        if len(pair) != 2:
            print(f"Class {cls}: finalists not set yet ({pair}); skipped")
            continue
        # higher-rated team on the right (team B) like a home side; keeps colors stable
        a_name, b_name = sorted(pair, key=lambda n: R[n]["ovr_rating"])
        ca = TEAM_COLORS.get(a_name, DEFAULT_COLORS[0])
        cb = TEAM_COLORS.get(b_name, DEFAULT_COLORS[1])
        A, B = team_block(a_name, ca), team_block(b_name, cb)
        ra, rb = R[a_name], R[b_name]
        _, _, sa, sb, pa = predictor_projection(ra["off_rating"], ra["def_rating"], rb["off_rating"], rb["def_rating"])
        prev_game = next((g for g in previews.get("games", []) if set(g["teams"]) == {a_name, b_name}), None)
        if prev_game and prev_game["teams"][0] == b_name:        # orient preview data to A/B
            h = prev_game.get("h2h")
            if h:
                h = dict(h, wins=list(reversed(h["wins"])),
                         games=[dict(x, a=x["b"], b=x["a"]) for x in h.get("games", [])])
                prev_game = dict(prev_game, h2h=h)
        fs = final_score(a_name, b_name)
        ha, hb = A["history_raw"], B["history_raw"]
        def exp(t, h):
            if h["title_games"] == 0:
                return f"{t['name']} is making its first title game appearance"
            return f"{t['name']} is {h['title_wins']}-{h['title_games'] - h['title_wins']} in state title games"
        sA, sB = A["_stats"], B["_stats"]
        tape = [
            {"label": "Points per game", "a": round(sA["ppg"], 1), "b": round(sB["ppg"], 1), "higher_better": True},
            {"label": "Points allowed", "a": round(sA["papg"], 1), "b": round(sB["papg"], 1), "higher_better": False},
            {"label": "Avg margin", "a": round(sA["margin"], 1), "b": round(sB["margin"], 1), "higher_better": True},
            {"label": "Offense rating", "a": sA["off"], "b": sB["off"], "higher_better": True},
            {"label": "Defense rating", "a": sA["def"], "b": sB["def"], "higher_better": True},
            {"label": "OVR rating", "a": sA["ovr"], "b": sB["ovr"], "higher_better": True},
            {"label": "Schedule rank in class", "a": sA["sos_rank"], "b": sB["sos_rank"], "higher_better": False},
        ]
        date, time = SCHEDULE[cls]
        g = {
            "id": f"class-{cls}",
            "class": f"Class {cls}",
            "date": nice_date(date), "time": time, "venue": VENUE, "stream_url": STREAM_URL,
            "status": "final" if fs else "upcoming",
            "final": fs,
            "proj": {"a": sa, "b": sb, "win_a": round(pa * 100, 1)},
            "upset_note": f"{exp(A, ha)}. {exp(B, hb)}.",
            "storylines": storylines(A, B, prev_game),
            "teams": {},
            "tape": tape,
            "common": common_opponents(a_name, b_name),
            "keys": {"a": keys_for(A, cls), "b": keys_for(B, cls)},
            "links": [],
        }
        for side, t in (("a", A), ("b", B)):
            t["history"] = history_tiles(t.pop("history_raw"))
            t.pop("_stats")
            g["teams"][side] = t
        out_games.append(g)

    doc = {
        "season": SEASON,
        "title": f"{SEASON} Football State Championships",
        "subtitle": "Every Show-Me Bowl matchup, broken down with All MO Sports ratings and state tournament history",
        "updated": central_time(ratings_doc.get("last_updated", "")),
        "league_average": LEAGUE_AVERAGE,
        "history_labels": {"final_fours": "Final Fours", "title_record": "Title game record",
                           "titles": "State titles", "last_title": "Last title"},
        "games": out_games,
    }
    with open(OUTPUT_PATH, "w") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    print(f"Wrote {OUTPUT_PATH}: {len(out_games)} title games")


if __name__ == "__main__":
    main()
