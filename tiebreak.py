"""
FIDE C.07 Tie-Break calculations (effective 1 March 2026).
Supports full unplayed rounds management (Art.16), dynamic Direct Encounter (Art.6),
true Fore-Buchholz (Art.8.3), exact half-up ARO rounding (Art.10.1), and Team standings.
"""
from decimal import Decimal, ROUND_HALF_UP
from models import Tournament, TieBreakType, MatchResult, UnplayedCategory, TournamentType


def _round_half_up(val: float) -> float:
    """Official FIDE Art.10.1 rounding: 0.5 rounds up to nearest integer."""
    return float(Decimal(str(val)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def calculate_tiebreaks(tournament: Tournament, player_id: str) -> dict[TieBreakType, float]:
    results = {}
    for tb in tournament.tiebreak_order:
        results[tb] = _calc_single(tournament, player_id, tb)
    return results


def calculate_all_standings(tournament: Tournament) -> list[dict]:
    """Calculate standings with FIDE C.07 Art.6 dynamic Direct Encounter resolution."""
    all_players = tournament.players
    standings = []
    for player in all_players:
        score = tournament.get_player_score(player.id)
        tiebreaks = calculate_tiebreaks(tournament, player.id)
        standings.append({"player": player, "score": score, "tiebreaks": tiebreaks})

    # Partition progressively by score, then by each tiebreak in order
    standings = _sort_with_dynamic_tiebreaks(tournament, standings)

    for i, entry in enumerate(standings):
        entry["rank"] = i + 1
    return standings


def _sort_with_dynamic_tiebreaks(tournament: Tournament, entries: list[dict]) -> list[dict]:
    """Sort entries by score descending, then apply each tiebreak sequentially so
    Direct Encounter (Art.6) is always evaluated strictly within the currently tied group.
    """
    # Step 0: group by total score descending
    entries.sort(key=lambda x: x["score"], reverse=True)
    groups = _partition_by_key(entries, lambda x: round(x["score"], 6))

    for tb in tournament.tiebreak_order:
        next_groups = []
        for grp in groups:
            if len(grp) <= 1:
                next_groups.append(grp)
                continue
            if tb == TieBreakType.DIRECT_ENCOUNTER:
                subgroups = _resolve_direct_encounter_group(tournament, grp)
                next_groups.extend(subgroups)
            else:
                grp.sort(key=lambda x: x["tiebreaks"].get(tb, 0.0), reverse=True)
                next_groups.extend(_partition_by_key(grp, lambda x: round(x["tiebreaks"].get(tb, 0.0), 6)))
        groups = next_groups

    return [item for grp in groups for item in grp]


def _partition_by_key(items: list[dict], key_fn) -> list[list[dict]]:
    if not items:
        return []
    groups = []
    current = [items[0]]
    current_val = key_fn(items[0])
    for item in items[1:]:
        val = key_fn(item)
        if val == current_val:
            current.append(item)
        else:
            groups.append(current)
            current = [item]
            current_val = val
    groups.append(current)
    return groups


def _resolve_direct_encounter_group(tournament: Tournament, group: list[dict]) -> list[list[dict]]:
    """FIDE C.07 Art.6 Direct Encounter on a tied subgroup.
    - Art.6.1.1: Excludes forfeit results.
    - Art.6.1.2: Averages multiple games between the same pair.
    - Art.6.2.1: If ALL players in the tied group played each other, rank by score within group.
    - Art.6.2.2: If NOT all met, a player is only ranked strictly ahead if their score in the
                 group already exceeds the maximum score any unplayed opponent could reach
                 (e.g. a player who beat EVERY other player in the tied group).
    """
    if len(group) <= 1:
        return [group]

    ids = [e["player"].id for e in group]
    id_set = set(ids)
    n = len(ids)

    # Map (p1, p2) -> list of scores p1 got vs p2 (over the board only)
    h2h: dict[tuple[str, str], list[float]] = {}
    for rnd in tournament.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if match.is_bye or not match.result.is_played:
                continue
            if match.white_id in id_set and match.black_id in id_set:
                h2h.setdefault((match.white_id, match.black_id), []).append(match.result.white_score)
                h2h.setdefault((match.black_id, match.white_id), []).append(match.result.black_score)

    # Check if every unordered pair met at least once
    total_pairs = n * (n - 1) // 2
    met_pairs = sum(
        1 for i in range(n) for j in range(i + 1, n)
        if (ids[i], ids[j]) in h2h
    )

    de_scores: dict[str, float] = {}
    games_in_group: dict[str, int] = {}
    for pid in ids:
        s = 0.0
        g = 0
        for other in ids:
            if other == pid:
                continue
            res_list = h2h.get((pid, other))
            if res_list:
                s += sum(res_list) / len(res_list)
                g += 1
        de_scores[pid] = s
        games_in_group[pid] = g

    if met_pairs == total_pairs:
        # Art.6.2.1: Full round-robin among tied players -> rank by DE score
        for e in group:
            e["tiebreaks"][TieBreakType.DIRECT_ENCOUNTER] = de_scores[e["player"].id]
        group.sort(key=lambda e: de_scores[e["player"].id], reverse=True)
        subgroups = _partition_by_key(group, lambda e: round(de_scores[e["player"].id], 6))
        # Recursively apply DE on smaller remaining tied subgroups if strict progress was made
        if len(subgroups) > 1:
            refined = []
            for sg in subgroups:
                refined.extend(_resolve_direct_encounter_group(tournament, sg))
            return refined
        return subgroups

    # Art.6.2.2: Incomplete meetings — check if anyone has an uncatchable lead or indisputable last place
    max_possible = {pid: de_scores[pid] + ((n - 1) - games_in_group[pid]) for pid in ids}
    strict_top = [
        e for e in group
        if all(
            de_scores[e["player"].id] > max_possible[other] + 1e-6
            for other in ids if other != e["player"].id
        )
    ]
    if strict_top:
        top_ids = {e["player"].id for e in strict_top}
        rest = [e for e in group if e["player"].id not in top_ids]
        for e in group:
            e["tiebreaks"][TieBreakType.DIRECT_ENCOUNTER] = de_scores[e["player"].id]
        return [strict_top] + _resolve_direct_encounter_group(tournament, rest)

    # Cannot reliably break tie by DE -> keep group intact, display 0.0
    for e in group:
        e["tiebreaks"][TieBreakType.DIRECT_ENCOUNTER] = 0.0
    return [group]


def _sort_key(entry: dict, tiebreak_order: list[TieBreakType]) -> tuple:
    key = [entry["score"]]
    for tb in tiebreak_order:
        key.append(entry["tiebreaks"].get(tb, 0.0))
    return tuple(key)


_DISPATCH = {}  # filled after function definitions


def _calc_single(tournament: Tournament, player_id: str, tb_type: TieBreakType) -> float:
    fn = _DISPATCH.get(tb_type)
    return fn(tournament, player_id) if fn else 0.0


# ═══════════════════════════════════════════════════════════════════════════════
# HELPERS — Unplayed Rounds (Art.16)
# ═══════════════════════════════════════════════════════════════════════════════

def _get_opponent_scores_art16(tournament: Tournament, player_id: str) -> list[dict]:
    """Get opponent contribution list for Buchholz family, respecting Art.16.
    Returns list of dicts: {score, is_dummy, is_vur, round_number}.
    """
    round_info = tournament.get_player_round_info(player_id)
    completed_rounds = len(round_info)
    unplayed = dict(tournament.classify_unplayed_rounds(player_id))
    player_score = tournament.get_player_score(player_id)
    entries = []

    for entry in round_info:
        rnd_num = entry["round_number"]

        if rnd_num in unplayed:
            # Art.16.4: dummy opponent
            cat = unplayed[rnd_num]
            dummy = player_score
            if cat in (UnplayedCategory.FORFEIT_WIN, UnplayedCategory.FORFEIT_LOSS):
                opp_id = tournament.get_forfeit_scheduled_opponent(player_id, rnd_num)
                if opp_id:
                    adj = tournament.get_adjusted_score(opp_id)
                    dummy = min(dummy, adj)
            else:
                # Art.16.4.2: cap dummy at 50% of completed rounds so far
                # (equals 0.5 * num_rounds at tournament completion, preventing mid-tournament inflation)
                dummy = min(dummy, 0.5 * completed_rounds)

            is_vur = cat in (UnplayedCategory.REQUESTED_BYE_ACTIVE,
                             UnplayedCategory.REQUESTED_BYE_TERMINAL,
                             UnplayedCategory.FORFEIT_LOSS)
            entries.append({"score": dummy, "is_dummy": True, "is_vur": is_vur, "round_number": rnd_num})
        elif entry["opponent_id"]:
            opp_score = tournament.get_adjusted_score(entry["opponent_id"])
            entries.append({"score": opp_score, "is_dummy": False, "is_vur": False, "round_number": rnd_num})

    return entries


# ═══════════════════════════════════════════════════════════════════════════════
# BUCHHOLZ FAMILY (Art.8, Type C)
# ═══════════════════════════════════════════════════════════════════════════════

def _buchholz(t: Tournament, pid: str) -> float:
    return sum(e["score"] for e in _get_opponent_scores_art16(t, pid))


def _buchholz_cut1(t: Tournament, pid: str) -> float:
    entries = _get_opponent_scores_art16(t, pid)
    if not entries:
        return 0.0
    return _apply_cut(entries, 1, cut_high=False)


def _buchholz_cut2(t: Tournament, pid: str) -> float:
    entries = _get_opponent_scores_art16(t, pid)
    if not entries:
        return 0.0
    return _apply_cut(entries, 2, cut_high=False)


def _buchholz_median1(t: Tournament, pid: str) -> float:
    """Buchholz Median-1 (Art.8.1 / Art.16.5): drop 1 lowest (VUR-first) and 1 highest."""
    entries = _get_opponent_scores_art16(t, pid)
    if len(entries) <= 2:
        return sum(e["score"] for e in entries)
    return _apply_median_cut(entries, 1)


def _buchholz_median2(t: Tournament, pid: str) -> float:
    """Buchholz Median-2 (Art.8.1 / Art.16.5): drop 2 lowest (VUR-first) and 2 highest."""
    entries = _get_opponent_scores_art16(t, pid)
    if len(entries) <= 4:
        return sum(e["score"] for e in entries)
    return _apply_median_cut(entries, 2)


def _apply_median_cut(entries: list[dict], n_each_side: int) -> float:
    """Cut n_each_side lowest (respecting Art.16.5.1 VUR-first rule) and n_each_side highest."""
    remaining = list(entries)
    # 1. Cut lowest n_each_side with VUR priority
    vur = sorted([e for e in remaining if e["is_vur"]], key=lambda e: e["score"])
    non_vur = sorted([e for e in remaining if not e["is_vur"]], key=lambda e: e["score"])
    to_remove_low = (vur + non_vur)[:n_each_side]
    for item in to_remove_low:
        remaining.remove(item)
    # 2. Cut highest n_each_side from remaining
    remaining.sort(key=lambda e: e["score"])
    if len(remaining) > n_each_side:
        remaining = remaining[:-n_each_side]
    else:
        return 0.0
    return sum(e["score"] for e in remaining)


def _avg_opp_buchholz(t: Tournament, pid: str) -> float:
    """AOB: Average of opponents' Buchholz (Art.8.2). Only over-the-board opponents."""
    opponents = t.get_player_opponents(pid)
    if not opponents:
        return 0.0
    bh_scores = [_buchholz(t, opp_id) for opp_id, _, _ in opponents]
    if not bh_scores:
        return 0.0
    avg = Decimal(str(sum(bh_scores))) / Decimal(str(len(bh_scores)))
    return float(avg.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _fore_buchholz(t: Tournament, pid: str) -> float:
    """FB (FIDE C.07 Art.8.3): Buchholz calculated as if all paired games in the final round
    ended in draws (0.5 each), enabling tie-break projection once final-round pairings exist.
    """
    final_rnd_num = t.num_rounds

    def fore_adjusted_score(player_id: str) -> float:
        round_info = t.get_player_round_info(player_id)
        unplayed = dict(t.classify_unplayed_rounds(player_id))
        total = 0.0
        has_final = False
        for entry in round_info:
            rn = entry["round_number"]
            if rn == final_rnd_num:
                has_final = True
                if rn in unplayed:
                    cat = unplayed[rn]
                    total += 0.5 if cat == UnplayedCategory.REQUESTED_BYE_TERMINAL else entry["points_scored"]
                else:
                    # Art.8.3: Treat final-round paired game as a draw (0.5)
                    total += 0.5
            else:
                if rn in unplayed and unplayed[rn] == UnplayedCategory.REQUESTED_BYE_TERMINAL:
                    total += 0.5
                else:
                    total += entry["points_scored"]
        # If final round is paired but not yet completed, add +0.5 for paired players
        if not has_final:
            final_rnd = next((r for r in t.rounds if r.round_number == final_rnd_num), None)
            if final_rnd:
                for m in final_rnd.matches:
                    if m.white_id == player_id or m.black_id == player_id:
                        if m.is_bye:
                            total += m.result.white_score if m.white_id == player_id else 0.0
                        else:
                            total += 0.5
                        break
        return total

    # Sum fore-adjusted scores of all opponents (including final-round opponent if paired)
    fb = 0.0
    seen_rounds = set()
    player_fore_score = fore_adjusted_score(pid)
    unplayed = dict(t.classify_unplayed_rounds(pid))
    p_round_info = t.get_player_round_info(pid)
    fb_rounds = len(p_round_info)
    if final_rnd_num not in {e["round_number"] for e in p_round_info}:
        if any(r.round_number == final_rnd_num for r in t.rounds):
            fb_rounds += 1

    for entry in p_round_info:
        rn = entry["round_number"]
        seen_rounds.add(rn)
        if rn in unplayed:
            cat = unplayed[rn]
            dummy = player_fore_score
            if cat in (UnplayedCategory.FORFEIT_WIN, UnplayedCategory.FORFEIT_LOSS):
                opp_id = t.get_forfeit_scheduled_opponent(pid, rn)
                if opp_id:
                    dummy = min(dummy, fore_adjusted_score(opp_id))
            else:
                dummy = min(dummy, 0.5 * fb_rounds)
            fb += dummy
        elif entry["opponent_id"]:
            fb += fore_adjusted_score(entry["opponent_id"])

    # Include paired (uncompleted) final round opponent if present
    if final_rnd_num not in seen_rounds:
        final_rnd = next((r for r in t.rounds if r.round_number == final_rnd_num), None)
        if final_rnd:
            for m in final_rnd.matches:
                if m.white_id == pid and m.black_id != "BYE":
                    fb += fore_adjusted_score(m.black_id)
                    break
                elif m.black_id == pid:
                    fb += fore_adjusted_score(m.white_id)
                    break
                elif m.white_id == pid and m.black_id == "BYE":
                    fb += min(player_fore_score, 0.5 * fb_rounds)
                    break

    return fb


def _apply_cut(entries: list[dict], n_cut: int, cut_high: bool = False) -> float:
    """Apply Cut modifier with VUR exception (Art.16.5).
    When cutting lowest: prefer VUR entries per Art.16.5.1.
    """
    total = sum(e["score"] for e in entries)
    sorted_entries = sorted(entries, key=lambda e: e["score"])

    if cut_high:
        sorted_entries = list(reversed(sorted_entries))

    cut_count = 0
    cut_sum = 0.0
    # Art.16.5.1: VUR entries should be cut first
    vur_entries = [e for e in sorted_entries if e["is_vur"]]
    non_vur_entries = [e for e in sorted_entries if not e["is_vur"]]

    # Cut VUR entries first (lowest among them)
    vur_sorted = sorted(vur_entries, key=lambda e: e["score"])
    for e in vur_sorted:
        if cut_count >= n_cut:
            break
        cut_sum += e["score"]
        cut_count += 1

    # If still need to cut more, cut from non-VUR
    if cut_count < n_cut:
        non_vur_sorted = sorted(non_vur_entries, key=lambda e: e["score"])
        for e in non_vur_sorted:
            if cut_count >= n_cut:
                break
            cut_sum += e["score"]
            cut_count += 1

    return total - cut_sum


# ═══════════════════════════════════════════════════════════════════════════════
# SONNEBORN-BERGER (Art.9.1, Type BC)
# ═══════════════════════════════════════════════════════════════════════════════

def _sonneborn_berger(t: Tournament, pid: str) -> float:
    """SB: Sum of (adjusted_opp_score × points_scored_vs_opponent)."""
    opponents = t.get_player_opponents(pid)
    sb = 0.0
    for opp_id, score_vs, color in opponents:
        opp_adj = t.get_adjusted_score(opp_id)
        sb += opp_adj * score_vs

    # Add dummy contributions for unplayed rounds
    unplayed = dict(t.classify_unplayed_rounds(pid))
    player_score = t.get_player_score(pid)
    round_info = t.get_player_round_info(pid)
    completed_rounds = len(round_info)

    for entry in round_info:
        rnd_num = entry["round_number"]
        if rnd_num not in unplayed:
            continue
        cat = unplayed[rnd_num]
        dummy = player_score
        if cat in (UnplayedCategory.FORFEIT_WIN, UnplayedCategory.FORFEIT_LOSS):
            opp_id = t.get_forfeit_scheduled_opponent(pid, rnd_num)
            if opp_id:
                dummy = min(dummy, t.get_adjusted_score(opp_id))
        else:
            dummy = min(dummy, 0.5 * completed_rounds)
        sb += dummy * entry["points_scored"]

    return sb


def _sonneborn_berger_cut1(t: Tournament, pid: str) -> float:
    """SB-C1: SB minus the contribution from the opponent with the lowest score."""
    opponents = t.get_player_opponents(pid)
    contributions = []
    for opp_id, score_vs, _ in opponents:
        opp_adj = t.get_adjusted_score(opp_id)
        contributions.append({"value": opp_adj * score_vs, "opp_score": opp_adj, "is_vur": False})

    unplayed = dict(t.classify_unplayed_rounds(pid))
    player_score = t.get_player_score(pid)
    round_info = t.get_player_round_info(pid)
    completed_rounds = len(round_info)
    for entry in round_info:
        rnd_num = entry["round_number"]
        if rnd_num not in unplayed:
            continue
        cat = unplayed[rnd_num]
        dummy = player_score
        if cat in (UnplayedCategory.FORFEIT_WIN, UnplayedCategory.FORFEIT_LOSS):
            opp_id = t.get_forfeit_scheduled_opponent(pid, rnd_num)
            if opp_id:
                dummy = min(dummy, t.get_adjusted_score(opp_id))
        else:
            dummy = min(dummy, 0.5 * completed_rounds)
        is_vur = cat in (UnplayedCategory.REQUESTED_BYE_ACTIVE,
                         UnplayedCategory.REQUESTED_BYE_TERMINAL,
                         UnplayedCategory.FORFEIT_LOSS)
        contributions.append({"value": dummy * entry["points_scored"], "opp_score": dummy, "is_vur": is_vur})

    if not contributions:
        return 0.0

    total = sum(c["value"] for c in contributions)
    # Art.16.5.1 for SB: cut higher of (lowest VUR contribution, lowest overall contribution)
    vur_contribs = [c for c in contributions if c["is_vur"]]
    min_overall = min(contributions, key=lambda c: c["opp_score"])

    if vur_contribs:
        min_vur = min(vur_contribs, key=lambda c: c["value"])
        cut_val = max(min_vur["value"], min_overall["value"])
    else:
        cut_val = min_overall["value"]

    return total - cut_val


# ═══════════════════════════════════════════════════════════════════════════════
# KOYA SYSTEM (Art.9.2, Type BC) — Round Robin only
# ═══════════════════════════════════════════════════════════════════════════════

def _koya(t: Tournament, pid: str) -> float:
    """KS (Art.9.2): Points against opponents who scored ≥50% of max possible score."""
    if t.tournament_type == TournamentType.ROUND_ROBIN and len(t.players) >= 2:
        max_score = (len(t.players) - 1) * (2 if t.is_double_round_robin else 1)
    else:
        max_score = t.num_rounds
    threshold = max_score * 0.5
    total = 0.0
    opponents = t.get_player_opponents(pid)
    for opp_id, score_vs, _ in opponents:
        opp_score = t.get_player_score(opp_id)
        if opp_score >= threshold - 1e-6:
            total += score_vs
    return total


# ═══════════════════════════════════════════════════════════════════════════════
# DIRECT ENCOUNTER (Art.6, Type A)
# ═══════════════════════════════════════════════════════════════════════════════

def _direct_encounter(t: Tournament, pid: str) -> float:
    """DE: Score against players with the same total score.
    Art.6.1.1: forfeit results excluded unless tournament rules say otherwise.
    Art.6.1.2: if played more than once, use average.
    """
    player_score = t.get_player_score(pid)
    # Find all players with the same score
    same_score_ids = set()
    for p in t.players:
        if p.id != pid and abs(t.get_player_score(p.id) - player_score) < 0.001:
            same_score_ids.add(p.id)

    if not same_score_ids:
        return 0.0

    # Collect per-opponent results
    opp_results: dict[str, list[float]] = {}
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if match.is_bye or match.result.is_forfeit:  # Art.6.1.1: exclude forfeits
                continue
            if match.white_id == pid and match.black_id in same_score_ids:
                opp_results.setdefault(match.black_id, []).append(match.result.white_score)
            elif match.black_id == pid and match.white_id in same_score_ids:
                opp_results.setdefault(match.white_id, []).append(match.result.black_score)

    de = 0.0
    for opp_id, scores in opp_results.items():
        if len(scores) > 1:
            de += sum(scores) / len(scores)  # Art.6.1.2: average
        else:
            de += scores[0]
    return de


# ═══════════════════════════════════════════════════════════════════════════════
# TYPE B TIE-BREAKS (Art.7 — Participant's Own Record)
# ═══════════════════════════════════════════════════════════════════════════════

def _num_wins(t: Tournament, pid: str) -> float:
    """WIN (Art.7.1): Rounds where player obtains as many points as awarded for a win."""
    wins = 0.0
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if match.white_id == pid and match.result.white_score >= 1.0:
                wins += 1
            elif match.black_id == pid and match.result.black_score >= 1.0:
                wins += 1
    return wins


def _games_won(t: Tournament, pid: str) -> float:
    """WON (Art.7.2): Games won over the board."""
    wins = 0.0
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if not match.result.is_played:
                continue
            if match.white_id == pid and match.result == MatchResult.WHITE_WIN:
                wins += 1
            elif match.black_id == pid and match.result == MatchResult.BLACK_WIN:
                wins += 1
    return wins


def _black_played_games(t: Tournament, pid: str) -> float:
    """BPG (Art.7.3): Number of games played over the board with black pieces."""
    count = 0.0
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if not match.result.is_played:
                continue
            if match.black_id == pid:
                count += 1
    return count


def _black_wins(t: Tournament, pid: str) -> float:
    """BWG (Art.7.4): Games won over the board with black pieces."""
    wins = 0.0
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if not match.result.is_played:
                continue
            if match.black_id == pid and match.result == MatchResult.BLACK_WIN:
                wins += 1
    return wins


def _progressive_score(t: Tournament, pid: str) -> float:
    """PS (Art.7.5): Sum of cumulative scores after each round."""
    completed = sorted([r for r in t.rounds if r.is_completed], key=lambda r: r.round_number)
    ps = 0.0
    for rnd in completed:
        ps += t.get_player_score_after_round(pid, rnd.round_number)
    return ps


def _rounds_elected_play(t: Tournament, pid: str) -> float:
    """REP (Art.7.6): Rounds minus half-point-byes, zero-point-byes, and forfeit losses."""
    completed = [r for r in t.rounds if r.is_completed]
    total = len(completed)
    unplayed = dict(t.classify_unplayed_rounds(pid))
    deductions = 0
    for rnd_num, cat in unplayed.items():
        if cat in (UnplayedCategory.REQUESTED_BYE_ACTIVE, UnplayedCategory.REQUESTED_BYE_TERMINAL,
                   UnplayedCategory.FORFEIT_LOSS):
            deductions += 1
    return float(total - deductions)


def _standard_points(t: Tournament, pid: str) -> float:
    """STD (Art.7.7): Standard chess scoring (1 win/forfeit-win/full-bye, 0.5 draw/half-bye, 0 loss/zero-bye)."""
    std = 0.0
    for rnd in t.rounds:
        if not rnd.is_completed:
            continue
        for match in rnd.matches:
            if match.white_id == pid:
                std += match.result.white_score
                break
            elif match.black_id == pid:
                std += match.result.black_score
                break
    return std


def _tournament_pairing_num(t: Tournament, pid: str) -> float:
    """TPN (Art.7.8): Negative pairing number (lower = better, sorted descending)."""
    return float(-t.get_player_pairing_number(pid))


# ═══════════════════════════════════════════════════════════════════════════════
# RATING-BASED (Art.10)
# ═══════════════════════════════════════════════════════════════════════════════

def _avg_rating_opp(t: Tournament, pid: str) -> float:
    """ARO (Art.10.1): Average rating of opponents played over the board (0.5 rounds up)."""
    opponents = t.get_player_opponents(pid)
    ratings = []
    for opp_id, _, _ in opponents:
        p = t.get_player_by_id(opp_id)
        if p and p.rating > 0:
            ratings.append(p.rating)
    if not ratings:
        return 0.0
    avg = sum(ratings) / len(ratings)
    return _round_half_up(avg)


def _avg_rating_opp_cut1(t: Tournament, pid: str) -> float:
    """ARO-C1: ARO excluding the lowest-rated opponent (0.5 rounds up)."""
    opponents = t.get_player_opponents(pid)
    ratings = []
    for opp_id, _, _ in opponents:
        p = t.get_player_by_id(opp_id)
        if p and p.rating > 0:
            ratings.append(p.rating)
    if len(ratings) <= 1:
        return float(sum(ratings)) if ratings else 0.0
    ratings.sort()
    ratings = ratings[1:]  # cut lowest
    return _round_half_up(sum(ratings) / len(ratings))


def calculate_player_performance(rated_opp_ratings: list[int], rated_score: float) -> float:
    """Single source of truth for FIDE C.07 Art.10.2 / B.02 Tournament Performance Rating (TPR).
    Uses official half-up rounding for both percentage lookup and final integer Rp.
    """
    if not rated_opp_ratings:
        return 0.0
    aro = sum(rated_opp_ratings) / len(rated_opp_ratings)
    pct = float((Decimal(str(rated_score)) / Decimal(str(len(rated_opp_ratings)))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    return _round_half_up(aro + _percentage_to_rd(pct))


def _tournament_performance(t: Tournament, pid: str) -> float:
    """TPR (Art.10.2): ARO + RD(fractional score) with official half-up rounding."""
    opponents = t.get_player_opponents(pid)
    if not opponents:
        return 0.0
    ratings, total_score = [], 0.0
    for opp_id, score_vs, _ in opponents:
        p = t.get_player_by_id(opp_id)
        if p and p.rating > 0:
            ratings.append(p.rating)
            total_score += score_vs
    return calculate_player_performance(ratings, total_score)


def _rating_tiebreak(t: Tournament, pid: str) -> float:
    """RTNG (Art.10.6): Player's own rating."""
    p = t.get_player_by_id(pid)
    return float(p.rating) if p else 0.0


def _percentage_to_rd(percentage: float) -> float:
    """Convert scoring percentage to rating difference (FIDE conversion table)."""
    _TABLE = [
        (1.00, 800), (0.99, 677), (0.98, 589), (0.97, 538), (0.96, 501),
        (0.95, 470), (0.94, 444), (0.93, 422), (0.92, 401), (0.91, 383),
        (0.90, 366), (0.89, 351), (0.88, 336), (0.87, 322), (0.86, 309),
        (0.85, 296), (0.84, 284), (0.83, 273), (0.82, 262), (0.81, 251),
        (0.80, 240), (0.79, 230), (0.78, 220), (0.77, 211), (0.76, 202),
        (0.75, 193), (0.74, 184), (0.73, 175), (0.72, 166), (0.71, 158),
        (0.70, 149), (0.69, 141), (0.68, 133), (0.67, 125), (0.66, 117),
        (0.65, 110), (0.64, 102), (0.63, 95), (0.62, 87), (0.61, 80),
        (0.60, 72), (0.59, 65), (0.58, 57), (0.57, 50), (0.56, 43),
        (0.55, 36), (0.54, 29), (0.53, 21), (0.52, 14), (0.51, 7),
        (0.50, 0),
        (0.49, -7), (0.48, -14), (0.47, -21), (0.46, -29), (0.45, -36),
        (0.44, -43), (0.43, -50), (0.42, -57), (0.41, -65), (0.40, -72),
        (0.39, -80), (0.38, -87), (0.37, -95), (0.36, -102), (0.35, -110),
        (0.34, -117), (0.33, -125), (0.32, -133), (0.31, -141), (0.30, -149),
        (0.29, -158), (0.28, -166), (0.27, -175), (0.26, -184), (0.25, -193),
        (0.24, -202), (0.23, -211), (0.22, -220), (0.21, -230), (0.20, -240),
        (0.19, -251), (0.18, -262), (0.17, -273), (0.16, -284), (0.15, -296),
        (0.14, -309), (0.13, -322), (0.12, -336), (0.11, -351), (0.10, -366),
        (0.09, -383), (0.08, -401), (0.07, -422), (0.06, -444), (0.05, -470),
        (0.04, -501), (0.03, -538), (0.02, -589), (0.01, -677), (0.00, -800),
    ]
    closest = min(_TABLE, key=lambda x: abs(x[0] - percentage))
    return closest[1]


# ═══════════════════════════════════════════════════════════════════════════════
# DISPATCH TABLE
# ═══════════════════════════════════════════════════════════════════════════════

_DISPATCH = {
    TieBreakType.BUCHHOLZ: _buchholz,
    TieBreakType.BUCHHOLZ_CUT1: _buchholz_cut1,
    TieBreakType.BUCHHOLZ_CUT2: _buchholz_cut2,
    TieBreakType.BUCHHOLZ_MEDIAN1: _buchholz_median1,
    TieBreakType.BUCHHOLZ_MEDIAN2: _buchholz_median2,
    TieBreakType.AVG_OPP_BUCHHOLZ: _avg_opp_buchholz,
    TieBreakType.FORE_BUCHHOLZ: _fore_buchholz,
    TieBreakType.SONNEBORN_BERGER: _sonneborn_berger,
    TieBreakType.SONNEBORN_BERGER_CUT1: _sonneborn_berger_cut1,
    TieBreakType.KOYA: _koya,
    TieBreakType.DIRECT_ENCOUNTER: _direct_encounter,
    TieBreakType.NUM_WINS: _num_wins,
    TieBreakType.GAMES_WON: _games_won,
    TieBreakType.BLACK_PLAYED_GAMES: _black_played_games,
    TieBreakType.BLACK_WINS: _black_wins,
    TieBreakType.PROGRESSIVE_SCORE: _progressive_score,
    TieBreakType.ROUNDS_ELECTED_PLAY: _rounds_elected_play,
    TieBreakType.STANDARD_POINTS: _standard_points,
    TieBreakType.TOURNAMENT_PAIRING_NUM: _tournament_pairing_num,
    TieBreakType.AVG_RATING_OPP: _avg_rating_opp,
    TieBreakType.AVG_RATING_OPP_CUT1: _avg_rating_opp_cut1,
    TieBreakType.TOURNAMENT_PERFORMANCE: _tournament_performance,
    TieBreakType.RATING: _rating_tiebreak,
}


# ═══════════════════════════════════════════════════════════════════════════════
# TEAM STANDINGS (FIDE C.04.4 — Match Points, Game Points, Team Buchholz)
# ═══════════════════════════════════════════════════════════════════════════════

def calculate_team_standings(tournament: Tournament) -> list[dict]:
    """Calculate team standings ordered by Match Points (2-1-0), Game Points, Team Buchholz."""
    mp_map = {tm.id: tournament.get_team_match_points(tm.id) for tm in tournament.teams}
    gp_map = {tm.id: tournament.get_team_game_points(tm.id) for tm in tournament.teams}
    completed_rounds = sum(1 for r in tournament.rounds if r.is_completed)

    standings = []
    for tm in tournament.teams:
        team_bh = 0.0
        for rnd in tournament.rounds:
            if not rnd.is_completed:
                continue
            res = tournament.get_team_match_result(tm.id, rnd)
            if not res:
                continue
            opp_tid = res[0]
            if opp_tid == "BYE":
                # FIDE C.07 Art.16.4.2 for Team Swiss (draw = 1.0 MP per round)
                team_bh += min(mp_map[tm.id], 1.0 * completed_rounds)
            elif opp_tid in mp_map:
                team_bh += mp_map[opp_tid]
        standings.append({
            "team": tm,
            "match_points": mp_map[tm.id],
            "game_points": gp_map[tm.id],
            "team_buchholz": team_bh,
        })

    standings.sort(
        key=lambda x: (x["match_points"], x["game_points"], x["team_buchholz"]),
        reverse=True,
    )
    for i, entry in enumerate(standings, 1):
        entry["rank"] = i
    return standings
