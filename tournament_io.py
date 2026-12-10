"""
Tournament save/load (JSON .swt), FIDE TRF16 export, XSS-safe HTML/Excel/PDF reports,
and Category/Prize allocation.
"""
from datetime import datetime
import html as html_lib
import json
import uuid
import os
from typing import Optional
from models import (
    Tournament, Player, Team, Match, Round, MatchResult,
    TournamentType, Title, TieBreakType
)
from tiebreak import calculate_all_standings, calculate_team_standings


def save_tournament(tournament: Tournament, filepath: str) -> bool:
    """Save tournament to JSON .swt file."""
    try:
        data = _tournament_to_dict(tournament)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as e:
        print(f"Save error: {e}")
        return False


def load_tournament(filepath: str) -> Optional[Tournament]:
    """Load tournament from JSON .swt file."""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return _dict_to_tournament(data)
    except Exception as e:
        print(f"Load error: {e}")
        return None


def _tournament_to_dict(t: Tournament) -> dict:
    return {
        "id": t.id,
        "name": t.name,
        "tournament_type": t.tournament_type.value,
        "date": t.date,
        "location": t.location,
        "arbiter": t.arbiter,
        "num_rounds": t.num_rounds,
        "current_round": t.current_round,
        "is_double_round_robin": t.is_double_round_robin,
        "first_round_color": getattr(t, "first_round_color", "W"),
        "use_baku_acceleration": getattr(t, "use_baku_acceleration", False),
        "rating_system": getattr(t, "rating_system", "FIDE"),
        "use_javafo": getattr(t, "use_javafo", False),
        "javafo_path": getattr(t, "javafo_path", ""),
        "tiebreak_order": [tb.value for tb in t.tiebreak_order],
        "players": [_player_to_dict(p) for p in t.players],
        "teams": [_team_to_dict(tm) for tm in t.teams],
        "rounds": [_round_to_dict(r) for r in t.rounds],
    }


def _player_to_dict(p: Player) -> dict:
    req_byes = {str(k): v for k, v in (getattr(p, "requested_byes", None) or {}).items()}
    return {
        "id": p.id, "name": p.name, "surname": p.surname,
        "rating": p.rating, "ukd": p.ukd, "elo": p.elo,
        "title": p.title.value,
        "club": p.club, "birth_year": p.birth_year,
        "fide_id": p.fide_id, "team_id": p.team_id,
        "gender": getattr(p, "gender", ""),
        "federation": getattr(p, "federation", "TUR"),
        "k_factor": getattr(p, "k_factor", 0),
        "requested_byes": req_byes,
        "is_active": p.is_active,
        "is_registered": p.is_registered,
        "withdrawn_after_round": p.withdrawn_after_round,
    }


def _team_to_dict(t: Team) -> dict:
    return {"id": t.id, "name": t.name, "player_ids": t.player_ids}


def _round_to_dict(r: Round) -> dict:
    return {
        "round_number": r.round_number,
        "is_completed": r.is_completed,
        "matches": [_match_to_dict(m) for m in r.matches],
    }


def _match_to_dict(m: Match) -> dict:
    return {
        "board": m.board, "white_id": m.white_id,
        "black_id": m.black_id, "result": m.result.value,
    }


def _dict_to_tournament(d: dict) -> Tournament:
    t = Tournament(
        id=d.get("id", str(uuid.uuid4())),
        name=d.get("name", "Yeni Turnuva"),
        tournament_type=TournamentType(d.get("tournament_type", "swiss")),
    )
    t.date = d.get("date", "")
    t.location = d.get("location", "")
    t.arbiter = d.get("arbiter", "")
    t.num_rounds = d.get("num_rounds", 7)
    t.current_round = d.get("current_round", 0)
    t.is_double_round_robin = d.get("is_double_round_robin", False)
    t.first_round_color = d.get("first_round_color", "W")
    t.use_baku_acceleration = d.get("use_baku_acceleration", False)
    t.rating_system = d.get("rating_system", "FIDE")
    t.use_javafo = d.get("use_javafo", False)
    t.javafo_path = d.get("javafo_path", "")
    t.tiebreak_order = [TieBreakType(v) for v in d.get("tiebreak_order", [])]
    t.players = [_dict_to_player(p) for p in d.get("players", [])]
    t.teams = [_dict_to_team(tm) for tm in d.get("teams", [])]
    t.rounds = [_dict_to_round(r) for r in d.get("rounds", [])]
    return t


