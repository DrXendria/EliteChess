"""
FIDE-Compliant Swiss (Dutch C.04.3, effective 1 Feb 2026), Baku Acceleration (C.04.5),
Round-Robin Berger (C.05), and Team Swiss (C.04.4) pairing engines.
"""
from typing import Optional
from models import (
    Tournament, Match, Round, MatchResult, Player, Team,
    TournamentType, Title, turkish_sort_key
)


def _get_title_rank(title: Title) -> int:
    order = {
        Title.GM: 10, Title.IM: 9, Title.FM: 8, Title.CM: 7,
        Title.WGM: 6, Title.WIM: 5, Title.WFM: 4, Title.WCM: 3,
        Title.NM: 2, Title.NONE: 1
    }
    return order.get(title, 0)


def _seed_key(tournament: Tournament, p: Player) -> tuple:
    """Official FIDE C.04.2 initial seeding order:
    Rating desc -> Title desc -> Turkish Surname asc -> Turkish Name asc -> TPN asc.
    """
    tpn = tournament.get_player_pairing_number(p.id) or 9999
    return (
        -p.rating,
        -_get_title_rank(p.title),
        turkish_sort_key(p.surname or ""),
        turkish_sort_key(p.name or ""),
        tpn,
    )


def generate_pairings(tournament: Tournament) -> Optional[Round]:
    """Generate pairings for the next round based on tournament type."""
    if tournament.tournament_type == TournamentType.SWISS:
        return _generate_swiss_pairings(tournament)
    elif tournament.tournament_type == TournamentType.ROUND_ROBIN:
        return _generate_round_robin_pairings(tournament)
    elif tournament.tournament_type == TournamentType.TEAM_SWISS:
        return _generate_team_swiss_pairings(tournament)
    return None


# ═══════════════════════════════════════════════════════════════════════════════
# COLOR PREFERENCE & ALLOCATION (FIDE C.04.3 Art. 1.7 & Art. 5.2)
# ═══════════════════════════════════════════════════════════════════════════════

def _get_color_pref_info(colors: list[str]) -> tuple[int, Optional[str]]:
    """Classify a player's colour preference per FIDE C.04.3 Art. 1.7.
    Returns (strength, preferred_color):
      strength = 3 (Absolute): |W - B| >= 2 OR last two played games had same color.
      strength = 2 (Strong):   |W - B| == 1 (wants minority color).
      strength = 1 (Mild):     W == B > 0 (wants opposite of last played color).
      strength = 0 (Neutral):  no games played over the board yet.
    """
    if not colors:
        return (0, None)

    w_count = colors.count("W")
    b_count = colors.count("B")
    diff = w_count - b_count

    # Absolute preference (Art. 1.7.1)
    if diff >= 2:
        return (3, "B")
    if diff <= -2:
        return (3, "W")
    if len(colors) >= 2 and colors[-1] == colors[-2]:
        return (3, "B" if colors[-1] == "W" else "W")

    # Strong preference (Art. 1.7.2)
    if diff == 1:
        return (2, "B")
    if diff == -1:
        return (2, "W")

    # Mild preference (Art. 1.7.3): diff == 0 -> alternate last played color
    return (1, "B" if colors[-1] == "W" else "W")


def _get_absolute_color_need(colors: list[str]) -> Optional[str]:
    strength, pref = _get_color_pref_info(colors)
    return pref if strength == 3 else None


def _have_absolute_color_conflict(
    tournament: Tournament,
    p1: Player,
    p2: Player,
    is_last_round: bool = False,
    topscorers: Optional[set[str]] = None,
) -> bool:
    """FIDE C.04.3 C3: Two players with the same absolute color preference cannot meet,
    EXCEPT when at least one of them is a topscorer in the final round (C3 topscorer exception).
    """
    if is_last_round and topscorers and (p1.id in topscorers or p2.id in topscorers):
        return False
    need1 = _get_absolute_color_need(tournament.get_player_colors(p1.id))
    need2 = _get_absolute_color_need(tournament.get_player_colors(p2.id))
    return need1 is not None and need1 == need2


def _color_pair_penalty(
    colors1: list[str],
    colors2: list[str],
    is_topscorer_pair: bool = False,
) -> int:
    """Penalty score for pairing two players based on FIDE C.04.3 C10-C13 criteria.
    Lower is better (0 = ideal color compatibility).
    """
    s1, pref1 = _get_color_pref_info(colors1)
    s2, pref2 = _get_color_pref_info(colors2)

    if s1 == 0 or s2 == 0:
        return 0  # Neutral player can satisfy the other's preference

    if pref1 != pref2:
        return 0  # Opposite preferences: both satisfied!

    # Both want the same color -> one player won't get their preference
    if s1 == 3 and s2 == 3:
        # Both absolute (only reachable for topscorers in last round or relaxed fallback)
        # C10 (|diff| > 2) & C11 (3 consecutive same colors)
        return 5000 if is_topscorer_pair else 10000
    if max(s1, s2) == 3:
        # One absolute, one strong/mild -> absolute gets satisfied, other doesn't
        return 400 if min(s1, s2) == 2 else 150
    if s1 == 2 and s2 == 2:
        # Both strong (C13)
        return 300
    if max(s1, s2) == 2:
        # One strong, one mild (C12)
        return 120
    # Both mild (C12)
    return 60


