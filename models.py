"""
Data models for Swiss Chess Tournament Manager.
Updated for FIDE C.07 (effective 1 March 2026).
"""
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional
import uuid


class TournamentType(Enum):
    SWISS = "swiss"
    ROUND_ROBIN = "round_robin"
    TEAM_SWISS = "team_swiss"


class MatchResult(Enum):
    NONE = "none"
    WHITE_WIN = "1-0"
    BLACK_WIN = "0-1"
    DRAW = "1/2-1/2"
    WHITE_FORFEIT = "0-1f"       # White loses by forfeit
    BLACK_FORFEIT = "1-0f"       # Black loses by forfeit (White wins by forfeit)
    DOUBLE_FORFEIT = "0-0f"
    BYE = "bye"                  # Pairing-allocated bye (full point)
    HALF_POINT_BYE = "bye_half"  # Requested half-point bye
    ZERO_POINT_BYE = "bye_zero"  # Requested zero-point bye / withdrawal round

    @property
    def white_score(self) -> float:
        scores = {
            MatchResult.NONE: 0.0,
            MatchResult.WHITE_WIN: 1.0,
            MatchResult.BLACK_WIN: 0.0,
            MatchResult.DRAW: 0.5,
            MatchResult.WHITE_FORFEIT: 0.0,
            MatchResult.BLACK_FORFEIT: 1.0,
            MatchResult.DOUBLE_FORFEIT: 0.0,
            MatchResult.BYE: 1.0,
            MatchResult.HALF_POINT_BYE: 0.5,
            MatchResult.ZERO_POINT_BYE: 0.0,
        }
        return scores[self]

    @property
    def black_score(self) -> float:
        scores = {
            MatchResult.NONE: 0.0,
            MatchResult.WHITE_WIN: 0.0,
            MatchResult.BLACK_WIN: 1.0,
            MatchResult.DRAW: 0.5,
            MatchResult.WHITE_FORFEIT: 1.0,
            MatchResult.BLACK_FORFEIT: 0.0,
            MatchResult.DOUBLE_FORFEIT: 0.0,
            MatchResult.BYE: 0.0,
            MatchResult.HALF_POINT_BYE: 0.0,
            MatchResult.ZERO_POINT_BYE: 0.0,
        }
        return scores[self]

    @property
    def is_played(self) -> bool:
        """Game was actually played over the board."""
        return self in (MatchResult.WHITE_WIN, MatchResult.BLACK_WIN, MatchResult.DRAW)

    @property
    def is_forfeit(self) -> bool:
        return self in (MatchResult.WHITE_FORFEIT, MatchResult.BLACK_FORFEIT, MatchResult.DOUBLE_FORFEIT)

    @property
    def is_forfeit_win(self) -> bool:
        """One side won by forfeit (FIDE Art.16.2.2)."""
        return self in (MatchResult.BLACK_FORFEIT, MatchResult.WHITE_FORFEIT)

    @property
    def is_forfeit_loss(self) -> bool:
        """One side lost by forfeit (FIDE Art.16.2.4)."""
        return self in (MatchResult.WHITE_FORFEIT, MatchResult.BLACK_FORFEIT, MatchResult.DOUBLE_FORFEIT)

    @property
    def is_bye(self) -> bool:
        return self in (MatchResult.BYE, MatchResult.HALF_POINT_BYE, MatchResult.ZERO_POINT_BYE)

    @property
    def is_requested_bye(self) -> bool:
        """Half-point or zero-point bye requested by player (FIDE Art.16.1.1)."""
        return self in (MatchResult.HALF_POINT_BYE, MatchResult.ZERO_POINT_BYE)

    @property
    def is_decided(self) -> bool:
        return self != MatchResult.NONE

    @property
    def is_unplayed(self) -> bool:
        """Round where no game was played (FIDE Art.15.1)."""
        return self in (
            MatchResult.WHITE_FORFEIT, MatchResult.BLACK_FORFEIT,
            MatchResult.DOUBLE_FORFEIT,
            MatchResult.BYE, MatchResult.HALF_POINT_BYE, MatchResult.ZERO_POINT_BYE,
        )


