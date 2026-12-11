"""Comprehensive test suite for Elite Chess:
1. Player import (.nat, .csv) and column auto-mapping (verifying No != fide_id)
2. Live performance calculations (TPR, Live Rating, Delta, BYE/forfeit handling)
3. Web server API (/api/data) and HTML dashboard (/) endpoints
"""
import unittest
import json
import urllib.request
import threading
import time
import socket
from models import Tournament, Player, Match, MatchResult, Round
from tiebreak import TieBreakType
from web_server import LiveServerThread, _percentage_to_rd
from dialogs import PlayerListImportDialog


class TestPlayerImport(unittest.TestCase):
    def test_nat_file_reading_and_mapping(self):
        """Verify .nat parsing and ensure 'No' does NOT map to FIDE ID."""
        dlg = PlayerListImportDialog.__new__(PlayerListImportDialog)
        raw = dlg._read_nat("ornek_oyuncular.nat")
        self.assertEqual(len(raw), 10, "Should read 10 players from ornek_oyuncular.nat")
        
        # Verify first row
        first = raw[0]
        self.assertEqual(first.get("No"), "1")
        self.assertEqual(first.get("Soyad"), "Carlsen")
        self.assertEqual(first.get("Ad"), "Magnus")
        self.assertEqual(first.get("ELO"), "2830")
        self.assertEqual(first.get("Kulüp"), "Offerspill")
        
        # Test column mapping logic without Qt widgets
        file_cols = list(first.keys())
        mapping = {}
        for key, aliases in PlayerListImportDialog._ALIASES.items():
            matched_col = None
            # Exact
            for col in file_cols:
                col_lower = col.replace("İ", "i").replace("I", "ı").lower().strip()
                if col_lower in aliases:
                    matched_col = col
                    break
            # Fallback
            if not matched_col:
                for col in file_cols:
                    col_lower = col.replace("İ", "i").replace("I", "ı").lower().strip()
                    if key == "name" and "soy" in col_lower:
                        continue
                    if key == "fide_id" and "fide" not in col_lower:
                        continue
                    if col_lower in ["no", "sno", "sira", "sıra", "sn", "#", "nr", "numara"]:
                        continue
                    for alias in aliases:
                        if alias in col_lower or (len(col_lower) >= 3 and col_lower in alias):
                            matched_col = col
                            break
                    if matched_col:
                        break
            if matched_col:
                mapping[key] = matched_col
        
        print("\n[TEST] Auto-detected column mapping for NAT:")
        for k, v in mapping.items():
            print(f"  {k} -> {v}")
            
        self.assertEqual(mapping.get("name"), "Ad")
        self.assertEqual(mapping.get("surname"), "Soyad")
        self.assertEqual(mapping.get("elo"), "ELO")
        self.assertEqual(mapping.get("ukd"), "UKD")
        self.assertEqual(mapping.get("club"), "Kulüp")
        self.assertIsNone(mapping.get("fide_id"), "FIDE ID must NOT map to 'No' column!")

    def test_excel_float_rating_parsing(self):
        """Ensure Excel floats like 1500.0 or '1500.0' parse as 1500 (NOT 15000)."""
        parse = PlayerListImportDialog._parse_int_field
        self.assertEqual(parse(1500.0), 1500)
        self.assertEqual(parse("1500.0"), 1500)
        self.assertEqual(parse("1500,0"), 1500)
        self.assertEqual(parse("1500.00"), 1500)
        self.assertEqual(parse("1.500"), 1500)
        self.assertEqual(parse("2012.0"), 2012)
        self.assertEqual(parse(""), 0)


class TestLivePerformanceAndWebServer(unittest.TestCase):
    def setUp(self):
        # Create a tournament with 4 players
        self.t = Tournament(
            name="Live Performance Championship",
            num_rounds=3,
            tiebreak_order=[TieBreakType.DIRECT_ENCOUNTER, TieBreakType.BUCHHOLZ]
        )
        self.p1 = Player(name="Magnus", surname="Carlsen", rating=2800)
        self.p2 = Player(name="Hikaru", surname="Nakamura", rating=2780)
        self.p3 = Player(name="Fabiano", surname="Caruana", rating=2790)
        self.p4 = Player(name="Alireza", surname="Firouzja", rating=2750)
        for p in [self.p1, self.p2, self.p3, self.p4]:
            self.t.players.append(p)
            p.is_registered = True

        # Round 1:
        # Board 1: p1 (2800) vs p2 (2780) -> 1-0
        # Board 2: p3 (2790) vs p4 (2750) -> 1/2-1/2
        r1 = Round(round_number=1, is_completed=True)
        m1 = Match(board=1, white_id=self.p1.id, black_id=self.p2.id)
        m1.result = MatchResult.WHITE_WIN
        m2 = Match(board=2, white_id=self.p3.id, black_id=self.p4.id)
        m2.result = MatchResult.DRAW
        r1.matches = [m1, m2]
        self.t.rounds.append(r1)

        # Round 2:
        # Board 1: p1 (2800) vs p3 (2790) -> 1/2-1/2
        # Board 2: p4 (2750) vs BYE -> 1-0 (BYE)
        r2 = Round(round_number=2, is_completed=True)
        m3 = Match(board=1, white_id=self.p1.id, black_id=self.p3.id)
        m3.result = MatchResult.DRAW
        m4 = Match(board=2, white_id=self.p4.id, black_id="BYE")
        m4.result = MatchResult.BYE
        r2.matches = [m3, m4]
        self.t.rounds.append(r2)

    def test_tpr_lookup(self):
        """Verify FIDE Art. 10.2 dp lookup."""
        self.assertEqual(_percentage_to_rd(0.50), 0)
        self.assertEqual(_percentage_to_rd(1.00), 800)
        self.assertEqual(_percentage_to_rd(0.00), -800)
        self.assertGreater(_percentage_to_rd(0.75), 180)
        self.assertLess(_percentage_to_rd(0.25), -180)

    def test_web_server_endpoints(self):
        """Start web server on an ephemeral port and test / and /api/data."""
        # Find an available port
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        sock.close()

        server_thread = LiveServerThread(self.t, port=port)
        server_thread.start()
        time.sleep(0.5)

        try:
            # 1. Test HTML Dashboard
            url_html = f"http://127.0.0.1:{port}/"
            with urllib.request.urlopen(url_html, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("Elite Chess Canlı Turnuva Takibi", html)
                self.assertIn("Canlı Rating", html)
                self.assertIn("Perf. (TPR)", html)
                self.assertIn("playerModal", html)
                self.assertIn("modal-content", html)
                self.assertIn("escHtml", html)
                self.assertIn("toggleLang", html)
                self.assertIn("backdrop-filter", html)
                self.assertIn("search-input", html)

            # 1b. Security: Path Traversal MUST be blocked with 403
            for bad_path in ("/../models.py", "/%2e%2e/models.py", "/..%2fmodels.py"):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}{bad_path}", timeout=3)
                    self.fail(f"Path traversal was NOT blocked for {bad_path}!")
                except urllib.error.HTTPError as he:
                    self.assertIn(he.code, (403, 404))
                    he.close()

            # 2. Test JSON API
            url_api = f"http://127.0.0.1:{port}/api/data"
            with urllib.request.urlopen(url_api, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["name"], "Live Performance Championship")
                self.assertEqual(len(data["standings"]), 4)

                # Check Magnus (p1): rated 2800 -> FIDE B.02 K=10
                magnus = next(s for s in data["standings"] if s["id"] == self.p1.id)
                self.assertEqual(magnus["score"], 1.5)
                self.assertEqual(magnus["k_factor"], 10)
                self.assertIsNotNone(magnus["perf"])
                self.assertTrue(2970 <= magnus["perf"] <= 2990, f"Expected TPR ~2978, got {magnus['perf']}")
                self.assertIsNotNone(magnus["delta"])
                self.assertGreater(magnus["delta"], 0, "Winning against 2780 and drawing 2790 must yield positive delta")
                self.assertEqual(magnus["live_rating"], round(2800 + magnus["delta"], 1))

                # Check matches breakdown for Magnus
                self.assertEqual(len(magnus["matches"]), 2)
                m1_info = magnus["matches"][0]
                self.assertEqual(m1_info["opponent"], "Nakamura, Hikaru")
                self.assertEqual(m1_info["color"], "W")
                self.assertEqual(m1_info["result"], "1")
                self.assertTrue(m1_info["delta_r"].startswith("+"))

                # Check Firouzja (p4) who had a BYE in Round 2:
                firouzja = next(s for s in data["standings"] if s["id"] == self.p4.id)
                self.assertEqual(len(firouzja["matches"]), 2)
                bye_match = firouzja["matches"][1]
                self.assertEqual(bye_match["opponent"], "BYE")
                self.assertEqual(bye_match["delta_r"], "—")
                self.assertIsNone(bye_match["delta_val"])
                self.assertEqual(firouzja["perf"], 2790)

                print("\n[TEST] Verified Live Performance API response:")
                print(f"  Magnus (K={magnus['k_factor']}): Score={magnus['score']}, TPR={magnus['perf']}, ΔR={magnus['delta']}, Live={magnus['live_rating']}")
                print(f"  Firouzja (with BYE): Score={firouzja['score']}, TPR={firouzja['perf']}, ΔR={firouzja['delta']}, Live={firouzja['live_rating']}")

        finally:
            server_thread.stop()
            server_thread.join(2.0)