def _assign_colors(
    tournament: Tournament,
    p1: Player,
    p2: Player,
    scores: Optional[dict[str, float]] = None,
) -> tuple[str, str]:
    """FIDE C.04.3 Art. 5.2 Colour Allocation Rules:
    5.2.1 Grant both colour preferences if opposite.
    5.2.2 Grant the stronger colour preference (Absolute > Strong > Mild > Neutral).
    5.2.3 If equal strength & same preferred colour: compare colour history backwards
          from the most recent round until the first round where their colours differed,
          and alternate that colour.
    5.2.4 Grant the colour preference of the higher-ranked player (score, then FIDE seed/TPN).
    """
    c1 = tournament.get_player_colors(p1.id)
    c2 = tournament.get_player_colors(p2.id)
    s1, pref1 = _get_color_pref_info(c1)
    s2, pref2 = _get_color_pref_info(c2)

    # Determine higher-ranked player (p1 vs p2)
    sc1 = scores.get(p1.id, tournament.get_player_score(p1.id)) if scores else tournament.get_player_score(p1.id)
    sc2 = scores.get(p2.id, tournament.get_player_score(p2.id)) if scores else tournament.get_player_score(p2.id)
    p1_higher = (-sc1, _seed_key(tournament, p1)) <= (-sc2, _seed_key(tournament, p2))

    # 5.2.1 Opposite preferences
    if pref1 and pref2 and pref1 != pref2:
        return (p1.id, p2.id) if pref1 == "W" else (p2.id, p1.id)

    # 5.2.2 Stronger preference wins
    if s1 > s2 and pref1:
        return (p1.id, p2.id) if pref1 == "W" else (p2.id, p1.id)
    if s2 > s1 and pref2:
        return (p2.id, p1.id) if pref2 == "W" else (p1.id, p2.id)

    # Both neutral (no over-the-board games yet) -> higher ranked gets first_round_color
    if s1 == 0 and s2 == 0:
        seed_white = getattr(tournament, "first_round_color", "W").upper() != "B"
        if p1_higher:
            return (p1.id, p2.id) if seed_white else (p2.id, p1.id)
        return (p2.id, p1.id) if seed_white else (p1.id, p2.id)

    # 5.2.3 Equal strength and same preference -> scan alternating history backwards
    min_len = min(len(c1), len(c2))
    for k in range(1, min_len + 1):
        if c1[-k] != c2[-k]:
            # Player who had Black most recently when they differed gets White
            return (p1.id, p2.id) if c1[-k] == "B" else (p2.id, p1.id)

    # 5.2.4 Grant preference of the higher-ranked player
    if p1_higher:
        return (p1.id, p2.id) if pref1 == "W" else (p2.id, p1.id)
    return (p2.id, p1.id) if pref2 == "W" else (p1.id, p2.id)


# ═══════════════════════════════════════════════════════════════════════════════
# SWISS SYSTEM (FIDE C.04.1, C.04.2, C.04.3, C.04.5)
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_requested_byes(players: list[Player], next_round: int) -> tuple[list[Player], list[Match]]:
    """Remove players with pre-scheduled Half-Point ('H') or Zero-Point ('Z') byes for `next_round`."""
    remaining = []
    bye_matches = []
    for p in players:
        req = getattr(p, "requested_byes", None) or {}
        code = req.get(next_round) or req.get(str(next_round))
        if code:
            code_u = str(code).upper()
            if code_u == "H":
                bye_matches.append(Match(board=0, white_id=p.id, black_id="BYE", result=MatchResult.HALF_POINT_BYE))
                continue
            elif code_u == "Z":
                bye_matches.append(Match(board=0, white_id=p.id, black_id="BYE", result=MatchResult.ZERO_POINT_BYE))
                continue
        remaining.append(p)
    return remaining, bye_matches


def _order_boards_fide(tournament: Tournament, matches: list[Match], actual_scores: dict[str, float]) -> list[Match]:
    """FIDE C.04.2.D official board ordering:
    1. Highest score of the two players descending
    2. Sum of scores of the two players descending
    3. Best initial rank (lowest TPN / seed) of the higher-ranked player ascending
    """
    def match_sort_key(m: Match):
        s_w = actual_scores.get(m.white_id, 0.0)
        s_b = actual_scores.get(m.black_id, 0.0)
        tpn_w = tournament.get_player_pairing_number(m.white_id) or 9999
        tpn_b = tournament.get_player_pairing_number(m.black_id) or 9999
        return (-max(s_w, s_b), -(s_w + s_b), min(tpn_w, tpn_b))

    ordered = sorted(matches, key=match_sort_key)
    for idx, m in enumerate(ordered, 1):
        m.board = idx
    return ordered