class Title(Enum):
    NONE = ""
    GM = "GM"
    IM = "IM"
    FM = "FM"
    CM = "CM"
    WGM = "WGM"
    WIM = "WIM"
    WFM = "WFM"
    WCM = "WCM"
    NM = "NM"


class TieBreakType(Enum):
    # ── Buchholz family (Type C) ──
    BUCHHOLZ = "BH"
    BUCHHOLZ_CUT1 = "BH-C1"
    BUCHHOLZ_CUT2 = "BH-C2"
    BUCHHOLZ_MEDIAN1 = "BH-M1"
    BUCHHOLZ_MEDIAN2 = "BH-M2"
    AVG_OPP_BUCHHOLZ = "AOB"
    FORE_BUCHHOLZ = "FB"

    # ── Participant + Opponent based (Type BC) ──
    SONNEBORN_BERGER = "SB"
    SONNEBORN_BERGER_CUT1 = "SB-C1"
    KOYA = "KS"

    # ── Direct Encounter (Type A) ──
    DIRECT_ENCOUNTER = "DE"

    # ── Participant's own record (Type B) ──
    NUM_WINS = "WIN"
    GAMES_WON = "WON"
    BLACK_PLAYED_GAMES = "BPG"
    BLACK_WINS = "BWG"
    PROGRESSIVE_SCORE = "PS"
    ROUNDS_ELECTED_PLAY = "REP"
    STANDARD_POINTS = "STD"
    TOURNAMENT_PAIRING_NUM = "TPN"

    # ── Rating-based (Type D/DB) ──
    AVG_RATING_OPP = "ARO"
    AVG_RATING_OPP_CUT1 = "ARO-C1"
    TOURNAMENT_PERFORMANCE = "TPR"
    RATING = "RTNG"

    @property
    def display_name(self) -> str:
        names = {
            TieBreakType.BUCHHOLZ: "Buchholz",
            TieBreakType.BUCHHOLZ_CUT1: "Buchholz Cut-1",
            TieBreakType.BUCHHOLZ_CUT2: "Buchholz Cut-2",
            TieBreakType.BUCHHOLZ_MEDIAN1: "Buchholz Median-1",
            TieBreakType.BUCHHOLZ_MEDIAN2: "Buchholz Median-2",
            TieBreakType.AVG_OPP_BUCHHOLZ: "Ort. Rakip Buchholz",
            TieBreakType.FORE_BUCHHOLZ: "Fore Buchholz",
            TieBreakType.SONNEBORN_BERGER: "Sonneborn-Berger",
            TieBreakType.SONNEBORN_BERGER_CUT1: "Sonneborn-Berger Cut-1",
            TieBreakType.KOYA: "Koya Sistemi",
            TieBreakType.DIRECT_ENCOUNTER: "Kişisel Karşılaşma",
            TieBreakType.NUM_WINS: "Galibiyet Sayısı",
            TieBreakType.GAMES_WON: "Masa Başı Galibiyet",
            TieBreakType.BLACK_PLAYED_GAMES: "Siyah Oynanan Maç",
            TieBreakType.BLACK_WINS: "Siyah Galibiyet",
            TieBreakType.PROGRESSIVE_SCORE: "Kümülatif Puan",
            TieBreakType.ROUNDS_ELECTED_PLAY: "Oynamayı Seçilen Turlar",
            TieBreakType.STANDARD_POINTS: "Standart Puan",
            TieBreakType.TOURNAMENT_PAIRING_NUM: "Eşleştirme Numarası",
            TieBreakType.AVG_RATING_OPP: "Ort. Rakip Rating",
            TieBreakType.AVG_RATING_OPP_CUT1: "Ort. Rakip Rating Cut-1",
            TieBreakType.TOURNAMENT_PERFORMANCE: "Performans Rating",
            TieBreakType.RATING: "Rating",
        }
        return names.get(self, self.value)


