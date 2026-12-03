"""
Optional external FIDE-endorsed JaVaFo (Java FIDE Dutch Pairing Engine) integration.
Exports a temporary TRF16 file (with XXR, XXC, XXZ), invokes JaVaFo, and parses
its standard pairing output into a Round object. Falls back safely to the built-in
FIDE Dutch engine if Java or javafo.jar is not present.
"""
import os
import shutil
import subprocess
import tempfile
from typing import Optional
from models import Tournament, Round, Match, MatchResult


def find_javafo_jar(custom_path: str = "") -> Optional[str]:
    """Locate javafo.jar from custom path, user data bin, or project directory."""
    candidates = []
    if custom_path:
        candidates.append(custom_path)
    candidates.extend([
        os.path.join(os.path.expanduser("~"), "SCTM_Data", "bin", "javafo.jar"),
        os.path.join(os.getcwd(), "javafo.jar"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "javafo.jar"),
    ])
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def is_javafo_available(custom_path: str = "") -> bool:
    return bool(shutil.which("java") and find_javafo_jar(custom_path))


def parse_javafo_output(
    output_text: str,
    tournament: Tournament,
    next_round: int,
) -> Optional[Round]:
    """Parse standard JaVaFo pairing output:
      Line 0: number of pairs N
      Lines 1..N: '<white_tpn> <black_tpn>' (where black_tpn == 0 means PAB)
    """
    lines = [ln.strip() for ln in output_text.splitlines() if ln.strip()]
    if not lines:
        return None
    try:
        pair_count = int(lines[0])
    except ValueError:
        return None

    # 1-based TPN -> Player mapping
    tpn_map = {i + 1: p for i, p in enumerate(tournament.players)}
    matches: list[Match] = []
    bye_match: Optional[Match] = None
    board = 1

    for raw in lines[1:1 + pair_count]:
        parts = raw.split()
        if len(parts) < 2:
            continue
        try:
            w_tpn = int(parts[0])
            b_tpn = int(parts[1])
        except ValueError:
            continue

        wp = tpn_map.get(w_tpn)
        if not wp:
            continue

        if b_tpn == 0:
            bye_match = Match(board=0, white_id=wp.id, black_id="BYE", result=MatchResult.BYE)
        else:
            bp = tpn_map.get(b_tpn)
            if not bp:
                continue
            matches.append(Match(board=board, white_id=wp.id, black_id=bp.id))
            board += 1

    if bye_match:
        bye_match.board = len(matches) + 1
        matches.append(bye_match)

    if not matches and pair_count > 0:
        return None
    return Round(round_number=next_round, matches=matches)


def pair_with_javafo(
    tournament: Tournament,
    next_round: int,
    custom_path: str = "",
    excluded_ids: Optional[set[str]] = None,
    timeout_sec: int = 15,
) -> Optional[Round]:
    """Run external JaVaFo engine on the current tournament state.
    Returns a Round on success, or None if JaVaFo is unavailable or fails.
    """
    java_bin = shutil.which("java")
    jar_path = find_javafo_jar(custom_path)
    if not java_bin or not jar_path:
        return None

    from tournament_io import export_trf

    excluded = set(excluded_ids or set())
    for p in tournament.players:
        if not (p.is_active and p.is_registered):
            excluded.add(p.id)

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            trf_in = os.path.join(tmpdir, "input.trf")
            out_txt = os.path.join(tmpdir, "pairings.txt")

            if not export_trf(tournament, trf_in):
                return None

            # Append XXZ lines for players not playing in next_round (withdrawn / requested bye)
            if excluded:
                id_to_tpn = {p.id: i + 1 for i, p in enumerate(tournament.players)}
                xxz_nums = [str(id_to_tpn[pid]) for pid in excluded if pid in id_to_tpn]
                if xxz_nums:
                    with open(trf_in, "a", encoding="utf-8") as f:
                        f.write(f"XXZ {' '.join(xxz_nums)}\n")

            proc = subprocess.run(
                [java_bin, "-jar", jar_path, trf_in, "-p", out_txt],
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            if proc.returncode != 0 or not os.path.isfile(out_txt):
                return None

            with open(out_txt, "r", encoding="utf-8") as f:
                content = f.read()

            return parse_javafo_output(content, tournament, next_round)
    except Exception:
        return None