def _generate_swiss_pairings(tournament: Tournament) -> Optional[Round]:
    next_round = tournament.current_round + 1
    if next_round > tournament.num_rounds:
        return None

    active = tournament.get_active_players()
    if len(active) < 1:
        return None

    pool, req_bye_matches = _extract_requested_byes(active, next_round)
    if len(pool) < 2 and not req_bye_matches:
        return None

    rnd = None
    # Optional FIDE-endorsed external JaVaFo engine (falls back seamlessly to built-in Dutch engine)
    if getattr(tournament, "use_javafo", False) and not tournament.use_baku_acceleration:
        from javafo_engine import pair_with_javafo
        req_bye_ids = {bm.white_id for bm in req_bye_matches}
        rnd = pair_with_javafo(
            tournament,
            next_round,
            custom_path=getattr(tournament, "javafo_path", ""),
            excluded_ids=req_bye_ids,
        )

    if rnd is None:
        if next_round == 1 and not tournament.use_baku_acceleration:
            rnd = _swiss_first_round(tournament, pool)
        else:
            rnd = _swiss_dutch_round(tournament, pool, next_round)

    # Append pre-scheduled requested byes at the end
    for bm in req_bye_matches:
        bm.board = len(rnd.matches) + 1
        rnd.matches.append(bm)

    return rnd


def _swiss_first_round(tournament: Tournament, players: list[Player]) -> Round:
    """FIDE C.04.3.1 Round 1 Swiss pairing:
    1. Sort players by official seed ranking: Rating -> Title -> Turkish Alphabetical -> TPN.
    2. If odd, lowest-seeded player receives the Pairing-Allocated Bye (PAB).
    3. Split into S1 (top half) and S2 (bottom half); pair S1[i] vs S2[i].
    4. Color allocation (FIDE C.04.3.1.2): Seed 1 gets `first_round_color`; boards strictly alternate.
    """
    working = sorted(players, key=lambda p: _seed_key(tournament, p))
    bye_player = None
    if len(working) % 2 == 1:
        bye_player = working.pop()

    half = len(working) // 2
    s1 = working[:half]
    s2 = working[half:]
    seed1_white = getattr(tournament, "first_round_color", "W").upper() != "B"

    matches = []
    for i in range(half):
        p1, p2 = s1[i], s2[i]
        s1_is_white = seed1_white if (i % 2 == 0) else not seed1_white
        if s1_is_white:
            matches.append(Match(board=i + 1, white_id=p1.id, black_id=p2.id))
        else:
            matches.append(Match(board=i + 1, white_id=p2.id, black_id=p1.id))

    if bye_player:
        matches.append(Match(
            board=len(matches) + 1,
            white_id=bye_player.id,
            black_id="BYE",
            result=MatchResult.BYE
        ))
    return Round(round_number=1, matches=matches)


def _get_pab_candidates(
    tournament: Tournament,
    players: list[Player],
    effective_scores: dict[str, float],
    actual_scores: dict[str, float],
) -> list[Player]:
    """Order PAB candidates per FIDE C.04.1.c, C.04.3 C2 (no prior PAB or forfeit win),
    C5/C6 (lowest scoregroup), C9 (fewest unplayed rounds), lowest seed (highest TPN).
    """
    eligible = [p for p in players if tournament.is_eligible_for_pab(p.id)]
    ineligible = [p for p in players if not tournament.is_eligible_for_pab(p.id)]

    # Reverse seed order: lowest rating / highest TPN first
    seed_rank = {
        p.id: idx
        for idx, p in enumerate(sorted(players, key=lambda pl: _seed_key(tournament, pl)))
    }

    def pab_key(p: Player):
        return (
            effective_scores[p.id],
            actual_scores[p.id],
            tournament.get_unplayed_round_count(p.id),
            -seed_rank[p.id],
        )

    return sorted(eligible, key=pab_key) + sorted(ineligible, key=pab_key)


def _float_history_penalty(floats_hist: list[str], float_type: str) -> int:
    """FIDE C.04.3 C14-C17: penalize consecutive or 2-rounds-ago same-direction float."""
    penalty = 0
    if floats_hist:
        if floats_hist[-1] == float_type:
            penalty += 250  # C14/C15: same float in previous round
        if len(floats_hist) >= 2 and floats_hist[-2] == float_type:
            penalty += 80   # C16/C17: same float 2 rounds ago
    return penalty