TSF_2025_DEFAULT_TIEBREAKS = [
    TieBreakType.BUCHHOLZ_CUT1,
    TieBreakType.BUCHHOLZ,
    TieBreakType.SONNEBORN_BERGER,
    TieBreakType.DIRECT_ENCOUNTER,
    TieBreakType.NUM_WINS,
    TieBreakType.BLACK_WINS,
]


@dataclass
class Player:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ""
    surname: str = ""
    rating: int = 0
    ukd: int = 0
    elo: int = 0
    title: Title = Title.NONE
    club: str = ""
    birth_year: int = 0
    fide_id: str = ""
    team_id: str = ""
    gender: str = ""  # "M", "F", or ""
    federation: str = "TUR"
    k_factor: int = 0  # 0 = auto per FIDE B.02 (40 / 20 / 10)
    requested_byes: dict[int, str] = field(default_factory=dict)  # {round_num: "H" or "Z"}
    is_active: bool = True
    is_registered: bool = False
    withdrawn_after_round: int = 0  # 0 = not withdrawn; >0 = last round played

    def update_rating(self):
        max_val = max(self.ukd, self.elo)
        if max_val > 0:
            self.rating = max_val


    @property
    def full_name(self) -> str:
        return f"{self.surname}, {self.name}".strip(", ")

    @property
    def display_title(self) -> str:
        return self.title.value if self.title != Title.NONE else ""


@dataclass
class Team:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = ""
    player_ids: list[str] = field(default_factory=list)


@dataclass
class Match:
    board: int = 0
    white_id: str = ""
    black_id: str = ""
    result: MatchResult = MatchResult.NONE

    @property
    def is_bye(self) -> bool:
        return self.result.is_bye or self.black_id == "BYE"


@dataclass
class Round:
    round_number: int = 0
    matches: list[Match] = field(default_factory=list)
    is_completed: bool = False


# ─── Unplayed Round Category (FIDE C.07 Art.16.2) ───────────────────────────

class UnplayedCategory(Enum):
    """FIDE Art.16.2 categories for unplayed rounds."""
    PAIRING_BYE = "16.2.1"       # Pairing-allocated bye or full-point bye
    FORFEIT_WIN = "16.2.2"       # Forfeit win
    REQUESTED_BYE_ACTIVE = "16.2.3"  # Requested bye followed by ≥1 non-VUR
    FORFEIT_LOSS = "16.2.4"      # Forfeit loss
    REQUESTED_BYE_TERMINAL = "16.2.5"  # Requested bye followed only by VURs or last round