def _dict_to_player(d: dict) -> Player:
    raw_byes = d.get("requested_byes") or {}
    req_byes = {}
    for k, v in raw_byes.items():
        try:
            req_byes[int(k)] = str(v).upper()
        except (ValueError, TypeError):
            pass
    return Player(
        id=d["id"], name=d.get("name", ""), surname=d.get("surname", ""),
        rating=d.get("rating", 0), ukd=d.get("ukd", 0), elo=d.get("elo", 0),
        title=Title(d.get("title", "")),
        club=d.get("club", ""), birth_year=d.get("birth_year", 0),
        fide_id=d.get("fide_id", ""), team_id=d.get("team_id", ""),
        gender=d.get("gender", ""),
        federation=d.get("federation", "TUR") or "TUR",
        k_factor=int(d.get("k_factor", 0) or 0),
        requested_byes=req_byes,
        is_active=d.get("is_active", True),
        is_registered=d.get("is_registered", False),
        withdrawn_after_round=d.get("withdrawn_after_round", 0),
    )


def _dict_to_team(d: dict) -> Team:
    return Team(id=d["id"], name=d.get("name", ""), player_ids=d.get("player_ids", []))


def _dict_to_round(d: dict) -> Round:
    return Round(
        round_number=d["round_number"],
        is_completed=d.get("is_completed", False),
        matches=[_dict_to_match(m) for m in d.get("matches", [])],
    )


def _dict_to_match(d: dict) -> Match:
    return Match(
        board=d["board"], white_id=d["white_id"],
        black_id=d["black_id"], result=MatchResult(d.get("result", "none")),
    )


# ─── HTML EXPORT ─────────────────────────────────────────────────────────────

def export_html(tournament: Tournament, filepath: str) -> bool:
    """Export tournament results as HTML (chess-results.com compatible format)."""
    try:
        standings = calculate_all_standings(tournament)
        html = _build_html(tournament, standings)
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(html)
        return True
    except Exception as e:
        print(f"HTML export error: {e}")
        return False


def _esc(text) -> str:
    return html_lib.escape(str(text if text is not None else ""), quote=True)