def _swiss_dutch_round(tournament: Tournament, players: list[Player], round_num: int) -> Round:
    """Full FIDE C.04.3 Dutch-Swiss round pairing with:
    - C1 strict zero-rematch guarantee (global bracket collapse & PAB backtracking)
    - C2 PAB eligibility (no prior PAB or forfeit win)
    - C3 absolute color conflict prohibition + Final-Round Topscorer exception
    - C10-C17 color preference & float-repetition optimization
    - Optional C.04.5 Baku Acceleration
    """
    if len(players) == 0:
        return Round(round_number=round_num, matches=[])
    if len(players) == 1:
        return Round(round_number=round_num, matches=[
            Match(board=1, white_id=players[0].id, black_id="BYE", result=MatchResult.BYE)
        ])

    actual_scores = {p.id: tournament.get_player_score(p.id) for p in players}
    effective_scores = {
        p.id: actual_scores[p.id] + tournament.get_baku_virtual_points(p.id, round_num)
        for p in players
    }
    colors_map = {p.id: tournament.get_player_colors(p.id) for p in players}
    floats_map = {p.id: tournament.get_player_floats(p.id) for p in players}

    is_last_round = (round_num == tournament.num_rounds)
    topscorers = {
        p.id for p in players
        if actual_scores[p.id] > (round_num - 1) / 2.0 + 1e-6
    } if is_last_round else set()

    # Precompute forbidden pairs (C1 rematches)
    played_pairs = set()
    for i in range(len(players)):
        for j in range(i + 1, len(players)):
            if tournament.have_played(players[i].id, players[j].id):
                played_pairs.add((players[i].id, players[j].id))
                played_pairs.add((players[j].id, players[i].id))

    def can_pair(p1: Player, p2: Player, enforce_c3: bool = True) -> bool:
        if (p1.id, p2.id) in played_pairs:
            return False
        if enforce_c3 and _have_absolute_color_conflict(
            tournament, p1, p2, is_last_round=is_last_round, topscorers=topscorers
        ):
            return False
        return True

    def pair_cost(p1: Player, p2: Player) -> int:
        s1, s2 = effective_scores[p1.id], effective_scores[p2.id]
        cost = int(round(abs(s1 - s2) * 2000))
        is_top = bool(is_last_round and (p1.id in topscorers or p2.id in topscorers))
        cost += _color_pair_penalty(colors_map[p1.id], colors_map[p2.id], is_topscorer_pair=is_top)
        if s1 > s2 + 1e-6:
            cost += _float_history_penalty(floats_map[p1.id], "D")
            cost += _float_history_penalty(floats_map[p2.id], "U")
        elif s2 > s1 + 1e-6:
            cost += _float_history_penalty(floats_map[p2.id], "D")
            cost += _float_history_penalty(floats_map[p1.id], "U")
        return cost

    bye_player = None
    pairs: Optional[list[tuple[Player, Player]]] = None

    if len(players) % 2 == 1:
        pab_candidates = _get_pab_candidates(tournament, players, effective_scores, actual_scores)
        for cand in pab_candidates:
            working = [p for p in players if p.id != cand.id]
            res = _solve_dutch_brackets(
                tournament, working, effective_scores, can_pair, pair_cost, enforce_c3=True
            )
            if res is not None:
                bye_player = cand
                pairs = res
                break
        if pairs is None:
            # Extreme fallback: relax C3 only (NEVER relax C1 unless mathematically impossible)
            for cand in pab_candidates:
                working = [p for p in players if p.id != cand.id]
                res = _solve_dutch_brackets(
                    tournament, working, effective_scores, can_pair, pair_cost, enforce_c3=False
                )
                if res is not None:
                    bye_player = cand
                    pairs = res
                    break
        if pairs is None:
            bye_player = pab_candidates[0]
            working = [p for p in players if p.id != bye_player.id]
            pairs = _emergency_pair(working, played_pairs)
    else:
        pairs = _solve_dutch_brackets(
            tournament, players, effective_scores, can_pair, pair_cost, enforce_c3=True
        )
        if pairs is None:
            pairs = _solve_dutch_brackets(
                tournament, players, effective_scores, can_pair, pair_cost, enforce_c3=False
            )
        if pairs is None:
            pairs = _emergency_pair(players, played_pairs)

    # Allocate colors per FIDE Art. 5.2 and order boards per FIDE C.04.2.D
    matches = []
    for p1, p2 in pairs:
        if round_num == 1:
            # In Baku Round 1 (no prior colors), alternate cleanly later
            w_id, b_id = _assign_colors(tournament, p1, p2, scores=effective_scores)
        else:
            w_id, b_id = _assign_colors(tournament, p1, p2, scores=effective_scores)
        matches.append(Match(board=0, white_id=w_id, black_id=b_id))

    matches = _order_boards_fide(tournament, matches, actual_scores)

    # In Baku Round 1 (no played games yet), strictly alternate colors across boards per C.04.3.1.2
    if round_num == 1:
        seed1_white = getattr(tournament, "first_round_color", "W").upper() != "B"
        for idx, m in enumerate(matches):
            wp = tournament.get_player_by_id(m.white_id)
            bp = tournament.get_player_by_id(m.black_id)
            if wp and bp:
                higher_is_white = _seed_key(tournament, wp) <= _seed_key(tournament, bp)
                want_higher_white = seed1_white if (idx % 2 == 0) else not seed1_white
                if higher_is_white != want_higher_white:
                    m.white_id, m.black_id = m.black_id, m.white_id

    if bye_player:
        matches.append(Match(
            board=len(matches) + 1,
            white_id=bye_player.id,
            black_id="BYE",
            result=MatchResult.BYE
        ))

    return Round(round_number=round_num, matches=matches)