@dataclass
class Tournament:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    name: str = "Yeni Turnuva"
    tournament_type: TournamentType = TournamentType.SWISS
    date: str = ""
    location: str = ""
    arbiter: str = ""
    num_rounds: int = 7
    players: list[Player] = field(default_factory=list)
    teams: list[Team] = field(default_factory=list)
    rounds: list[Round] = field(default_factory=list)
    current_round: int = 0
    tiebreak_order: list[TieBreakType] = field(default_factory=lambda: list(TSF_2025_DEFAULT_TIEBREAKS))
    is_double_round_robin: bool = False
    first_round_color: str = "W"  # "W" (White) or "B" (Black) for Seed 1 in Round 1 per FIDE C.04.3.1.2
    use_baku_acceleration: bool = False  # FIDE C.04.5 Baku Acceleration for large Swiss events
    rating_system: str = "FIDE"  # "FIDE" or "UKD"
    use_javafo: bool = False  # Optional external FIDE-endorsed JaVaFo engine
    javafo_path: str = ""  # Optional custom path to javafo.jar

    def get_player_by_id(self, player_id: str) -> Optional[Player]:
        for p in self.players:
            if p.id == player_id:
                return p
        return None

    def get_team_by_id(self, team_id: str) -> Optional[Team]:
        for t in self.teams:
            if t.id == team_id:
                return t
        return None

    def get_player_score(self, player_id: str) -> float:
        score = 0.0
        for rnd in self.rounds:
            if not rnd.is_completed:
                continue
            for match in rnd.matches:
                if match.white_id == player_id:
                    score += match.result.white_score
                elif match.black_id == player_id:
                    score += match.result.black_score
        return score

    def get_player_opponents(self, player_id: str) -> list[tuple[str, float, str]]:
        """Returns list of (opponent_id, score_vs_opponent, color) for all completed rounds played over the board."""
        opponents = []
        for rnd in self.rounds:
            if not rnd.is_completed:
                continue
            for match in rnd.matches:
                if not match.result.is_played:
                    continue
                if match.white_id == player_id and match.black_id != "BYE":
                    opponents.append((match.black_id, match.result.white_score, "W"))
                elif match.black_id == player_id:
                    opponents.append((match.white_id, match.result.black_score, "B"))
        return opponents

    def have_played(self, player1_id: str, player2_id: str) -> bool:
        """Returns True if the two players have already met (played or forfeit) in an earlier round."""
        for rnd in self.rounds:
            for match in rnd.matches:
                if (match.white_id == player1_id and match.black_id == player2_id) or \
                   (match.white_id == player2_id and match.black_id == player1_id):
                    if match.result.is_played or match.result.is_forfeit:
                        return True
        return False

    def get_player_colors(self, player_id: str) -> list[str]:
        """Returns list of colors ('W' or 'B') for completed games ACTUALLY PLAYED over the board.
        Per FIDE C.04.3.1.6 / C.04.1.f, unplayed games (byes and forfeits) do NOT count in color history.
        """
        colors = []
        for rnd in sorted(self.rounds, key=lambda r: r.round_number):
            if not rnd.is_completed:
                continue
            for match in rnd.matches:
                if match.is_bye or not match.result.is_played:
                    continue
                if match.white_id == player_id:
                    colors.append("W")
                elif match.black_id == player_id:
                    colors.append("B")
        return colors

    def player_had_bye(self, player_id: str) -> bool:
        """Returns True if the player already received a pairing-allocated full-point bye
        OR an unplayed forfeit win (FIDE C.04.1.c / C.04.3 C2 PAB eligibility).
        """
        for rnd in self.rounds:
            for match in rnd.matches:
                if match.white_id == player_id:
                    if match.result == MatchResult.BYE or (
                        match.black_id == "BYE"
                        and match.result not in (MatchResult.HALF_POINT_BYE, MatchResult.ZERO_POINT_BYE)
                    ):
                        return True
                    if match.result == MatchResult.BLACK_FORFEIT:
                        return True
                elif match.black_id == player_id:
                    if match.result == MatchResult.WHITE_FORFEIT:
                        return True
        return False

    def is_eligible_for_pab(self, player_id: str) -> bool:
        """FIDE C.04.3 C2: Player cannot receive a Pairing-Allocated Bye if they already
        received a PAB or an unplayed forfeit win."""
        return not self.player_had_bye(player_id)

    def get_unplayed_round_count(self, player_id: str) -> int:
        """Count of unplayed rounds for player (used by FIDE C.04.3 C9)."""
        return len(self.classify_unplayed_rounds(player_id))

    def get_player_floats(self, player_id: str) -> list[str]:
        """Returns per-completed-round float history ('D' = downfloat, 'U' = upfloat, '' = none)
        for FIDE C.04.3 C14-C17 float-repetition checks.
        """
        floats = []
        completed = sorted([r for r in self.rounds if r.is_completed], key=lambda r: r.round_number)
        for rnd in completed:
            prev_round = rnd.round_number - 1
            p_score = self.get_player_score_after_round(player_id, prev_round)
            float_mark = ""
            for m in rnd.matches:
                if m.is_bye or not m.result.is_decided:
                    continue
                if m.white_id == player_id:
                    opp_score = self.get_player_score_after_round(m.black_id, prev_round)
                    if p_score > opp_score + 1e-6:
                        float_mark = "D"
                    elif p_score < opp_score - 1e-6:
                        float_mark = "U"
                    break
                elif m.black_id == player_id:
                    opp_score = self.get_player_score_after_round(m.white_id, prev_round)
                    if p_score > opp_score + 1e-6:
                        float_mark = "D"
                    elif p_score < opp_score - 1e-6:
                        float_mark = "U"
                    break
            floats.append(float_mark)
        return floats

    def get_baku_virtual_points(self, player_id: str, next_round: int) -> float:
        """FIDE C.04.5 Baku Acceleration virtual points for `next_round` (1-based).
        GA = top 2 * ceil(N / 4) players by initial seeding (even count).
        R_acc = ceil(num_rounds / 2).
        Rounds 1..ceil(R_acc/2): GA gets +1.0; remaining rounds up to R_acc: GA gets +0.5.
        """
        if not self.use_baku_acceleration or self.tournament_type != TournamentType.SWISS:
            return 0.0
        import math
        r_acc = math.ceil(self.num_rounds / 2)
        if next_round > r_acc:
            return 0.0
        n = len(self.players)
        if n < 4:
            return 0.0
        ga_size = 2 * math.ceil(n / 4)
        tpn = self.get_player_pairing_number(player_id)
        if tpn <= 0 or tpn > ga_size:
            return 0.0
        first_phase = math.ceil(r_acc / 2)
        return 1.0 if next_round <= first_phase else 0.5

    def get_team_match_result(self, team_id: str, rnd: Round) -> Optional[tuple[str, float, float]]:
        """Returns (opponent_team_id_or_BYE, team_game_pts, opp_game_pts) for a completed round."""
        team = self.get_team_by_id(team_id)
        if not team:
            return None
        pid_set = set(team.player_ids)
        opp_team_id = None
        team_gp = 0.0
        opp_gp = 0.0
        found = False
        for m in rnd.matches:
            if m.white_id in pid_set:
                found = True
                if m.black_id == "BYE" or m.is_bye:
                    opp_team_id = "BYE"
                    team_gp += m.result.white_score
                else:
                    bp = self.get_player_by_id(m.black_id)
                    if bp and bp.team_id:
                        opp_team_id = bp.team_id
                    team_gp += m.result.white_score
                    opp_gp += m.result.black_score
            elif m.black_id in pid_set:
                found = True
                wp = self.get_player_by_id(m.white_id)
                if wp and wp.team_id:
                    opp_team_id = wp.team_id
                team_gp += m.result.black_score
                opp_gp += m.result.white_score
        if not found:
            return None
        return (opp_team_id or "", team_gp, opp_gp)

    def get_team_match_points(self, team_id: str) -> float:
        """FIDE C.04.4 Team Match Points: 2 for win, 1 for draw, 0 for loss (BYE = 2)."""
        mp = 0.0
        for rnd in self.rounds:
            if not rnd.is_completed:
                continue
            res = self.get_team_match_result(team_id, rnd)
            if not res:
                continue
            opp_id, t_gp, o_gp = res
            if opp_id == "BYE":
                mp += 2.0
            elif t_gp > o_gp + 1e-6:
                mp += 2.0
            elif abs(t_gp - o_gp) <= 1e-6:
                mp += 1.0
        return mp

    def get_team_game_points(self, team_id: str) -> float:
        """Total individual board points scored by a team."""
        team = self.get_team_by_id(team_id)
        if not team:
            return 0.0
        return sum(self.get_player_score(pid) for pid in team.player_ids)

    def teams_have_played(self, team1_id: str, team2_id: str) -> bool:
        """Returns True if two teams have already faced each other in any round."""
        for rnd in self.rounds:
            res = self.get_team_match_result(team1_id, rnd)
            if res and res[0] == team2_id:
                return True
        return False

    def team_had_bye(self, team_id: str) -> bool:
        for rnd in self.rounds:
            res = self.get_team_match_result(team_id, rnd)
            if res and res[0] == "BYE":
                return True
        return False

    def get_team_colors(self, team_id: str) -> list[str]:
        """Board-1 color history ('W' or 'B') for a team across completed rounds."""
        team = self.get_team_by_id(team_id)
        if not team or not team.player_ids:
            return []
        pid_set = set(team.player_ids)
        colors = []
        for rnd in sorted(self.rounds, key=lambda r: r.round_number):
            if not rnd.is_completed:
                continue
            # Check lowest board number match involving this team
            team_matches = sorted(
                [m for m in rnd.matches if not m.is_bye and (m.white_id in pid_set or m.black_id in pid_set)],
                key=lambda m: m.board
            )
            if team_matches:
                first_m = team_matches[0]
                colors.append("W" if first_m.white_id in pid_set else "B")
        return colors

    def get_active_players(self) -> list['Player']:
        return [p for p in self.players if p.is_active and p.is_registered]

    def get_player_score_after_round(self, player_id: str, round_num: int) -> float:
        score = 0.0
        for rnd in self.rounds:
            if rnd.round_number > round_num or not rnd.is_completed:
                continue
            for match in rnd.matches:
                if match.white_id == player_id:
                    score += match.result.white_score
                elif match.black_id == player_id:
                    score += match.result.black_score
        return score

    # ─── FIDE C.07 Art.16: Unplayed Rounds Management ────────────────────

    def get_player_round_info(self, player_id: str) -> list[dict]:
        """Get detailed per-round info for a player.
        Returns list of dicts with keys: round_number, match, result, is_unplayed,
        opponent_id, points_scored, category (UnplayedCategory or None).
        """
        info = []
        completed_rounds = [r for r in self.rounds if r.is_completed]
        completed_rounds.sort(key=lambda r: r.round_number)

        for rnd in completed_rounds:
            entry = {
                "round_number": rnd.round_number,
                "match": None,
                "result": MatchResult.NONE,
                "is_unplayed": False,
                "opponent_id": None,
                "points_scored": 0.0,
                "category": None,
            }
            found = False
            for match in rnd.matches:
                if match.white_id == player_id:
                    entry["match"] = match
                    entry["result"] = match.result
                    entry["points_scored"] = match.result.white_score
                    entry["opponent_id"] = match.black_id if match.black_id != "BYE" else None
                    entry["is_unplayed"] = match.result.is_unplayed
                    found = True
                    break
                elif match.black_id == player_id:
                    entry["match"] = match
                    entry["result"] = match.result
                    entry["points_scored"] = match.result.black_score
                    entry["opponent_id"] = match.white_id
                    entry["is_unplayed"] = match.result.is_unplayed
                    found = True
                    break

            if not found:
                # Player was not paired this round (possibly withdrawn)
                entry["is_unplayed"] = True
                entry["result"] = MatchResult.ZERO_POINT_BYE
                entry["points_scored"] = 0.0

            info.append(entry)

        return info

    def classify_unplayed_rounds(self, player_id: str) -> list[tuple[int, 'UnplayedCategory']]:
        """Classify each unplayed round per FIDE Art.16.2.
        Returns list of (round_number, UnplayedCategory).
        """
        round_info = self.get_player_round_info(player_id)
        results = []

        for i, entry in enumerate(round_info):
            if not entry["is_unplayed"]:
                continue

            result = entry["result"]
            rnd_num = entry["round_number"]

            # 16.2.1: Pairing-allocated bye (full-point bye)
            if result == MatchResult.BYE:
                results.append((rnd_num, UnplayedCategory.PAIRING_BYE))

            # 16.2.2: Forfeit win
            elif result == MatchResult.BLACK_FORFEIT and entry.get("match") and entry["match"].white_id == player_id:
                results.append((rnd_num, UnplayedCategory.FORFEIT_WIN))
            elif result == MatchResult.WHITE_FORFEIT and entry.get("match") and entry["match"].black_id == player_id:
                results.append((rnd_num, UnplayedCategory.FORFEIT_WIN))

            # 16.2.4: Forfeit loss
            elif result == MatchResult.WHITE_FORFEIT and entry.get("match") and entry["match"].white_id == player_id:
                results.append((rnd_num, UnplayedCategory.FORFEIT_LOSS))
            elif result == MatchResult.BLACK_FORFEIT and entry.get("match") and entry["match"].black_id == player_id:
                results.append((rnd_num, UnplayedCategory.FORFEIT_LOSS))
            elif result == MatchResult.DOUBLE_FORFEIT:
                results.append((rnd_num, UnplayedCategory.FORFEIT_LOSS))

            # 16.2.3 vs 16.2.5: Requested byes
            elif result.is_requested_bye or result == MatchResult.ZERO_POINT_BYE:
                # Check if followed by at least one non-VUR round
                has_future_played = False
                for j in range(i + 1, len(round_info)):
                    future = round_info[j]
                    if not future["is_unplayed"]:
                        has_future_played = True
                        break
                    # Also check if future unplayed is not a VUR
                    # VUR = requested bye or forfeit loss
                    fr = future["result"]
                    if not (fr.is_requested_bye or fr == MatchResult.ZERO_POINT_BYE or
                            fr == MatchResult.DOUBLE_FORFEIT or
                            (fr == MatchResult.WHITE_FORFEIT and future.get("match") and
                             future["match"].white_id == player_id) or
                            (fr == MatchResult.BLACK_FORFEIT and future.get("match") and
                             future["match"].black_id == player_id)):
                        has_future_played = True
                        break

                if has_future_played:
                    results.append((rnd_num, UnplayedCategory.REQUESTED_BYE_ACTIVE))
                else:
                    results.append((rnd_num, UnplayedCategory.REQUESTED_BYE_TERMINAL))

        return results

    def get_adjusted_score(self, player_id: str) -> float:
        """Calculate adjusted score for tie-break of opponents (FIDE Art.16.3).

        Unplayed rounds of categories 16.2.1-16.2.4: evaluated with the result
        corresponding to the awarded number of points.
        Category 16.2.5 (terminal requested bye): evaluated as draws.
        """
        round_info = self.get_player_round_info(player_id)
        unplayed = dict(self.classify_unplayed_rounds(player_id))

        adjusted = 0.0
        for entry in round_info:
            rnd_num = entry["round_number"]
            if rnd_num in unplayed:
                cat = unplayed[rnd_num]
                if cat == UnplayedCategory.REQUESTED_BYE_TERMINAL:
                    # Art.16.3.2: Evaluated as draws
                    adjusted += 0.5
                else:
                    # Art.16.3.1: Evaluated with the awarded points
                    adjusted += entry["points_scored"]
            else:
                adjusted += entry["points_scored"]

        return adjusted

    def get_forfeit_scheduled_opponent(self, player_id: str, round_num: int) -> Optional[str]:
        """Get the scheduled opponent in a forfeit round."""
        for rnd in self.rounds:
            if rnd.round_number != round_num:
                continue
            for match in rnd.matches:
                if match.white_id == player_id:
                    return match.black_id if match.black_id != "BYE" else None
                elif match.black_id == player_id:
                    return match.white_id
        return None

    def get_player_pairing_number(self, player_id: str) -> int:
        """Get 1-based pairing number (position in players list)."""
        for i, p in enumerate(self.players):
            if p.id == player_id:
                return i + 1
        return 0

    def is_vur(self, player_id: str, round_num: int) -> bool:
        """Check if a round is a Voluntary Unplayed Round for a player (Art.16.1.2)."""
        unplayed = dict(self.classify_unplayed_rounds(player_id))
        if round_num not in unplayed:
            return False
        cat = unplayed[round_num]
        return cat in (
            UnplayedCategory.REQUESTED_BYE_ACTIVE,
            UnplayedCategory.REQUESTED_BYE_TERMINAL,
            UnplayedCategory.FORFEIT_LOSS,
        )