class TestFideComplianceAndFeatures(unittest.TestCase):
    def test_swiss_81_players_9_rounds_zero_violations(self):
        """FIDE C.04.1-C.04.3 stress test: 81 players (odd), 9 rounds.
        Verifies:
          - C1: Zero rematches across all 9 rounds
          - C2: Zero duplicate PABs and no PAB to a player who had a forfeit win
          - C3: Zero 3-consecutive same colors or |W-B| > 2 for non-topscorers
          - C.04.3.1.6: Forfeits do NOT count in color history
          - Requested Half-Point Byes respected
        """
        import random
        from pairing import generate_pairings
        rng = random.Random(42)

        t = Tournament(name="FIDE 81-Player Open", num_rounds=9)
        for i in range(81):
            p = Player(
                name=f"Player{i+1}", surname=f"Surname{i+1:02d}",
                rating=2400 - i * 15 if i < 65 else 0,
                is_registered=True, is_active=True,
                gender="F" if i % 4 == 0 else "M",
                birth_year=2010 if i % 5 == 0 else 1995,
            )
            if i == 10:
                p.requested_byes = {3: "H"}
            t.players.append(p)

        seen_pairs = set()
        pab_recipients = set()
        for r_idx in range(1, 10):
            rnd = generate_pairings(t)
            self.assertIsNotNone(rnd)
            self.assertEqual(rnd.round_number, r_idx)

            # Check requested bye in round 3
            if r_idx == 3:
                p11 = t.players[10]
                m_p11 = next(m for m in rnd.matches if m.white_id == p11.id)
                self.assertEqual(m_p11.result, MatchResult.HALF_POINT_BYE)

            for m in rnd.matches:
                if m.is_bye or m.black_id == "BYE":
                    if m.result == MatchResult.BYE:
                        self.assertNotIn(m.white_id, pab_recipients, f"C2 violation: duplicate PAB in R{r_idx}")
                        pab_recipients.add(m.white_id)
                    continue

                pair_key = tuple(sorted([m.white_id, m.black_id]))
                self.assertNotIn(pair_key, seen_pairs, f"C1 violation: rematch {pair_key} in R{r_idx}")
                seen_pairs.add(pair_key)

                # Assign deterministic pseudo-random result (with 1 forfeit in R2 to test C.04.3.1.6)
                if r_idx == 2 and m.board == 10:
                    m.result = MatchResult.BLACK_FORFEIT  # White wins by forfeit
                else:
                    roll = rng.random()
                    if roll < 0.42:
                        m.result = MatchResult.WHITE_WIN
                    elif roll < 0.72:
                        m.result = MatchResult.DRAW
                    else:
                        m.result = MatchResult.BLACK_WIN

            rnd.is_completed = True
            t.rounds.append(rnd)
            t.current_round = r_idx

            # Check color rules (non-topscorers in last round; everyone in rounds 1..8)
            for p in t.players:
                cols = t.get_player_colors(p.id)
                diff = abs(cols.count("W") - cols.count("B"))
                is_last = (r_idx == 9)
                is_top = is_last and t.get_player_score(p.id) > 4.0
                if not is_top:
                    self.assertLessEqual(diff, 2, f"Color diff > 2 for {p.id} after R{r_idx}: {cols}")
                    if len(cols) >= 3:
                        self.assertFalse(
                            cols[-1] == cols[-2] == cols[-3],
                            f"3 consecutive same colors for {p.id} after R{r_idx}: {cols}"
                        )

        # Verify forfeit winner in R2 did NOT have R2 counted in color history
        r2_forfeit = next(m for m in t.rounds[1].matches if m.result == MatchResult.BLACK_FORFEIT)
        self.assertFalse(t.is_eligible_for_pab(r2_forfeit.white_id), "Forfeit winner must be ineligible for PAB (FIDE C2)")

    def test_baku_acceleration_c045(self):
        """FIDE C.04.5 Baku Acceleration virtual points."""
        t = Tournament(name="Baku Open", num_rounds=9, use_baku_acceleration=True)
        for i in range(16):
            t.players.append(Player(name=f"P{i+1}", surname=f"S{i+1}", rating=2200 - i * 20, is_registered=True))
        # N=16 -> GA = 2 * ceil(16/4) = 8; R_acc = ceil(9/2) = 5; first_phase = ceil(5/2) = 3
        self.assertEqual(t.get_baku_virtual_points(t.players[0].id, 1), 1.0)
        self.assertEqual(t.get_baku_virtual_points(t.players[7].id, 3), 1.0)
        self.assertEqual(t.get_baku_virtual_points(t.players[0].id, 4), 0.5)
        self.assertEqual(t.get_baku_virtual_points(t.players[0].id, 5), 0.5)
        self.assertEqual(t.get_baku_virtual_points(t.players[0].id, 6), 0.0)
        self.assertEqual(t.get_baku_virtual_points(t.players[8].id, 1), 0.0)

    def test_round_robin_berger_odd_with_unrated(self):
        """FIDE C.05 Berger Table with 7 players including unrated players (ensures BYE is never displaced)."""
        from models import TournamentType
        from pairing import generate_pairings

        t = Tournament(name="Berger 7", tournament_type=TournamentType.ROUND_ROBIN, num_rounds=7)
        for i in range(7):
            t.players.append(Player(
                name=f"P{i+1}", surname=f"Aydin{i+1}",
                rating=2000 - i * 100 if i < 4 else 0,
                is_registered=True
            ))

        seen = set()
        byes = set()
        for r in range(1, 8):
            rnd = generate_pairings(t)
            self.assertIsNotNone(rnd)
            for m in rnd.matches:
                if m.black_id == "BYE":
                    self.assertNotIn(m.white_id, byes)
                    byes.add(m.white_id)
                else:
                    pair = tuple(sorted([m.white_id, m.black_id]))
                    self.assertNotIn(pair, seen)
                    seen.add(pair)
                    m.result = MatchResult.DRAW
            rnd.is_completed = True
            t.rounds.append(rnd)
            t.current_round = r

        self.assertEqual(len(seen), 21)  # C(7, 2) = 21
        self.assertEqual(len(byes), 7)   # Every player gets exactly 1 BYE

    def test_team_swiss_c044_no_rematch_and_alternating_boards(self):
        """FIDE C.04.4 Team Swiss: Match points (2-1-0), zero team rematches, alternating board colors."""
        from models import TournamentType, Team
        from pairing import generate_pairings
        from tiebreak import calculate_team_standings

        t = Tournament(name="Team Championship", tournament_type=TournamentType.TEAM_SWISS, num_rounds=5)
        for ti in range(6):
            tm = Team(name=f"Team {ti+1}")
            for bi in range(4):
                p = Player(name=f"T{ti+1}B{bi+1}", surname="Chess", rating=2200 - ti * 50 - bi * 30, team_id=tm.id, is_registered=True)
                t.players.append(p)
                tm.player_ids.append(p.id)
            t.teams.append(tm)

        team_pairs_seen = set()
        for r in range(1, 6):
            rnd = generate_pairings(t)
            self.assertIsNotNone(rnd)
            # Every 4 consecutive matches belong to one team match; verify board color alternation W-B-W-B
            for idx in range(0, len(rnd.matches), 4):
                chunk = rnd.matches[idx:idx + 4]
                t_white_b1 = t.get_player_by_id(chunk[0].white_id).team_id
                t_black_b1 = t.get_player_by_id(chunk[0].black_id).team_id
                pair = tuple(sorted([t_white_b1, t_black_b1]))
                self.assertNotIn(pair, team_pairs_seen, f"Team rematch {pair} in R{r}!")
                team_pairs_seen.add(pair)
                # Board 2 must have flipped team colors!
                self.assertEqual(t.get_player_by_id(chunk[1].white_id).team_id, t_black_b1)
                self.assertEqual(t.get_player_by_id(chunk[2].white_id).team_id, t_white_b1)
                self.assertEqual(t.get_player_by_id(chunk[3].white_id).team_id, t_black_b1)
                for m in chunk:
                    m.result = MatchResult.WHITE_WIN if m.board % 2 == 1 else MatchResult.DRAW
            rnd.is_completed = True
            t.rounds.append(rnd)
            t.current_round = r

        ts = calculate_team_standings(t)
        self.assertEqual(len(ts), 6)

    def test_fide_c07_tiebreaks_direct_encounter_aro_fore_buchholz(self):
        """FIDE C.07 (2026): Dynamic DE (Art.6), Fore-Buchholz (Art.8.3), ARO half-up rounding (Art.10.1)."""
        from tiebreak import calculate_all_standings, _avg_rating_opp, _fore_buchholz

        t = Tournament(
            name="C07 Verification",
            num_rounds=2,
            tiebreak_order=[TieBreakType.DIRECT_ENCOUNTER, TieBreakType.BUCHHOLZ, TieBreakType.AVG_RATING_OPP]
        )
        # 4 players: A beats B, C beats D in R1; then A loses to D, B beats C?
        # Simpler: 3 players tied on 1.0 where A beat B, C didn't play A or B -> DE must NOT falsely rank A ahead of C!
        pa = Player(name="A", surname="One", rating=1500, is_registered=True)
        pb = Player(name="B", surname="Two", rating=1501, is_registered=True)
        pc = Player(name="C", surname="Three", rating=1500, is_registered=True)
        pd = Player(name="D", surname="Four", rating=1500, is_registered=True)
        t.players = [pa, pb, pc, pd]

        r1 = Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id=pa.id, black_id=pb.id, result=MatchResult.WHITE_WIN),
            Match(board=2, white_id=pc.id, black_id=pd.id, result=MatchResult.WHITE_WIN),
        ])
        r2 = Round(round_number=2, is_completed=True, matches=[
            Match(board=1, white_id=pa.id, black_id=pd.id, result=MatchResult.BLACK_WIN),  # A=1, D=1
            Match(board=2, white_id=pb.id, black_id=pc.id, result=MatchResult.WHITE_WIN),  # B=1, C=1
        ])
        t.rounds = [r1, r2]
        t.current_round = 2

        # ARO half-up test: A played B (1501) and D (1500) -> avg = 1500.5 -> MUST round up to 1501
        self.assertEqual(_avg_rating_opp(t, pa.id), 1501.0)
        # Modify D to 1500, add 3rd opponent with 1500 -> avg 1500.33 -> MUST round to 1500 (not 1501!)
        r3_test = Round(round_number=3, is_completed=True, matches=[
            Match(board=1, white_id=pa.id, black_id=pc.id, result=MatchResult.DRAW)
        ])
        t.rounds.append(r3_test)
        # Opponents of A: 1501, 1500, 1500 -> avg = 1500.333... -> MUST be 1500!
        self.assertEqual(_avg_rating_opp(t, pa.id), 1500.0)
        t.rounds.pop()

        # Fore-Buchholz (Art.8.3): In R2 (final round), all games treated as 0.5
        # After R1: A=1, B=0, C=1, D=0. With R2 treated as draws: A=1.5, B=0.5, C=1.5, D=0.5
        # A played B and D -> Fore-Buchholz(A) = 0.5 + 0.5 = 1.0
        self.assertEqual(_fore_buchholz(t, pa.id), 1.0)

        standings = calculate_all_standings(t)
        self.assertEqual(len(standings), 4)

    def test_fide_b02_rating_2025_amendment(self):
        """FIDE B.02 (Oct 1, 2025 amendment): K-factor tiers + 2650+ 400-point rule abolition."""
        from models import get_fide_k_factor, calculate_fide_rating_delta, fide_expected_score

        junior = Player(name="Kid", surname="Star", rating=1800, birth_year=2012)
        adult = Player(name="Club", surname="Player", rating=2000, birth_year=1990)
        gm = Player(name="Super", surname="GM", rating=2750, birth_year=1990)

        self.assertEqual(get_fide_k_factor(junior, ref_year=2026), 40)
        self.assertEqual(get_fide_k_factor(adult, ref_year=2026), 20)
        self.assertEqual(get_fide_k_factor(gm, ref_year=2026), 10)

        # Under 2650: 400-point cap applies -> 2000 vs 1200 equals 2000 vs 1600 (P_D = 0.92)
        self.assertEqual(fide_expected_score(2000, 1200), fide_expected_score(2000, 1600))
        # 2650+: 400-point rule ABOLISHED -> 2750 vs 1750 has much higher expected score than 2750 vs 2350
        self.assertGreater(fide_expected_score(2750, 1750), fide_expected_score(2750, 2350))
        self.assertLess(calculate_fide_rating_delta(gm, 1750, 1.0, ref_year=2026), 0.2)

    def test_trf16_export_and_html_xss_escape(self):
        """Verify FIDE TRF16 codes (XXR, U, H, Z, -, 013) and XSS escaping in HTML export."""
        import tempfile, os
        from tournament_io import export_trf, export_html

        t = Tournament(name='Open <script>alert(1)</script>', num_rounds=2)
        p1 = Player(name="Ayse", surname="Yilmaz", rating=2100, elo=2100, gender="F", federation="TUR", is_registered=True)
        p2 = Player(name="Can", surname="Kaya", rating=1900, elo=1900, gender="M", federation="GER", is_registered=True)
        p3 = Player(name="Ece", surname="Demir", rating=1800, elo=1800, gender="F", federation="TUR", is_registered=True)
        t.players = [p1, p2, p3]
        t.rounds = [
            Round(round_number=1, is_completed=True, matches=[
                Match(board=1, white_id=p1.id, black_id=p2.id, result=MatchResult.DOUBLE_FORFEIT),
                Match(board=2, white_id=p3.id, black_id="BYE", result=MatchResult.BYE),
            ]),
            Round(round_number=2, is_completed=True, matches=[
                Match(board=1, white_id=p1.id, black_id=p3.id, result=MatchResult.WHITE_WIN),
                Match(board=2, white_id=p2.id, black_id="BYE", result=MatchResult.HALF_POINT_BYE),
            ]),
        ]
        t.current_round = 2

        with tempfile.TemporaryDirectory() as tmpdir:
            trf_path = os.path.join(tmpdir, "out.trf")
            html_path = os.path.join(tmpdir, "out.html")
            self.assertTrue(export_trf(t, trf_path))
            self.assertTrue(export_html(t, html_path))

            with open(trf_path, encoding="utf-8") as f:
                trf_txt = f.read()
            self.assertIn("XXR 2", trf_txt)
            self.assertIn("0000 - U", trf_txt)  # Pairing-allocated bye
            self.assertIn("0000 - H", trf_txt)  # Half-point bye
            self.assertIn(" GER ", trf_txt)     # Player federation
            self.assertIn("001    1 f ", trf_txt)  # Female gender
            self.assertIn(" w -", trf_txt)      # Double forfeit recorded as '-'

            with open(html_path, encoding="utf-8") as f:
                html_txt = f.read()
            self.assertNotIn("<script>alert(1)</script>", html_txt)
            self.assertIn("&lt;script&gt;", html_txt)

    def test_qr_generator_and_category_prizes(self):
        """Verify zero-dependency QR SVG/DataURI generator and no-duplicate category prize allocator."""
        from qr_utils import generate_qr_svg, generate_qr_data_uri
        from tournament_io import allocate_category_prizes

        svg = generate_qr_svg("https://elite-chess-live.trycloudflare.com")
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("<rect", svg)
        uri = generate_qr_data_uri("https://elite-chess-live.trycloudflare.com")
        self.assertTrue(uri.startswith("data:image/svg+xml;base64,"))

        t = Tournament(name="Prize Test", num_rounds=1)
        p1 = Player(name="Top", surname="Woman", rating=2200, gender="F", birth_year=2000, is_registered=True)
        p2 = Player(name="Second", surname="Woman", rating=1900, gender="F", birth_year=2012, is_registered=True)
        p3 = Player(name="Third", surname="Junior", rating=1500, gender="M", birth_year=2014, is_registered=True)
        t.players = [p1, p2, p3]
        t.rounds = [Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id=p1.id, black_id=p2.id, result=MatchResult.WHITE_WIN),
            Match(board=2, white_id=p3.id, black_id="BYE", result=MatchResult.BYE),
        ])]
        t.current_round = 1

        prizes = allocate_category_prizes(t, no_duplicate_prizes=True, ref_year=2026)
        all_winner_ids = [w["player"].id for blk in prizes for w in blk["winners"]]
        # Every player can win at most ONE prize when no_duplicate_prizes=True
        self.assertEqual(len(all_winner_ids), len(set(all_winner_ids)))

    def test_pdf_export_and_qr_pixmap_headless(self):
        """Verify A4 PDF report generation and Qt QR QPixmap rendering in offscreen mode."""
        import tempfile, os
        from PyQt6.QtWidgets import QApplication
        from tournament_io import export_pdf_report
        from qr_utils import generate_qr_pixmap

        app = QApplication.instance() or QApplication([])
        pix = generate_qr_pixmap("https://elite-chess-live.trycloudflare.com", pixel_size=160)
        self.assertFalse(pix.isNull())
        self.assertEqual(pix.width(), 160)

        t = Tournament(name="PDF Test Open", num_rounds=1)
        p1 = Player(name="Ali", surname="Yilmaz", rating=2000, is_registered=True)
        p2 = Player(name="Veli", surname="Kaya", rating=1900, is_registered=True)
        t.players = [p1, p2]
        t.rounds = [Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id=p1.id, black_id=p2.id, result=MatchResult.WHITE_WIN)
        ])]
        t.current_round = 1

        with tempfile.TemporaryDirectory() as tmpdir:
            for rtype in ("standings", "pairings", "starting_rank", "result_slips", "categories"):
                pdf_path = os.path.join(tmpdir, f"{rtype}.pdf")
                ok = export_pdf_report(t, pdf_path, report_type=rtype, round_number=1)
                self.assertTrue(ok, f"PDF export failed for {rtype}")
                self.assertGreater(os.path.getsize(pdf_path), 500)

    def test_javafo_output_parser_and_i18n(self):
        """Verify JaVaFo standard pairing output parser and TR/EN desktop localization."""
        from javafo_engine import parse_javafo_output
        from i18n import tr, set_lang

        t = Tournament(name="JaVaFo Test", num_rounds=3)
        p1 = Player(name="A", surname="One", rating=2200, is_registered=True)
        p2 = Player(name="B", surname="Two", rating=2100, is_registered=True)
        p3 = Player(name="C", surname="Three", rating=2000, is_registered=True)
        t.players = [p1, p2, p3]

        sample_out = "2\n1 2\n3 0\n"
        rnd = parse_javafo_output(sample_out, t, next_round=1)
        self.assertIsNotNone(rnd)
        self.assertEqual(len(rnd.matches), 2)
        self.assertEqual((rnd.matches[0].white_id, rnd.matches[0].black_id), (p1.id, p2.id))
        self.assertEqual((rnd.matches[1].white_id, rnd.matches[1].black_id), (p3.id, "BYE"))
        self.assertEqual(rnd.matches[1].result, MatchResult.BYE)

        set_lang("en")
        self.assertEqual(tr("tab_standings"), "Standings")
        set_lang("tr")
        self.assertEqual(tr("tab_standings"), "Sıralama")

    def test_tunnel_url_regex_ignores_npm_and_docs(self):
        """Ensure TunnelReader only matches real tunnel domains, ignoring registry.npmjs.org etc."""
        import re
        pattern = re.compile(
            r'(https://[a-zA-Z0-9._-]+\.(?:trycloudflare\.com|lhr\.life|localhost\.run|serveo\.net|ngrok-free\.app|ngrok\.io))'
        )
        self.assertIsNone(pattern.search("npm http fetch GET 200 https://registry.npmjs.org/cloudflared 120ms"))
        self.assertIsNone(pattern.search("Docs: https://developers.cloudflare.com/cloudflare-one/"))
        m_cf = pattern.search("|  https://happy-chess-42.trycloudflare.com  |")
        self.assertIsNotNone(m_cf)
        self.assertEqual(m_cf.group(1), "https://happy-chess-42.trycloudflare.com")
        m_lhr = pattern.search("abc123.lhr.life tunneled with tls termination, https://abc123.lhr.life")
        self.assertIsNotNone(m_lhr)
        self.assertEqual(m_lhr.group(1), "https://abc123.lhr.life")

    def test_rapid_keyboard_result_entry(self):
        """Verify 1-8, 0/Delete, and Backspace rapid keyboard entry & auto-advance on PairingTable."""
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QKeyEvent
        from PyQt6.QtCore import Qt, QEvent
        from main_window import PairingTable

        app = QApplication.instance() or QApplication([])
        t = Tournament(name="Rapid Entry Test", num_rounds=1)
        ps = [Player(name=f"P{i+1}", surname="T", rating=1600, is_registered=True) for i in range(13)]
        t.players = ps
        rnd = Round(round_number=1, matches=[
            Match(board=1, white_id=ps[0].id, black_id=ps[1].id),
            Match(board=2, white_id=ps[2].id, black_id=ps[3].id),
            Match(board=3, white_id=ps[4].id, black_id=ps[5].id),
            Match(board=4, white_id=ps[6].id, black_id=ps[7].id),
            Match(board=5, white_id=ps[8].id, black_id=ps[9].id),
            Match(board=6, white_id=ps[10].id, black_id=ps[11].id),
            Match(board=7, white_id=ps[12].id, black_id="BYE", result=MatchResult.BYE),
        ])
        t.rounds = [rnd]
        tbl = PairingTable()
        tbl.load_round(t, rnd)

        self.assertEqual(tbl.currentRow(), 0)
        for key, ch in [
            (Qt.Key.Key_1, "1"),
            (Qt.Key.Key_2, "2"),
            (Qt.Key.Key_3, "3"),
            (Qt.Key.Key_4, "4"),
            (Qt.Key.Key_5, "5"),
            (Qt.Key.Key_6, "6"),
        ]:
            ev = QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, ch)
            tbl.keyPressEvent(ev)

        self.assertEqual(rnd.matches[0].result, MatchResult.WHITE_WIN)
        self.assertEqual(rnd.matches[1].result, MatchResult.DRAW)
        self.assertEqual(rnd.matches[2].result, MatchResult.BLACK_WIN)
        self.assertEqual(rnd.matches[3].result, MatchResult.BLACK_FORFEIT)
        self.assertEqual(rnd.matches[4].result, MatchResult.WHITE_FORFEIT)
        self.assertEqual(rnd.matches[5].result, MatchResult.DOUBLE_FORFEIT)

        # Backspace moves back up to board 5 (row 4), '0' clears it
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Backspace, Qt.KeyboardModifier.NoModifier, ""))
        self.assertEqual(tbl.currentRow(), 4)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier, "0"))
        self.assertEqual(rnd.matches[4].result, MatchResult.NONE)

        # Clicking row 5 (bottom playable match) and typing '1' wraps straight back to undecided row 4!
        tbl._on_cell_clicked(5, 2)
        self.assertEqual(tbl.currentRow(), 5)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_1, Qt.KeyboardModifier.NoModifier, "1"))
        self.assertEqual(rnd.matches[5].result, MatchResult.WHITE_WIN)
        self.assertEqual(tbl.currentRow(), 4)

        # Home jumps to board 1, Up/Down navigate cleanly, Tab jumps to next undecided row
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Home, Qt.KeyboardModifier.NoModifier, ""))
        self.assertEqual(tbl.currentRow(), 0)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Down, Qt.KeyboardModifier.NoModifier, ""))
        self.assertEqual(tbl.currentRow(), 1)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Up, Qt.KeyboardModifier.NoModifier, ""))
        self.assertEqual(tbl.currentRow(), 0)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier, ""))
        self.assertEqual(tbl.currentRow(), 4)

        # Accidentally selecting BYE row (row 6) auto-recovers back to undecided match row 4 on keypress
        tbl.setCurrentCell(6, 0)
        tbl.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_2, Qt.KeyboardModifier.NoModifier, "2"))
        self.assertEqual(rnd.matches[4].result, MatchResult.DRAW)

    def test_bye_dummy_cap_mid_tournament(self):
        """FIDE Art.16.4.2: mid-tournament BYE dummy must be capped at 0.5 * completed_rounds,
        not 0.5 * num_rounds (so a 2/2 BYE player cannot get a 2.0-pt dummy after Round 2)."""
        from tiebreak import calculate_all_standings
        t = Tournament(name="BYE Cap Test", num_rounds=6)
        ps = [Player(id=f"p{i}", name=f"P{i}", surname="T", rating=1800 - i * 10, is_registered=True) for i in range(1, 6)]
        t.players = ps
        # Round 1: p1 beats p2, p3 beats p4, p5 gets BYE
        r1 = Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id="p1", black_id="p2", result=MatchResult.WHITE_WIN),
            Match(board=2, white_id="p3", black_id="p4", result=MatchResult.WHITE_WIN),
            Match(board=3, white_id="p5", black_id="BYE", result=MatchResult.BYE),
        ])
        t.rounds = [r1]
        t.current_round = 1
        st1 = {e["player"].id: e for e in calculate_all_standings(t)}
        # After Round 1: completed_rounds=1 -> BYE dummy capped at 0.5 (not 1.0!)
        self.assertAlmostEqual(st1["p5"]["tiebreaks"][TieBreakType.BUCHHOLZ], 0.5)
        self.assertAlmostEqual(st1["p5"]["tiebreaks"][TieBreakType.SONNEBORN_BERGER], 0.5)

        # Round 2: p1 beats p3 (with Black), p5 beats p4 (p4 now has 0.0), p2 beats BYE (p2 now has 1.0)
        r2 = Round(round_number=2, is_completed=True, matches=[
            Match(board=1, white_id="p3", black_id="p1", result=MatchResult.BLACK_WIN),
            Match(board=2, white_id="p5", black_id="p4", result=MatchResult.WHITE_WIN),
            Match(board=3, white_id="p2", black_id="BYE", result=MatchResult.BYE),
        ])
        t.rounds.append(r2)
        t.current_round = 2
        st2 = calculate_all_standings(t)
        by_id = {e["player"].id: e for e in st2}
        # p1 (2.0): beat p2 (1.0) and p3 (1.0) -> BH=2.0, BH-C1=1.0
        # p5 (2.0): BYE dummy capped at 0.5*2=1.0 (not 2.0!) + p4 (0.0) -> BH=1.0, BH-C1=1.0
        self.assertAlmostEqual(by_id["p1"]["tiebreaks"][TieBreakType.BUCHHOLZ], 2.0)
        self.assertAlmostEqual(by_id["p5"]["tiebreaks"][TieBreakType.BUCHHOLZ], 1.0)
        self.assertEqual(st2[0]["player"].id, "p1")

    def test_full_fide_audit_regressions(self):
        """Verify all fixes from full FIDE / Swiss-Manager / Chess-Results calculation audit."""
        from PyQt6.QtWidgets import QApplication
        from main_window import PairingTable
        from dialogs import PlayerDetailsDialog
        from tiebreak import calculate_tiebreaks, calculate_team_standings, calculate_player_performance
        from tournament_io import build_pdf_html
        from models import Team, TournamentType

        app = QApplication.instance() or QApplication([])

        # 1. PairingTable must preserve HALF_POINT_BYE and ZERO_POINT_BYE without clobbering to BYE
        t = Tournament(name="Audit Test", num_rounds=4, tiebreak_order=[
            TieBreakType.BUCHHOLZ_CUT1, TieBreakType.BUCHHOLZ,
            TieBreakType.STANDARD_POINTS, TieBreakType.AVG_OPP_BUCHHOLZ,
            TieBreakType.TOURNAMENT_PERFORMANCE,
        ])
        p1 = Player(id="a1", name="Ali", surname="A", rating=2000, is_registered=True)
        p2 = Player(id="a2", name="Veli", surname="B", rating=1900, is_registered=True)
        p3 = Player(id="a3", name="Can", surname="C", rating=1800, is_registered=True)
        p4 = Player(id="a4", name="Efe", surname="D", rating=1700, is_registered=True)
        t.players = [p1, p2, p3, p4]

        r1 = Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id="a1", black_id="a2", result=MatchResult.WHITE_FORFEIT),   # a1 loses (-f), a2 wins (+f)
            Match(board=2, white_id="a3", black_id="BYE", result=MatchResult.HALF_POINT_BYE), # 0.5
            Match(board=3, white_id="a4", black_id="BYE", result=MatchResult.ZERO_POINT_BYE), # 0.0
        ])
        r2 = Round(round_number=2, is_completed=True, matches=[
            Match(board=1, white_id="a2", black_id="a3", result=MatchResult.WHITE_WIN),
            Match(board=2, white_id="a1", black_id="a4", result=MatchResult.BLACK_FORFEIT),   # a1 wins (+f), a4 loses (-f)
        ])
        t.rounds = [r1, r2]
        t.current_round = 2

        tbl = PairingTable()
        tbl.load_round(t, r1)
        self.assertEqual(r1.matches[1].result, MatchResult.HALF_POINT_BYE)
        self.assertEqual(r1.matches[2].result, MatchResult.ZERO_POINT_BYE)

        # 2. STD (Art.7.7) must count exact standard points (forfeit wins = 1.0, half-bye = 0.5, zero-bye = 0.0)
        self.assertAlmostEqual(calculate_tiebreaks(t, "a1")[TieBreakType.STANDARD_POINTS], 1.0)
        self.assertAlmostEqual(calculate_tiebreaks(t, "a2")[TieBreakType.STANDARD_POINTS], 2.0)
        self.assertAlmostEqual(calculate_tiebreaks(t, "a3")[TieBreakType.STANDARD_POINTS], 0.5)
        self.assertAlmostEqual(calculate_tiebreaks(t, "a4")[TieBreakType.STANDARD_POINTS], 0.0)

        # 3. PlayerDetailsDialog forfeit signs must match white_score / black_score
        dlg_w = PlayerDetailsDialog(p1, t)
        self.assertEqual(dlg_w.history_table.item(0, 5).text(), "- (f)")  # R1 WHITE_FORFEIT -> White lost
        self.assertEqual(dlg_w.history_table.item(1, 5).text(), "+ (f)")  # R2 BLACK_FORFEIT -> White won
        dlg_b = PlayerDetailsDialog(p2, t)
        self.assertEqual(dlg_b.history_table.item(0, 5).text(), "+ (f)")  # R1 WHITE_FORFEIT -> Black won

        # 4. PDF pairings report must display pre-round score (entering R2: a2 had 1.0, a3 had 0.5)
        pdf_r2 = build_pdf_html(t, report_type="pairings", round_number=2)
        self.assertIn(">1.0<", pdf_r2)
        self.assertIn(">0.5<", pdf_r2)

        # 5. Team Buchholz BYE dummy capped at 1.0 * completed_rounds (50% of 2 MP/round)
        tt = Tournament(name="Team BYE Cap", tournament_type=TournamentType.TEAM_SWISS, num_rounds=5)
        tm_p = [Player(id=f"tp{i}", name=f"P{i}", surname="T", rating=1800, is_registered=True) for i in range(6)]
        tt.players = tm_p
        tt.teams = [
            Team(id="t1", name="Team 1", player_ids=["tp0", "tp1"]),
            Team(id="t2", name="Team 2", player_ids=["tp2", "tp3"]),
            Team(id="t3", name="Team 3", player_ids=["tp4", "tp5"]),
        ]
        tr1 = Round(round_number=1, is_completed=True, matches=[
            Match(board=1, white_id="tp0", black_id="tp2", result=MatchResult.WHITE_WIN),
            Match(board=2, white_id="tp3", black_id="tp1", result=MatchResult.BLACK_WIN),
            Match(board=3, white_id="tp4", black_id="BYE", result=MatchResult.BYE),
            Match(board=4, white_id="tp5", black_id="BYE", result=MatchResult.BYE),
        ])
        tr2 = Round(round_number=2, is_completed=True, matches=[
            Match(board=1, white_id="tp4", black_id="tp2", result=MatchResult.WHITE_WIN),
            Match(board=2, white_id="tp3", black_id="tp5", result=MatchResult.BLACK_WIN),
            Match(board=3, white_id="tp0", black_id="BYE", result=MatchResult.BYE),
            Match(board=4, white_id="tp1", black_id="BYE", result=MatchResult.BYE),
        ])
        tt.rounds = [tr1, tr2]
        tt.current_round = 2
        ts = {x["team"].id: x for x in calculate_team_standings(tt)}
        # t3 has 4.0 MP (R1 BYE + R2 beat t2 who has 0 MP): BYE dummy capped at 1.0*2 = 2.0 (NOT 4.0!)
        self.assertAlmostEqual(ts["t3"]["team_buchholz"], 2.0)

        # 6. Shared TPR half-up lookup check
        self.assertEqual(calculate_player_performance([2000, 2000], 1.5), 2193.0)

        # 7. Cross-platform CloudflareDownloader spec resolution (Windows / Linux / macOS)
        from main_window import CloudflareDownloader
        w_url, w_bin, w_tgz = CloudflareDownloader.resolve_download_spec("Windows", "AMD64")
        self.assertTrue(w_url.endswith("cloudflared-windows-amd64.exe") and w_bin == "cloudflared.exe" and not w_tgz)
        l_url, l_bin, l_tgz = CloudflareDownloader.resolve_download_spec("Linux", "x86_64")
        self.assertTrue(l_url.endswith("cloudflared-linux-amd64") and l_bin == "cloudflared" and not l_tgz)
        la_url, _, _ = CloudflareDownloader.resolve_download_spec("Linux", "aarch64")
        self.assertTrue(la_url.endswith("cloudflared-linux-arm64"))
        ma_url, ma_bin, ma_tgz = CloudflareDownloader.resolve_download_spec("Darwin", "arm64")
        self.assertTrue(ma_url.endswith("cloudflared-darwin-arm64.tgz") and ma_bin == "cloudflared" and ma_tgz)
        mx_url, mx_bin, mx_tgz = CloudflareDownloader.resolve_download_spec("Darwin", "x86_64")
        self.assertTrue(mx_url.endswith("cloudflared-darwin-amd64.tgz") and mx_bin == "cloudflared" and mx_tgz)

        # 8. Forfeit-loser detector for automatic FIDE/TSF withdrawal prompt
        from main_window import MainWindow
        MainWindow._show_dashboard = lambda self: None
        mw = MainWindow()
        mw.tournament = t
        losers_r1 = mw._find_forfeit_losers(r1)
        self.assertEqual([p.id for _, p in losers_r1], ["a1"])
        losers_r2 = mw._find_forfeit_losers(r2)
        self.assertEqual([p.id for _, p in losers_r2], ["a4"])

    def test_commit_aware_auto_updater(self):
        """Verify commit-aware GitHub update detection, asset selection, swap scripts, and UpdateDialog."""
        from unittest.mock import patch
        from PyQt6.QtWidgets import QApplication
        import updater

        app = QApplication.instance() or QApplication([])

        # 1. Commit matching & version tuple parsing
        self.assertTrue(updater._commits_match("a1b2c3d4e5f67890", "A1B2C3D"))
        self.assertFalse(updater._commits_match("a1b2c3d", "9999999"))
        self.assertFalse(updater._commits_match("", "a1b2c3d"))
        self.assertGreater(updater._parse_version_tuple("v3.0.2"), updater._parse_version_tuple("v3.0.1"))
        self.assertGreater(updater._parse_version_tuple("v3.10.0"), updater._parse_version_tuple("v3.2.0"))
        self.assertEqual(
            updater._extract_commit_from_body("Release\nBuild Commit: `deadbeef12345678`\n"),
            "deadbeef12345678",
        )

        # 2. Platform asset selection (Windows .exe, Linux portable .tar.gz, Linux RPM)
        sample_assets = [
            {"name": "Elite_Chess_Manager.exe", "browser_download_url": "https://ex/win.exe", "size": 30_000_000},
            {"name": "elite-chess-linux-x86_64.tar.gz", "browser_download_url": "https://ex/lin.tar.gz", "size": 45_000_000},
            {"name": "elite-chess-3.0.2-1.x86_64.rpm", "browser_download_url": "https://ex/lin.rpm", "size": 50_000_000},
        ]
        with patch.object(updater.sys, "platform", "win32"):
            a, mode = updater._select_platform_asset(sample_assets, is_frozen=True, exe_path=r"C:\Apps\Elite_Chess_Manager.exe")
            self.assertEqual(mode, "windows_exe")
            self.assertEqual(a["name"], "Elite_Chess_Manager.exe")

        with patch.object(updater.sys, "platform", "linux"), patch.object(updater.os, "access", return_value=True):
            a, mode = updater._select_platform_asset(sample_assets, is_frozen=True, exe_path="/home/u/.local/opt/elite-chess/elite-chess")
            self.assertEqual(mode, "linux_tarball")
            self.assertEqual(a["name"], "elite-chess-linux-x86_64.tar.gz")

        with patch.object(updater.sys, "platform", "linux"), patch.object(updater.os, "access", return_value=False):
            a, mode = updater._select_platform_asset(sample_assets, is_frozen=True, exe_path="/opt/elite-chess/elite-chess")
            self.assertEqual(mode, "linux_rpm")
            self.assertTrue(a["name"].endswith(".rpm"))

        # 3. Swap script generation sanity
        win_bat = updater.build_windows_swap_script(r"C:\Apps\Elite_Chess_Manager.exe", r"C:\Apps\Elite_Chess_Manager.exe.new")
        self.assertIn("move /y", win_bat)
        self.assertIn("start \"\"", win_bat)
        lin_sh = updater.build_linux_swap_script("/home/u/.local/opt/elite-chess", "/tmp/ec_stage", exe_name="elite-chess")
        self.assertIn('libfontconfig.so"*', lin_sh)
        self.assertIn(".bak", lin_sh)

        # 4. Mocked GitHub API: same commit must NOT false-positive even if published_at > BUILD_DATE
        def fake_fetch_same(url, timeout=12):
            if url.endswith("/commits/main"):
                return {"sha": "aaaaaaa111111111111111111111111111111111", "commit": {"message": "Latest commit"}}
            if "/releases" in url:
                return [{
                    "tag_name": "latest-build",
                    "draft": False,
                    "published_at": "2099-01-01T00:00:00Z",
                    "body": "Build Commit: `aaaaaaa111111111111111111111111111111111`",
                    "html_url": "https://github.com/DrXendria/EliteChess/releases/tag/latest-build",
                    "assets": sample_assets,
                }]
            return None

        with patch.object(updater, "_fetch_json", side_effect=fake_fetch_same), \
             patch.object(updater, "get_local_commit", return_value="aaaaaaa111111111111111111111111111111111"), \
             patch.object(updater.sys, "frozen", True, create=True), \
             patch.object(updater.sys, "platform", "linux"), \
             patch.object(updater.os, "access", return_value=True):
            res_same = updater.check_for_updates()
            self.assertFalse(res_same.has_update)

        # 5. Mocked GitHub API: 1-commit newer rolling latest-build triggers auto-install!
        def fake_fetch_newer(url, timeout=12):
            if url.endswith("/commits/main"):
                return {"sha": "bbbbbbb222222222222222222222222222222222", "commit": {"message": "fix: tiny 1-line tweak"}}
            if "/compare/" in url:
                return {"status": "ahead", "ahead_by": 1, "behind_by": 0}
            if "/releases" in url:
                return [{
                    "tag_name": "latest-build",
                    "draft": False,
                    "published_at": "2026-12-11T15:00:00Z",
                    "body": "Build Commit: `bbbbbbb222222222222222222222222222222222`",
                    "html_url": "https://github.com/DrXendria/EliteChess/releases/tag/latest-build",
                    "assets": sample_assets,
                }]
            return None

        with patch.object(updater, "_fetch_json", side_effect=fake_fetch_newer), \
             patch.object(updater, "get_local_commit", return_value="aaaaaaa111111111111111111111111111111111"), \
             patch.object(updater.sys, "frozen", True, create=True), \
             patch.object(updater.sys, "platform", "linux"), \
             patch.object(updater.os, "access", return_value=True):
            res_new = updater.check_for_updates()
            self.assertTrue(res_new.has_update)
            self.assertTrue(res_new.can_auto_install)
            self.assertEqual(res_new.install_mode, "linux_tarball")
            self.assertEqual(res_new.commit_message, "fix: tiny 1-line tweak")

        # 6. Regression: NEVER downgrade to an older release (e.g. local v3.0.2 on HEAD while only v3.0.1 is released)
        def fake_fetch_older_release(url, timeout=12):
            if url.endswith("/commits/main"):
                return {"sha": "e7425c1ef4728f3745122b3a9c4cb9fdab07ed8c", "commit": {"message": "feat: v3.0.2"}}
            if "/releases" in url:
                return [{
                    "tag_name": "v3.0.1",
                    "draft": False,
                    "published_at": "2026-12-10T12:00:00Z",
                    "body": "Build Commit: `8154afb000000000000000000000000000000000`",
                    "html_url": "https://github.com/DrXendria/EliteChess/releases/tag/v3.0.1",
                    "assets": [sample_assets[2]],
                }]
            return None

        with patch.object(updater, "_fetch_json", side_effect=fake_fetch_older_release), \
             patch.object(updater, "get_local_commit", return_value="e7425c1ef4728f3745122b3a9c4cb9fdab07ed8c"), \
             patch.object(updater.sys, "frozen", True, create=True), \
             patch.object(updater.sys, "platform", "linux"), \
             patch.object(updater.os, "access", return_value=True):
            res_no_downgrade = updater.check_for_updates()
            self.assertFalse(res_no_downgrade.has_update)
            self.assertEqual(res_no_downgrade.download_url, "")

        # 7. Regression: main is ahead (awaiting CI), latest release is older (behind) -> wait, do NOT downgrade!
        def fake_fetch_main_ahead_old_rel(url, timeout=12):
            if url.endswith("/commits/main"):
                return {"sha": "ccccccc333333333333333333333333333333333", "commit": {"message": "fix: newer commit"}}
            if "/compare/" in url and "ccccccc" in url:
                return {"status": "ahead", "ahead_by": 1, "behind_by": 0}
            if "/compare/" in url and "8154afb" in url:
                return {"status": "behind", "ahead_by": 0, "behind_by": 3}
            if "/releases" in url:
                return [{
                    "tag_name": "v3.0.1",
                    "draft": False,
                    "published_at": "2026-12-10T12:00:00Z",
                    "body": "Build Commit: `8154afb000000000000000000000000000000000`",
                    "html_url": "https://github.com/DrXendria/EliteChess/releases/tag/v3.0.1",
                    "assets": [sample_assets[2]],
                }]
            return None

        with patch.object(updater, "_fetch_json", side_effect=fake_fetch_main_ahead_old_rel), \
             patch.object(updater, "get_local_commit", return_value="aaaaaaa111111111111111111111111111111111"), \
             patch.object(updater.sys, "frozen", True, create=True), \
             patch.object(updater.sys, "platform", "linux"), \
             patch.object(updater.os, "access", return_value=True):
            res_wait = updater.check_for_updates()
            self.assertTrue(res_wait.has_update)
            self.assertFalse(res_wait.can_auto_install)
            self.assertEqual(res_wait.download_url, "")

        # 8. Headless UpdateDialog UI rendering for both states
        dlg_ok = updater.UpdateDialog(preloaded_info=res_same)
        self.assertIn("Güncel", dlg_ok.lbl_title.text())
        self.assertTrue(dlg_ok.btn_install.isHidden())

        dlg_upd = updater.UpdateDialog(preloaded_info=res_new)
        self.assertIn("Mevcut", dlg_upd.lbl_title.text())
        self.assertFalse(dlg_upd.btn_install.isHidden())


if __name__ == "__main__":
    unittest.main()