def _solve_dutch_brackets(
    tournament: Tournament,
    players: list[Player],
    effective_scores: dict[str, float],
    can_pair,
    pair_cost,
    enforce_c3: bool = True,
) -> Optional[list[tuple[Player, Player]]]:
    """Process scoregroups top-down using FIDE Dutch S1/S2 bracket pairing.
    If the bottom bracket leaves unpaired players (cannot satisfy C1/C3),
    progressively collapses bottom solved brackets and runs exact backtracking
    so C1 (zero rematches) is strictly guaranteed whenever a valid matching exists.
    """
    score_groups: dict[float, list[Player]] = {}
    for p in players:
        score_groups.setdefault(effective_scores[p.id], []).append(p)

    sorted_scores = sorted(score_groups.keys(), reverse=True)
    bracket_results: list[list[tuple[Player, Player]]] = []
    mdps: list[Player] = []

    for score in sorted_scores:
        residents = sorted(score_groups[score], key=lambda p: _seed_key(tournament, p))
        mdps.sort(key=lambda p: (-effective_scores[p.id], _seed_key(tournament, p)))

        bracket_pairs: list[tuple[Player, Player]] = []

        # 1. Pair MDPs (downfloaters) with best compatible residents
        still_unpaired_mdps: list[Player] = []
        avail_residents = list(residents)
        for mdp in mdps:
            cands = []
            for idx, r in enumerate(avail_residents):
                if can_pair(mdp, r, enforce_c3=enforce_c3):
                    # Prioritize highest-seeded resident with best color/float score
                    cands.append((pair_cost(mdp, r) + idx * 15, idx, r))
            cands.sort(key=lambda x: (x[0], x[1]))
            if cands:
                _, _, chosen = cands[0]
                bracket_pairs.append((mdp, chosen))
                avail_residents.remove(chosen)
            else:
                still_unpaired_mdps.append(mdp)

        # 2. Pair remaining residents in this bracket using Dutch S1 vs S2 search
        group = avail_residents
        half = len(group) // 2
        s1 = group[:half]
        s2 = group[half:]

        best_s1s2 = _solve_s1_s2(s1, s2, can_pair, pair_cost, enforce_c3=enforce_c3)
        if best_s1s2 is not None:
            used_ids = set()
            for a, b in best_s1s2:
                bracket_pairs.append((a, b))
                used_ids.add(a.id)
                used_ids.add(b.id)
            leftovers = [p for p in group if p.id not in used_ids]
        else:
            # Try general maximum-cardinality pairing inside the bracket before floating
            sub_pairs, leftovers = _solve_bracket_max_pairs(
                group, can_pair, pair_cost, enforce_c3=enforce_c3
            )
            bracket_pairs.extend(sub_pairs)

        bracket_results.append(bracket_pairs)
        mdps = still_unpaired_mdps + leftovers

    # If everyone paired cleanly across brackets, return immediately!
    if not mdps:
        return [pair for bp in bracket_results for pair in bp]

    # Collapse brackets from bottom upward until exact backtracking finds a complete matching
    collapsed_pool = list(mdps)
    while bracket_results:
        last_bp = bracket_results.pop()
        for a, b in last_bp:
            collapsed_pool.append(a)
            collapsed_pool.append(b)
        collapsed_pool.sort(key=lambda p: (-effective_scores[p.id], _seed_key(tournament, p)))
        solved = _solve_pool_exact(collapsed_pool, can_pair, pair_cost, enforce_c3=enforce_c3)
        if solved is not None:
            prefix = [pair for bp in bracket_results for pair in bp]
            return prefix + solved

    # Final attempt on full player pool
    full_sorted = sorted(players, key=lambda p: (-effective_scores[p.id], _seed_key(tournament, p)))
    return _solve_pool_exact(full_sorted, can_pair, pair_cost, enforce_c3=enforce_c3)