def _build_html(tournament: Tournament, standings: list[dict]) -> str:
    tb_headers = "".join(
        f"<th>{_esc(tb.value)}</th>" for tb in tournament.tiebreak_order
    )

    rows = ""
    for entry in standings:
        p = entry["player"]
        tb_cells = "".join(
            f"<td>{entry['tiebreaks'].get(tb, 0):.1f}</td>"
            for tb in tournament.tiebreak_order
        )
        rows += f"""<tr>
            <td>{entry['rank']}</td>
            <td>{_esc(p.display_title)}</td>
            <td>{_esc(p.full_name)}</td>
            <td>{p.rating}</td>
            <td>{_esc(p.club)}</td>
            <td><b>{entry['score']:.1f}</b></td>
            {tb_cells}
        </tr>\n"""

    round_tables = ""
    for rnd in tournament.rounds:
        round_rows = ""
        for m in rnd.matches:
            wp = tournament.get_player_by_id(m.white_id)
            bp = tournament.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
            w_name = _esc(wp.full_name if wp else m.white_id)
            b_name = _esc(bp.full_name if bp else "BYE")
            result_str = _esc(m.result.value if m.result.is_decided else "-")
            round_rows += f"""<tr>
                <td>{m.board}</td>
                <td>{w_name}</td>
                <td>{result_str}</td>
                <td>{b_name}</td>
            </tr>\n"""

        round_tables += f"""
        <h3>Tur {rnd.round_number}</h3>
        <table class="round-table">
            <tr><th>Masa</th><th>Beyaz</th><th>Sonuç</th><th>Siyah</th></tr>
            {round_rows}
        </table>\n"""

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <title>{_esc(tournament.name)} - Sonuçlar</title>
    <style>
        body {{ font-family: 'Segoe UI', Arial, sans-serif; margin: 20px; background: #f5f5f5; }}
        h1 {{ color: #1a1a2e; }}
        h2 {{ color: #16213e; border-bottom: 2px solid #0f3460; padding-bottom: 5px; }}
        h3 {{ color: #16213e; }}
        .info {{ margin-bottom: 20px; color: #555; }}
        table {{ border-collapse: collapse; width: 100%; margin-bottom: 20px; background: white; }}
        th {{ background: #1a1a2e; color: white; padding: 8px 12px; text-align: left; }}
        td {{ padding: 6px 12px; border-bottom: 1px solid #ddd; }}
        tr:nth-child(even) {{ background: #f8f9fa; }}
        tr:hover {{ background: #e8f0fe; }}
        .round-table {{ width: auto; max-width: 600px; }}
        b {{ color: #0f3460; }}
    </style>
</head>
<body>
    <h1>{_esc(tournament.name)}</h1>
    <div class="info">
        <p><b>Tarih:</b> {_esc(tournament.date)} | <b>Konum:</b> {_esc(tournament.location)} | <b>Hakem:</b> {_esc(tournament.arbiter)}</p>
        <p><b>Sistem:</b> {_esc(tournament.tournament_type.value.replace('_', ' ').title())} | <b>Turlar:</b> {tournament.current_round}/{tournament.num_rounds}</p>
    </div>

    <h2>Sıralama</h2>
    <table>
        <tr>
            <th>Sıra</th><th>Ünvan</th><th>İsim</th><th>Rating</th><th>Kulüp</th><th>Puan</th>
            {tb_headers}
        </tr>
        {rows}
    </table>

    {round_tables}

    <footer style="margin-top: 30px; color: #999; font-size: 12px;">
        Elite Chess Tournament Manager ile oluşturulmuştur.
    </footer>
</body>
</html>"""


# ─── EXCEL EXPORT ────────────────────────────────────────────────────────────

def export_excel(tournament: Tournament, filepath: str) -> bool:
    """Export tournament results as Excel (.xlsx)."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from openpyxl.utils import get_column_letter

        wb = Workbook()

        # Standings sheet
        ws = wb.active
        ws.title = "Sıralama"

        header_font = Font(bold=True, color="FFFFFF", size=11)
        header_fill = PatternFill(start_color="1A1A2E", end_color="1A1A2E", fill_type="solid")
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        standings = calculate_all_standings(tournament)

        headers = ["Sıra", "Ünvan", "İsim", "Rating", "Kulüp", "Puan"]
        headers += [tb.value for tb in tournament.tiebreak_order]

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center')
            cell.border = thin_border

        for row_idx, entry in enumerate(standings, 2):
            p = entry["player"]
            values = [
                entry["rank"], p.display_title, p.full_name,
                p.rating, p.club, entry["score"]
            ]
            values += [entry["tiebreaks"].get(tb, 0) for tb in tournament.tiebreak_order]

            for col, val in enumerate(values, 1):
                cell = ws.cell(row=row_idx, column=col, value=val)
                cell.border = thin_border
                if col >= 6:
                    cell.alignment = Alignment(horizontal='center')

        for col in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(col)].width = 15

        # Rounds sheets
        for rnd in tournament.rounds:
            ws_r = wb.create_sheet(f"Tur {rnd.round_number}")
            r_headers = ["Masa", "Beyaz", "Sonuç", "Siyah"]
            for col, h in enumerate(r_headers, 1):
                cell = ws_r.cell(row=1, column=col, value=h)
                cell.font = header_font
                cell.fill = header_fill
                cell.border = thin_border

            for row_idx, m in enumerate(rnd.matches, 2):
                wp = tournament.get_player_by_id(m.white_id)
                bp = tournament.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
                values = [
                    m.board,
                    wp.full_name if wp else m.white_id,
                    m.result.value if m.result.is_decided else "-",
                    bp.full_name if bp else "BYE",
                ]
                for col, val in enumerate(values, 1):
                    cell = ws_r.cell(row=row_idx, column=col, value=val)
                    cell.border = thin_border

        wb.save(filepath)
        return True
    except Exception as e:
        print(f"Excel export error: {e}")
        return False


# ─── FIDE TRF16 EXPORT ───────────────────────────────────────────────────────

def export_trf(tournament: Tournament, filepath: str) -> bool:
    """Export tournament report file in official FIDE TRF16 (Tournament Report File) format.
    Strictly conforms to FIDE TRF16 specification:
      - XXR (total rounds), XXC (first round colour)
      - 001 player records with actual gender, federation, and official result codes:
        '1'/'0'/'=' (played), '+'/'-' (forfeits including double forfeit '-'),
        'U' (pairing-allocated bye), 'H' (half-point bye), 'Z' (zero-point bye / absence)
      - 013 team records for Team Swiss tournaments
    """
    try:
        lines = []
        lines.append(f"012 {tournament.name[:60]}")
        lines.append(f"022 {tournament.location[:30]}")
        lines.append("032 TUR")
        t_date = tournament.date.replace(".", "/").replace("-", "/") if tournament.date else datetime.now().strftime("%Y/%m/%d")
        lines.append(f"042 {t_date}")
        lines.append(f"052 {t_date}")
        lines.append(f"062 {len(tournament.players):>4}")
        lines.append(f"072 {len([p for p in tournament.players if p.rating > 0]):>4}")
        lines.append(f"082 {len(tournament.teams):>4}")
        if tournament.tournament_type == TournamentType.SWISS:
            t_type = "Individual: Swiss-System"
        elif tournament.tournament_type == TournamentType.TEAM_SWISS:
            t_type = "Team: Swiss-System"
        else:
            t_type = "Individual: Round-Robin"
        lines.append(f"092 {t_type}")
        lines.append(f"102 {tournament.arbiter[:30]}")
        lines.append("112 ")
        lines.append("122 ")
        lines.append(f"XXR {tournament.num_rounds}")
        first_col = "white1" if getattr(tournament, "first_round_color", "W").upper() != "B" else "black1"
        lines.append(f"XXC {first_col}")

        standings = calculate_all_standings(tournament)
        rank_map = {s["player"].id: s["rank"] for s in standings}
        score_map = {s["player"].id: s["score"] for s in standings}
        id_to_num = {p.id: i + 1 for i, p in enumerate(tournament.players)}

        # Player records (001)
        for i, p in enumerate(tournament.players, 1):
            p_num = i
            raw_gender = (getattr(p, "gender", "") or "").strip().lower()
            gender = "f" if raw_gender in ("f", "w", "k", "kadın", "female") else ("m" if raw_gender in ("m", "e", "erkek", "male") else " ")
            title = p.display_title.ljust(3)[:3]
            name = p.full_name[:32].ljust(32)
            fide_rtg = f"{p.elo:>4}" if p.elo > 0 else (f"{p.rating:>4}" if p.rating > 0 else "   0")
            fed = ((getattr(p, "federation", "TUR") or "TUR").upper()[:3]).ljust(3)
            fide_id = f"{p.fide_id:>11}" if p.fide_id else "           "
            b_date = f"{p.birth_year}/00/00" if p.birth_year > 0 else "          "
            pts = f"{score_map.get(p.id, 0.0):>4.1f}"
            rnk = f"{rank_map.get(p.id, p_num):>4}"

            r_str = ""
            for r in range(1, tournament.num_rounds + 1):
                rnd = next((x for x in tournament.rounds if x.round_number == r), None)
                if not rnd:
                    r_str += "  0000 - Z"
                    continue
                match = next((m for m in rnd.matches if m.white_id == p.id or m.black_id == p.id), None)
                if not match:
                    r_str += "  0000 - Z"
                elif match.is_bye or match.black_id == "BYE":
                    if match.result == MatchResult.HALF_POINT_BYE:
                        r_str += "  0000 - H"
                    elif match.result == MatchResult.ZERO_POINT_BYE:
                        r_str += "  0000 - Z"
                    else:
                        # FIDE TRF16: 'U' = Pairing-allocated bye
                        r_str += "  0000 - U"
                else:
                    is_white = (match.white_id == p.id)
                    opp_id = match.black_id if is_white else match.white_id
                    opp_num = id_to_num.get(opp_id, 0)
                    col = "w" if is_white else "b"

                    if not match.result.is_decided:
                        res = " "
                    elif match.result == MatchResult.WHITE_WIN:
                        res = "1" if is_white else "0"
                    elif match.result == MatchResult.BLACK_WIN:
                        res = "0" if is_white else "1"
                    elif match.result == MatchResult.DRAW:
                        res = "="
                    elif match.result == MatchResult.BLACK_FORFEIT:
                        res = "+" if is_white else "-"
                    elif match.result == MatchResult.WHITE_FORFEIT:
                        res = "-" if is_white else "+"
                    elif match.result == MatchResult.DOUBLE_FORFEIT:
                        # FIDE TRF16: Both players lost by forfeit -> '-'
                        res = "-"
                    else:
                        res = "0"
                    r_str += f"  {opp_num:>4} {col} {res}"

            line = f"001 {p_num:>4} {gender} {title} {name} {fide_rtg} {fed} {fide_id} {b_date} {pts} {rnk}{r_str}"
            lines.append(line)

        # Team records (013) per FIDE TRF16
        for tm in tournament.teams:
            if not tm.player_ids:
                continue
            member_nums = " ".join(f"{id_to_num[pid]:>4}" for pid in tm.player_ids if pid in id_to_num)
            lines.append(f"013 {tm.name[:31].ljust(31)} {member_nums}")

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("\n".join(lines) + "\n")
        return True
    except Exception as e:
        print(f"TRF export error: {e}")
        return False


# ─── CATEGORY & PRIZE ENGINE ─────────────────────────────────────────────────

DEFAULT_CATEGORIES = [
    {"id": "overall", "name": "Genel Sıralama", "prizes": 3},
    {"id": "women", "name": "En İyi Kadınlar", "gender": "F", "prizes": 3},
    {"id": "u18", "name": "18 Yaş Altı (U18)", "max_age": 18, "prizes": 3},
    {"id": "u16", "name": "16 Yaş Altı (U16)", "max_age": 16, "prizes": 3},
    {"id": "u14", "name": "14 Yaş Altı (U14)", "max_age": 14, "prizes": 3},
    {"id": "u12", "name": "12 Yaş Altı (U12)", "max_age": 12, "prizes": 3},
    {"id": "u10", "name": "10 Yaş Altı (U10)", "max_age": 10, "prizes": 3},
    {"id": "u1800", "name": "1800 Rating Altı", "max_rating": 1799, "prizes": 3},
    {"id": "u1600", "name": "1600 Rating Altı", "max_rating": 1599, "prizes": 3},
]


def filter_category_standings(
    standings: list[dict],
    category: dict,
    ref_year: Optional[int] = None,
) -> list[dict]:
    """Filter overall standings for a specific age/gender/rating category."""
    year = ref_year or datetime.now().year
    gender_req = (category.get("gender") or "").upper()
    max_age = category.get("max_age")
    max_rating = category.get("max_rating")

    filtered = []
    for entry in standings:
        p = entry["player"]
        if gender_req:
            g = (getattr(p, "gender", "") or "").strip().upper()
            if gender_req == "F" and g not in ("F", "W", "K", "KADIN", "FEMALE"):
                continue
            if gender_req == "M" and g not in ("M", "E", "ERKEK", "MALE"):
                continue
        if max_age is not None:
            if not p.birth_year or p.birth_year <= 1900:
                continue
            if (year - p.birth_year) > max_age:
                continue
        if max_rating is not None:
            if p.rating > max_rating:
                continue
        filtered.append(entry)
    return filtered


def allocate_category_prizes(
    tournament: Tournament,
    categories: Optional[list[dict]] = None,
    no_duplicate_prizes: bool = True,
    ref_year: Optional[int] = None,
) -> list[dict]:
    """Compute prize winners across categories with optional 'no duplicate prize' rule."""
    standings = calculate_all_standings(tournament)
    cats = categories if categories is not None else DEFAULT_CATEGORIES
    awarded_ids: set[str] = set()
    results = []

    for cat in cats:
        eligible = filter_category_standings(standings, cat, ref_year=ref_year)
        winners = []
        limit = int(cat.get("prizes", 3))
        for entry in eligible:
            pid = entry["player"].id
            if no_duplicate_prizes and pid in awarded_ids:
                continue
            winners.append({
                "cat_rank": len(winners) + 1,
                "overall_rank": entry["rank"],
                "player": entry["player"],
                "score": entry["score"],
                "tiebreaks": entry["tiebreaks"],
            })
            if no_duplicate_prizes:
                awarded_ids.add(pid)
            if len(winners) >= limit:
                break
        if winners:
            results.append({"category": cat, "winners": winners})
    return results


# ─── PRINTABLE A4 PDF REPORTS (PyQt6 QPrinter + QTextDocument) ───────────────

def build_pdf_html(
    tournament: Tournament,
    report_type: str = "standings",
    round_number: Optional[int] = None,
    extra_html: str = "",
) -> str:
    """Build crisp A4 print-ready HTML for standings, pairings, starting rank,
    board result slips, category awards, or broadcast QR poster.
    """
    base_css = """
        body { font-family: 'Segoe UI', 'DejaVu Sans', Arial, sans-serif; font-size: 10pt; color: #111827; margin: 0; }
        h1 { font-size: 15pt; margin: 0 0 4px 0; color: #0f172a; }
        h2 { font-size: 12pt; margin: 12px 0 6px 0; color: #1e3a5f; border-bottom: 1.5px solid #1e3a5f; padding-bottom: 3px; }
        .meta { font-size: 8.5pt; color: #475569; margin-bottom: 10px; }
        table { width: 100%; border-collapse: collapse; margin-bottom: 12px; }
        th { background-color: #1e3a5f; color: #ffffff; padding: 5px 6px; font-size: 8.5pt; text-align: left; border: 1px solid #1e3a5f; }
        td { padding: 4px 6px; font-size: 9pt; border: 1px solid #cbd5e1; }
        tr:nth-child(even) td { background-color: #f8fafc; }
        .num { text-align: center; }
        .slip { border: 1.5px dashed #475569; padding: 8px 10px; margin-bottom: 10px; page-break-inside: avoid; }
        .slip-hdr { font-weight: bold; font-size: 10pt; margin-bottom: 6px; color: #0f172a; }
        .sig-row { margin-top: 10px; font-size: 8.5pt; color: #334155; }
        .footer { margin-top: 14px; font-size: 8pt; color: #64748b; text-align: right; }
    """
    header = (
        f"<h1>{_esc(tournament.name)}</h1>"
        f"<div class='meta'><b>Tarih:</b> {_esc(tournament.date or '-')} &nbsp;|&nbsp; "
        f"<b>Konum:</b> {_esc(tournament.location or '-')} &nbsp;|&nbsp; "
        f"<b>Hakem:</b> {_esc(tournament.arbiter or '-')} &nbsp;|&nbsp; "
        f"<b>Tur:</b> {tournament.current_round}/{tournament.num_rounds}</div>"
    )

    body = ""
    if report_type == "standings":
        standings = calculate_all_standings(tournament)
        tb_ths = "".join(f"<th class='num'>{_esc(tb.value)}</th>" for tb in tournament.tiebreak_order)
        rows = []
        for s in standings:
            p = s["player"]
            tb_tds = "".join(f"<td class='num'>{s['tiebreaks'].get(tb, 0):.1f}</td>" for tb in tournament.tiebreak_order)
            rows.append(
                f"<tr><td class='num'><b>{s['rank']}</b></td>"
                f"<td class='num'>{_esc(p.display_title)}</td>"
                f"<td>{_esc(p.full_name)}</td>"
                f"<td class='num'>{p.rating or '-'}</td>"
                f"<td>{_esc(p.club)}</td>"
                f"<td class='num'><b>{s['score']:.1f}</b></td>{tb_tds}</tr>"
            )
        body = (
            f"<h2>Sıralama Listesi</h2>"
            f"<table><tr><th class='num'>#</th><th class='num'>Ünv</th><th>Sporcu</th>"
            f"<th class='num'>Rating</th><th>Kulüp</th><th class='num'>Puan</th>{tb_ths}</tr>"
            f"{''.join(rows)}</table>"
        )

    elif report_type == "pairings":
        r_num = round_number or tournament.current_round
        rnd = next((r for r in tournament.rounds if r.round_number == r_num), None)
        rows = []
        if rnd:
            for m in rnd.matches:
                wp = tournament.get_player_by_id(m.white_id)
                bp = tournament.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
                ws = tournament.get_player_score_after_round(m.white_id, r_num - 1)
                bs = tournament.get_player_score_after_round(m.black_id, r_num - 1) if bp else 0.0
                res_txt = m.result.value if m.result.is_decided else "   -   "
                rows.append(
                    f"<tr><td class='num'><b>{m.board}</b></td>"
                    f"<td>{_esc(wp.full_name if wp else m.white_id)}</td>"
                    f"<td class='num'>{wp.rating if wp and wp.rating else '-'}</td>"
                    f"<td class='num'>{ws:.1f}</td>"
                    f"<td class='num'><b>{_esc(res_txt)}</b></td>"
                    f"<td class='num'>{f'{bs:.1f}' if bp else '-'}</td>"
                    f"<td class='num'>{bp.rating if bp and bp.rating else '-'}</td>"
                    f"<td>{_esc(bp.full_name if bp else 'BYE')}</td></tr>"
                )
        body = (
            f"<h2>Tur {r_num} Eşlendirme Listesi</h2>"
            f"<table><tr><th class='num'>Masa</th><th>Beyaz</th><th class='num'>Rtg</th><th class='num'>Puan</th>"
            f"<th class='num'>Sonuç</th><th class='num'>Puan</th><th class='num'>Rtg</th><th>Siyah</th></tr>"
            f"{''.join(rows)}</table>"
        )

    elif report_type == "starting_rank":
        rows = []
        for idx, p in enumerate(tournament.players, 1):
            rows.append(
                f"<tr><td class='num'><b>{idx}</b></td>"
                f"<td class='num'>{_esc(p.display_title)}</td>"
                f"<td>{_esc(p.full_name)}</td>"
                f"<td class='num'>{p.elo or '-'}</td>"
                f"<td class='num'>{p.ukd or '-'}</td>"
                f"<td class='num'>{p.birth_year or '-'}</td>"
                f"<td class='num'>{_esc(getattr(p, 'federation', 'TUR'))}</td>"
                f"<td>{_esc(p.club)}</td></tr>"
            )
        body = (
            f"<h2>Başlangıç Sıralama Listesi</h2>"
            f"<table><tr><th class='num'>SNo</th><th class='num'>Ünv</th><th>Sporcu</th>"
            f"<th class='num'>ELO</th><th class='num'>UKD</th><th class='num'>D.Yılı</th>"
            f"<th class='num'>Fed</th><th>Kulüp</th></tr>{''.join(rows)}</table>"
        )

    elif report_type == "result_slips":
        r_num = round_number or tournament.current_round
        rnd = next((r for r in tournament.rounds if r.round_number == r_num), None)
        slips = []
        if rnd:
            for m in rnd.matches:
                if m.is_bye or m.black_id == "BYE":
                    continue
                wp = tournament.get_player_by_id(m.white_id)
                bp = tournament.get_player_by_id(m.black_id)
                slips.append(
                    f"<div class='slip'>"
                    f"<div class='slip-hdr'>{_esc(tournament.name)} &mdash; Tur {r_num} &nbsp;|&nbsp; MASA {m.board}</div>"
                    f"<table><tr><th>Beyaz</th><th class='num' style='width:140px;'>Sonuç (İşaretleyiniz)</th><th>Siyah</th></tr>"
                    f"<tr><td><b>{_esc(wp.full_name if wp else m.white_id)}</b> ({wp.rating if wp else 0})</td>"
                    f"<td class='num'>[ ] 1-0 &nbsp; [ ] ½-½ &nbsp; [ ] 0-1</td>"
                    f"<td><b>{_esc(bp.full_name if bp else m.black_id)}</b> ({bp.rating if bp else 0})</td></tr></table>"
                    f"<div class='sig-row'>Beyaz İmza: ______________________ &nbsp;&nbsp;&nbsp;&nbsp; Siyah İmza: ______________________</div>"
                    f"</div>"
                )
        body = f"<h2>Tur {r_num} Masa Sonuç Fişleri</h2>{''.join(slips)}"

    elif report_type == "categories":
        prizes = allocate_category_prizes(tournament, no_duplicate_prizes=True)
        sections = []
        for block in prizes:
            cat_name = block["category"]["name"]
            rows = []
            for w in block["winners"]:
                p = w["player"]
                rows.append(
                    f"<tr><td class='num'><b>{w['cat_rank']}</b></td>"
                    f"<td class='num'>{w['overall_rank']}</td>"
                    f"<td>{_esc(p.full_name)}</td>"
                    f"<td class='num'>{p.rating or '-'}</td>"
                    f"<td class='num'>{p.birth_year or '-'}</td>"
                    f"<td>{_esc(p.club)}</td>"
                    f"<td class='num'><b>{w['score']:.1f}</b></td></tr>"
                )
            sections.append(
                f"<h2>{_esc(cat_name)}</h2>"
                f"<table><tr><th class='num'>Derece</th><th class='num'>Genel</th><th>Sporcu</th>"
                f"<th class='num'>Rating</th><th class='num'>D.Yılı</th><th>Kulüp</th><th class='num'>Puan</th></tr>"
                f"{''.join(rows)}</table>"
            )
        body = "".join(sections) or "<p>Ödül kategorisi için uygun sporcu bulunamadı.</p>"

    elif report_type == "qr_poster":
        body = extra_html

    return (
        f"<!DOCTYPE html><html lang='tr'><head><meta charset='UTF-8'><style>{base_css}</style></head>"
        f"<body>{header}{body}"
        f"<div class='footer'>Elite Chess Tournament Manager &bull; {datetime.now().strftime('%d.%m.%Y %H:%M')}</div>"
        f"</body></html>"
    )


def export_pdf_report(
    tournament: Tournament,
    filepath: str,
    report_type: str = "standings",
    round_number: Optional[int] = None,
    extra_html: str = "",
) -> bool:
    """Export A4 PDF report using PyQt6 QPrinter + QTextDocument (zero extra dependencies)."""
    try:
        from PyQt6.QtGui import QTextDocument, QPageSize, QPageLayout
        from PyQt6.QtPrintSupport import QPrinter
        from PyQt6.QtCore import QMarginsF

        html_doc = build_pdf_html(tournament, report_type=report_type, round_number=round_number, extra_html=extra_html)
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(filepath)
        printer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        printer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)

        doc = QTextDocument()
        doc.setHtml(html_doc)
        doc.print(printer)
        return os.path.exists(filepath) and os.path.getsize(filepath) > 0
    except Exception as e:
        print(f"PDF export error: {e}")
        return False