def turkish_sort_key(s: str) -> list[int]:
    """Sort key for Turkish alphabetical collation (TSF standard):
    a, b, c, ç, d, e, f, g, ğ, h, ı, i, j, k, l, m, n, o, ö, p, r, s, ş, t, u, ü, v, y, z
    """
    TR_ALPHABET = "abcçdefgğhıijklmnoöprsştuüvyz"
    TR_MAP = {c: i for i, c in enumerate(TR_ALPHABET)}
    s_clean = s.replace("İ", "i").replace("I", "ı").lower()
    return [TR_MAP.get(c, ord(c) + 1000) for c in s_clean]


# ─── FIDE B.02 Rating Calculation (2025/2026 Active Rules) ──────────────────

# Official FIDE B.02 Table 8.1b: (max_diff_inclusive, higher_rated_expected_score)
_FIDE_PD_TABLE = [
    (3, 0.50), (10, 0.51), (17, 0.52), (25, 0.53), (32, 0.54),
    (39, 0.55), (46, 0.56), (53, 0.57), (61, 0.58), (68, 0.59),
    (76, 0.60), (83, 0.61), (91, 0.62), (98, 0.63), (106, 0.64),
    (113, 0.65), (121, 0.66), (129, 0.67), (137, 0.68), (145, 0.69),
    (153, 0.70), (162, 0.71), (170, 0.72), (179, 0.73), (188, 0.74),
    (197, 0.75), (206, 0.76), (215, 0.77), (225, 0.78), (235, 0.79),
    (245, 0.80), (256, 0.81), (267, 0.82), (278, 0.83), (290, 0.84),
    (302, 0.85), (315, 0.86), (328, 0.87), (344, 0.88), (357, 0.89),
    (374, 0.90), (391, 0.91), (411, 0.92), (432, 0.93), (456, 0.94),
    (484, 0.95), (517, 0.96), (559, 0.97), (619, 0.98), (735, 0.99),
]