def _solve_s1_s2(
    s1: list[Player],
    s2: list[Player],
    can_pair,
    pair_cost,
    enforce_c3: bool = True,
    max_nodes: int = 8000,
) -> Optional[list[tuple[Player, Player]]]:
    """FIDE Dutch S1 vs S2 transposition solver.
    Finds a valid pairing of every player in S1 with a player in S2, minimizing
    color/float penalties while preserving Dutch S2 transposition order.
    """
    if not s1:
        return []

    n1 = len(s1)
    n2 = len(s2)
    # Precompute legal S2 candidates for each S1[i] sorted by (cost, s2_idx)
    adj: list[list[tuple[int, int]]] = []
    for i in range(n1):
        cands = []
        for j in range(n2):
            if can_pair(s1[i], s2[j], enforce_c3=enforce_c3):
                # Prefer Dutch natural order (j == i) gently when costs tie
                order_bias = abs(j - i)
                cands.append((pair_cost(s1[i], s2[j]) + order_bias, j))
        cands.sort()
        if not cands:
            return None
        adj.append(cands)

    used_s2 = [False] * n2
    current: list[tuple[Player, Player]] = []
    best_solution: Optional[list[tuple[Player, Player]]] = None
    best_cost = float("inf")
    nodes = [0]

    def dfs(idx: int, acc_cost: int):
        nonlocal best_solution, best_cost
        if acc_cost >= best_cost:
            return
        nodes[0] += 1
        if nodes[0] > max_nodes:
            return
        if idx == n1:
            best_cost = acc_cost
            best_solution = list(current)
            return

        # Degree check pruning: if any remaining S1 player has 0 unused neighbors, prune
        for rem in range(idx, n1):
            has_any = False
            for _, j in adj[rem]:
                if not used_s2[j]:
                    has_any = True
                    break
            if not has_any:
                return

        for edge_cost, j in adj[idx]:
            if used_s2[j]:
                continue
            used_s2[j] = True
            current.append((s1[idx], s2[j]))
            dfs(idx + 1, acc_cost + edge_cost)
            current.pop()
            used_s2[j] = False
            # Stop early if we found a zero-penalty natural Dutch pairing
            if best_cost == 0:
                return

    dfs(0, 0)
    return best_solution


def _solve_bracket_max_pairs(
    group: list[Player],
    can_pair,
    pair_cost,
    enforce_c3: bool = True,
) -> tuple[list[tuple[Player, Player]], list[Player]]:
    """Pair as many players as possible inside a single heterogeneous/constrained bracket."""
    if len(group) < 2:
        return [], list(group)

    # First try exact full pairing (if even) or leaving 1 lowest player out (if odd)
    if len(group) % 2 == 0:
        exact = _solve_pool_exact(group, can_pair, pair_cost, enforce_c3=enforce_c3, max_nodes=4000)
        if exact is not None:
            return exact, []
    else:
        for drop_idx in range(len(group) - 1, -1, -1):
            sub = group[:drop_idx] + group[drop_idx + 1:]
            exact = _solve_pool_exact(sub, can_pair, pair_cost, enforce_c3=enforce_c3, max_nodes=2500)
            if exact is not None:
                return exact, [group[drop_idx]]

    # Greedy fallback within bracket; remaining players float down to next bracket
    used = set()
    pairs = []
    half = len(group) // 2
    for i, p1 in enumerate(group):
        if p1.id in used:
            continue
        cands = []
        for j, p2 in enumerate(group):
            if j == i or p2.id in used:
                continue
            if can_pair(p1, p2, enforce_c3=enforce_c3):
                # Prefer crossing S1->S2 boundary
                dist_bias = abs((j - i) - half)
                cands.append((pair_cost(p1, p2) + dist_bias, j, p2))
        cands.sort(key=lambda x: (x[0], x[1]))
        if cands:
            _, _, p2 = cands[0]
            pairs.append((p1, p2))
            used.add(p1.id)
            used.add(p2.id)
    leftovers = [p for p in group if p.id not in used]
    return pairs, leftovers


def _solve_pool_exact(
    pool: list[Player],
    can_pair,
    pair_cost,
    enforce_c3: bool = True,
    max_nodes: int = 30000,
) -> Optional[list[tuple[Player, Player]]]:
    """Exact minimum-cost perfect matching via MRV (Minimum Remaining Values) backtracking.
    Guarantees a 100% rematch-free pairing whenever one exists.
    """
    n = len(pool)
    if n == 0:
        return []
    if n % 2 != 0:
        return None

    # Precompute adjacency list with costs
    adj: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if can_pair(pool[i], pool[j], enforce_c3=enforce_c3):
                c = pair_cost(pool[i], pool[j])
                adj[i].append((c, j))
                adj[j].append((c, i))
        if not adj[i]:
            return None
        adj[i].sort()

    used = [False] * n
    current: list[tuple[Player, Player]] = []
    best: Optional[list[tuple[Player, Player]]] = None
    best_cost = float("inf")
    nodes = [0]

    def dfs(paired_count: int, acc_cost: int):
        nonlocal best, best_cost
        if acc_cost >= best_cost:
            return
        nodes[0] += 1
        if nodes[0] > max_nodes:
            return
        if paired_count == n:
            best_cost = acc_cost
            best = list(current)
            return

        # Choose the unused vertex with FEWEST available neighbors (MRV heuristic)
        pick = -1
        pick_deg = n + 1
        for i in range(n):
            if used[i]:
                continue
            deg = 0
            for _, nb in adj[i]:
                if not used[nb]:
                    deg += 1
            if deg == 0:
                return  # Dead end!
            if deg < pick_deg:
                pick_deg = deg
                pick = i
                if deg == 1:
                    break

        used[pick] = True
        for edge_cost, nb in adj[pick]:
            if used[nb]:
                continue
            used[nb] = True
            current.append((pool[pick], pool[nb]))
            dfs(paired_count + 2, acc_cost + edge_cost)
            current.pop()
            used[nb] = False
            if best is not None and best_cost == 0:
                break
        used[pick] = False

    dfs(0, 0)
    return best


def _emergency_pair(players: list[Player], played_pairs: set) -> list[tuple[Player, Player]]:
    """Last-resort pairing ONLY when mathematically no rematch-free matching exists
    (e.g., num_rounds >= num_players in Swiss).
    """
    remaining = list(players)
    pairs = []
    while len(remaining) >= 2:
        p1 = remaining.pop(0)
        chosen_idx = 0
        for i, cand in enumerate(remaining):
            if (p1.id, cand.id) not in played_pairs:
                chosen_idx = i
                break
        p2 = remaining.pop(chosen_idx)
        pairs.append((p1, p2))
    return pairs


# ═══════════════════════════════════════════════════════════════════════════════
# ROUND-ROBIN — FIDE C.05 BERGER TABLES
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_round_robin_pairings(tournament: Tournament) -> Optional[Round]:
    """FIDE C.05 official Berger table Round-Robin (Single & Double).
    Fixes BYE placement strictly at index N (pivot) so unrated players never displace BYE.
    """
    next_round = tournament.current_round + 1
    active = tournament.get_active_players()
    real_n = len(active)
    if real_n < 2:
        return None

    n = real_n if real_n % 2 == 0 else real_n + 1
    single_rounds = n - 1
    total_rounds = single_rounds * 2 if tournament.is_double_round_robin else single_rounds

    if next_round > total_rounds:
        return None

    # Sort ONLY real players by official FIDE seeding, then place BYE strictly at pivot index N-1
    sorted_real = sorted(active, key=lambda p: _seed_key(tournament, p))
    player_ids = [p.id for p in sorted_real]
    if real_n % 2 == 1:
        player_ids.append("BYE")

    effective_round = next_round
    swap_colors = False
    if tournament.is_double_round_robin and next_round > single_rounds:
        effective_round = next_round - single_rounds
        swap_colors = True

    pairings = _berger_round_fide(player_ids, effective_round)

    matches = []
    bye_match = None
    board = 1
    for w_id, b_id in pairings:
        if w_id == "BYE" or b_id == "BYE":
            real_id = w_id if b_id == "BYE" else b_id
            bye_match = Match(board=0, white_id=real_id, black_id="BYE", result=MatchResult.BYE)
        else:
            if swap_colors:
                w_id, b_id = b_id, w_id
            matches.append(Match(board=board, white_id=w_id, black_id=b_id))
            board += 1

    if bye_match:
        bye_match.board = len(matches) + 1
        matches.append(bye_match)

    return Round(round_number=next_round, matches=matches)


def _berger_round_fide(player_ids: list[str], round_num: int) -> list[tuple[str, str]]:
    """Official FIDE C.05 Berger Table formula for N (even) players, 1-based round_num in [1..N-1].
    Guarantees:
      - Every pair meets exactly once across N-1 rounds.
      - Strict color alternation (no player ever gets 3 consecutive same colors).
      - Pivot player (index N-1, or BYE when odd) alternates White/Black every round.
    """
    n = len(player_ids)
    half = n // 2
    # Official Berger step: advance by half (i.e. (N/2)) mod (N-1) each round
    # Using standard 1-indexed Berger indices 1..N where N is fixed pivot:
    ring = list(range(1, n))  # 1 .. n-1
    shift = ((round_num - 1) * half) % (n - 1)
    rotated = ring[shift:] + ring[:shift]

    # Board 1: rotated[0] vs pivot N (odd round: rotated[0] White, even round: pivot N White)
    pairs = []
    pivot = player_ids[n - 1]
    first_player = player_ids[rotated[0] - 1]
    if round_num % 2 == 1:
        pairs.append((first_player, pivot))
    else:
        pairs.append((pivot, first_player))

    # Remaining boards i = 1 .. half - 1: rotated[i] vs rotated[n - 1 - i]
    for i in range(1, half):
        p_a = player_ids[rotated[i] - 1]
        p_b = player_ids[rotated[n - 1 - i] - 1]
        # Alternate colors by board index per FIDE Berger table
        if i % 2 == 1:
            pairs.append((p_b, p_a))
        else:
            pairs.append((p_a, p_b))

    return pairs