def fide_expected_score(player_rating: int, opp_rating: int) -> float:
    """FIDE B.02 expected score (P_D) with Oct 1, 2025 400-point rule amendment:
    - If player_rating < 2650: rating difference capped at 400.
    - If player_rating >= 2650: exact unconstrained rating difference used.
    """
    diff = player_rating - opp_rating
    if player_rating < 2650:
        diff = max(-400, min(400, diff))
    abs_diff = abs(diff)
    if player_rating >= 2650 and abs_diff > 735:
        p_high = 1.0 / (1.0 + 10.0 ** (-abs_diff / 400.0))
    else:
        p_high = 1.00
        for max_d, prob in _FIDE_PD_TABLE:
            if abs_diff <= max_d:
                p_high = prob
                break
    return p_high if diff >= 0 else round(1.0 - p_high, 4)


def get_fide_k_factor(player: Player, ref_year: Optional[int] = None) -> int:
    """FIDE B.02 Reg. 8.3.3 K-factor:
    - Explicit player.k_factor if set (> 0).
    - K = 10 if rating >= 2400.
    - K = 40 if junior (until end of year of 18th birthday) and rating < 2300.
    - K = 20 otherwise.
    """
    if getattr(player, "k_factor", 0) in (10, 20, 40):
        return player.k_factor
    if player.rating >= 2400:
        return 10
    year = ref_year or datetime.now().year
    if player.birth_year and player.birth_year > 1900:
        if (year - player.birth_year) <= 18 and player.rating < 2300:
            return 40
    return 20


def calculate_fide_rating_delta(player: Player, opp_rating: int, score: float, ref_year: Optional[int] = None) -> float:
    """Calculate single-game FIDE rating change ΔR = K * (S - E)."""
    if player.rating <= 0 or opp_rating <= 0:
        return 0.0
    k = get_fide_k_factor(player, ref_year=ref_year)
    expected = fide_expected_score(player.rating, opp_rating)
    return round(k * (score - expected), 1)