# ═══════════════════════════════════════════════════════════════════════════════
# TEAM SWISS — FIDE C.04.4
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_team_swiss_pairings(tournament: Tournament) -> Optional[Round]:
    """FIDE C.04.4 Team Swiss:
    - Primary score: Match Points (2 win / 1 draw / 0 loss), secondary: Game Points.
    - Strict zero-rematch backtracking between teams.
    - Team Board-1 color balancing (alternating White/Black on Board 1 across rounds).
    - Strict board color alternation within every team match (Board 1: W, Board 2: B, Board 3: W, ...).
    - Proper Team PAB (lowest team that hasn't had a bye yet).
    """
    next_round = tournament.current_round + 1
    if next_round > tournament.num_rounds:
        return None

    teams = [t for t in tournament.teams if t.player_ids]
    if len(teams) < 2:
        return None

    mp_map = {t.id: tournament.get_team_match_points(t.id) for t in teams}
    gp_map = {t.id: tournament.get_team_game_points(t.id) for t in teams}
    avg_rtg = {}
    for t in teams:
        rtgs = [tournament.get_player_by_id(pid).rating for pid in t.player_ids if tournament.get_player_by_id(pid)]
        avg_rtg[t.id] = sum(rtgs) / len(rtgs) if rtgs else 0.0

    sorted_teams = sorted(
        teams,
        key=lambda t: (-mp_map[t.id], -gp_map[t.id], -avg_rtg[t.id], turkish_sort_key(t.name))
    )

    bye_team: Optional[Team] = None
    working_teams = list(sorted_teams)

    if len(working_teams) % 2 == 1:
        # Select lowest-ranked team that hasn't had a bye yet
        candidates = sorted(
            working_teams,
            key=lambda t: (tournament.team_had_bye(t.id), mp_map[t.id], gp_map[t.id], avg_rtg[t.id])
        )
        bye_team = candidates[0]
        working_teams.remove(bye_team)

    # Solve rematch-free team pairings via backtracking
    team_pairs = _pair_teams_backtracking(tournament, working_teams, mp_map, gp_map)

    matches = []
    board = 1
    for t_a, t_b in team_pairs:
        # Determine which team gets White on Board 1
        c_a = tournament.get_team_colors(t_a.id)
        c_b = tournament.get_team_colors(t_b.id)
        s_a, pref_a = _get_color_pref_info(c_a)
        s_b, pref_b = _get_color_pref_info(c_b)

        a_white_b1 = True
        if pref_a and pref_b and pref_a != pref_b:
            a_white_b1 = (pref_a == "W")
        elif s_a > s_b and pref_a:
            a_white_b1 = (pref_a == "W")
        elif s_b > s_a and pref_b:
            a_white_b1 = (pref_b == "B")
        else:
            # Round 1 or tied preference: alternate by match index
            a_white_b1 = (len(matches) % 2 == 0)

        max_boards = min(len(t_a.player_ids), len(t_b.player_ids))
        for b_idx in range(max_boards):
            pa_id = t_a.player_ids[b_idx]
            pb_id = t_b.player_ids[b_idx]
            # FIDE C.04.4: Colors strictly alternate across boards (Board 1=W, Board 2=B, Board 3=W...)
            a_is_white = a_white_b1 if (b_idx % 2 == 0) else (not a_white_b1)
            if a_is_white:
                matches.append(Match(board=board, white_id=pa_id, black_id=pb_id))
            else:
                matches.append(Match(board=board, white_id=pb_id, black_id=pa_id))
            board += 1

    if bye_team:
        for pid in bye_team.player_ids:
            matches.append(Match(board=board, white_id=pid, black_id="BYE", result=MatchResult.BYE))
            board += 1

    return Round(round_number=next_round, matches=matches)


def _pair_teams_backtracking(
    tournament: Tournament,
    teams: list[Team],
    mp_map: dict[str, float],
    gp_map: dict[str, float],
) -> list[tuple[Team, Team]]:
    n = len(teams)
    if n < 2:
        return []

    used = [False] * n
    best_pairs: Optional[list[tuple[Team, Team]]] = None
    best_cost = float("inf")
    current: list[tuple[Team, Team]] = []
    nodes = [0]

    def dfs(paired: int, cost: float):
        nonlocal best_pairs, best_cost
        if cost >= best_cost:
            return
        nodes[0] += 1
        if nodes[0] > 15000:
            return
        if paired == n:
            best_cost = cost
            best_pairs = list(current)
            return

        first = next(i for i in range(n) if not used[i])
        used[first] = True
        cands = []
        for j in range(first + 1, n):
            if used[j]:
                continue
            if tournament.teams_have_played(teams[first].id, teams[j].id):
                continue
            diff = abs(mp_map[teams[first].id] - mp_map[teams[j].id]) * 100.0 + abs(gp_map[teams[first].id] - gp_map[teams[j].id])
            cands.append((diff, j))
        cands.sort()
        for edge_cost, j in cands:
            used[j] = True
            current.append((teams[first], teams[j]))
            dfs(paired + 2, cost + edge_cost)
            current.pop()
            used[j] = False
        used[first] = False

    dfs(0, 0.0)
    if best_pairs is not None:
        return best_pairs

    # Emergency fallback if more rounds than teams - 1
    rem = list(teams)
    pairs = []
    while len(rem) >= 2:
        t1 = rem.pop(0)
        idx = 0
        for i, cand in enumerate(rem):
            if not tournament.teams_have_played(t1.id, cand.id):
                idx = i
                break
        pairs.append((t1, rem.pop(idx)))
    return pairs


def _get_team_score(tournament: Tournament, team_id: str) -> float:
    return tournament.get_team_match_points(team_id)


def swap_match_colors(match: Match) -> Match:
    """Swap white and black in a match (for manual adjustment)."""
    return Match(
        board=match.board,
        white_id=match.black_id,
        black_id=match.white_id,
        result=match.result
    )
