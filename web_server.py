import http.server
import json
import mimetypes
import threading
import os
import sys
import urllib.parse
try:
    from PyQt6.QtCore import pyqtSignal, QObject
except ImportError:
    class QObject:
        pass
    def pyqtSignal(*args):
        class DummySignal:
            def emit(self, *a, **k): pass
            def connect(self, *a, **k): pass
        return DummySignal()

from models import calculate_fide_rating_delta, get_fide_k_factor, MatchResult, TournamentType
from tiebreak import calculate_all_standings, calculate_team_standings, calculate_player_performance, _percentage_to_rd

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    bases = []
    if hasattr(sys, '_MEIPASS'):
        bases.append(sys._MEIPASS)
    bases.append(os.path.dirname(os.path.abspath(__file__)))
    bases.append(os.path.abspath("."))
    
    for base in bases:
        full_path = os.path.normpath(os.path.join(base, relative_path))
        if os.path.exists(full_path):
            return full_path
    return os.path.join(bases[0] if bases else os.path.abspath("."), relative_path)

class TournamentHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_instance = None 

    def log_message(self, format, *args):
        if self.server_instance:
            self.server_instance.log_signal.emit(format % args)

    def do_GET(self):
        if self.server_instance:
            self.server_instance.log_signal.emit(f"İstek geldi: {self.path}")

        raw_path = urllib.parse.unquote(self.path.split('?')[0])
        path = raw_path.strip('/')

        if path in ('', 'index.html', 'index', 'dashboard', 'live'):
            self.serve_embedded_html()
        elif path == 'api/data':
            self.serve_json()
        elif path == 'favicon.ico':
            self.serve_resource_file('logo.png')
        else:
            self.serve_resource_file(path)

    def serve_embedded_html(self):
        try:
            content = self.get_dashboard_html().encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            if self.server_instance:
                self.server_instance.log_signal.emit(f"Gömülü HTML hatası: {e}")
            self.send_error(500)

    def get_dashboard_html(self):
        # Fallback to external file if exists
        full_path = resource_path(os.path.join('resources', 'live_dashboard.html'))
        if os.path.exists(full_path):
            try:
                with open(full_path, 'r', encoding='utf-8') as f:
                    return f.read()
            except: pass
        
        return """<!DOCTYPE html>
<html lang="tr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Elite Chess Canlı Turnuva Takibi</title>
    <link rel="icon" href="/logo.png">
    <link rel="apple-touch-icon" href="/logo.png">
    <style>
        :root {
            color-scheme: light;
            --bg-base: #f4f5f6;
            --bg-glow-1: rgba(24, 25, 28, 0.05);
            --bg-glow-2: rgba(113, 113, 122, 0.06);
            --glass-bg: rgba(255, 255, 255, 0.80);
            --glass-bg-strong: rgba(255, 255, 255, 0.92);
            --glass-border: rgba(24, 25, 28, 0.09);
            --glass-shadow: 0 8px 28px rgba(15, 23, 42, 0.06);
            --text: #18191c;
            --text-muted: #646a73;
            --accent: #18191c;
            --accent-soft: rgba(24, 25, 28, 0.08);
            --accent-border: rgba(24, 25, 28, 0.18);
            --accent-text: #ffffff;
            --emerald: #15803d;
            --emerald-soft: rgba(21, 128, 61, 0.11);
            --danger: #dc2626;
            --danger-soft: rgba(220, 38, 38, 0.11);
            --row-hover: rgba(24, 25, 28, 0.04);
            --divider: rgba(24, 25, 28, 0.08);
        }
        [data-theme="dark"] {
            color-scheme: dark;
            --bg-base: #090a0c;
            --bg-glow-1: rgba(255, 255, 255, 0.06);
            --bg-glow-2: rgba(148, 163, 184, 0.05);
            --glass-bg: rgba(21, 23, 27, 0.72);
            --glass-bg-strong: rgba(17, 19, 22, 0.88);
            --glass-border: rgba(255, 255, 255, 0.085);
            --glass-shadow: 0 14px 36px rgba(0, 0, 0, 0.45);
            --text: #f3f4f6;
            --text-muted: #8b909a;
            --accent: #f3f4f6;
            --accent-soft: rgba(255, 255, 255, 0.09);
            --accent-border: rgba(255, 255, 255, 0.18);
            --accent-text: #0d0e10;
            --emerald: #22c55e;
            --emerald-soft: rgba(34, 197, 94, 0.13);
            --danger: #f87171;
            --danger-soft: rgba(248, 113, 113, 0.13);
            --row-hover: rgba(255, 255, 255, 0.035);
            --divider: rgba(255, 255, 255, 0.07);
        }

        * { box-sizing: border-box; }
        body {
            font-family: 'Inter', 'Noto Sans', system-ui, -apple-system, sans-serif;
            margin: 0;
            min-height: 100vh;
            background-color: var(--bg-base);
            background-image:
                radial-gradient(ellipse 75% 55% at 15% -10%, var(--bg-glow-1), transparent 60%),
                radial-gradient(ellipse 65% 50% at 90% 10%, var(--bg-glow-2), transparent 60%);
            background-attachment: fixed;
            color: var(--text);
            -webkit-font-smoothing: antialiased;
        }

        /* Sticky Glass Header */
        .header {
            position: sticky; top: 0; z-index: 100;
            background: var(--glass-bg-strong);
            backdrop-filter: blur(20px) saturate(150%);
            -webkit-backdrop-filter: blur(20px) saturate(150%);
            border-bottom: 1px solid var(--glass-border);
            padding: 0.75rem 1rem;
        }
        .header-inner {
            max-width: 1000px; margin: 0 auto;
            display: flex; justify-content: space-between; align-items: center; gap: 0.75rem;
        }
        .brand-wrap { display: flex; align-items: center; gap: 0.65rem; min-width: 0; }
        .brand-icon {
            width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0;
            display: flex; align-items: center; justify-content: center;
            background: var(--accent-soft); border: 1px solid var(--accent-border);
            overflow: hidden; padding: 2px;
        }
        .brand-icon img {
            width: 100%; height: 100%; object-fit: cover; border-radius: 8px; display: block;
        }
        .header h1 {
            margin: 0; font-size: clamp(0.98rem, 2.6vw, 1.28rem); font-weight: 700;
            letter-spacing: -0.01em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
        }
        .header-actions { display: flex; align-items: center; gap: 0.45rem; flex-shrink: 0; }
        .icon-btn {
            background: var(--glass-bg); color: var(--text);
            border: 1px solid var(--glass-border); border-radius: 10px;
            height: 34px; padding: 0 11px; cursor: pointer;
            font-weight: 700; font-size: 0.78rem;
            display: inline-flex; align-items: center; justify-content: center; gap: 4px;
            transition: transform 0.15s, border-color 0.2s, background 0.2s;
        }
        .icon-btn:hover { border-color: var(--accent); transform: translateY(-1px); }

        .container { max-width: 1000px; margin: 1rem auto 2rem; padding: 0 0.85rem; }

        /* Live Status Strip */
        .status-strip {
            display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
            gap: 0.5rem; margin-bottom: 0.9rem;
            padding: 0.6rem 0.9rem; border-radius: 14px;
            background: var(--glass-bg);
            backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
            border: 1px solid var(--glass-border);
            font-size: 0.8rem; color: var(--text-muted);
        }
        .status-pills { display: flex; flex-wrap: wrap; align-items: center; gap: 0.65rem; }
        .live-dot {
            display: inline-block; width: 8px; height: 8px; border-radius: 50%;
            background: var(--emerald); box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.6);
            animation: pulse 2s infinite; margin-right: 4px;
        }
        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0.55); }
            70% { box-shadow: 0 0 0 7px rgba(34, 197, 94, 0); }
            100% { box-shadow: 0 0 0 0 rgba(34, 197, 94, 0); }
        }
        .stat-chip {
            display: inline-flex; align-items: center; gap: 5px;
            font-weight: 600; color: var(--text);
        }
        .stat-chip span { color: var(--text-muted); font-weight: 500; }

        /* Controls: Tabs + Search */
        .controls-bar {
            display: flex; flex-wrap: wrap; gap: 0.65rem; align-items: center;
            margin-bottom: 0.9rem;
        }
        .tabs {
            display: flex; flex: 1 1 240px; gap: 4px; padding: 4px;
            background: var(--glass-bg);
            backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
            border: 1px solid var(--glass-border); border-radius: 14px;
        }
        .tab {
            flex: 1; padding: 0.6rem 0.85rem; text-align: center; cursor: pointer;
            border: none; background: transparent; border-radius: 10px;
            font-weight: 600; font-size: 0.88rem; color: var(--text-muted);
            transition: background 0.2s, color 0.2s;
        }
        .tab.active { background: var(--accent); color: var(--accent-text); }

        .search-wrap {
            position: relative; flex: 1 1 220px;
        }
        .search-input {
            width: 100%; padding: 0.68rem 2.2rem 0.68rem 2.25rem;
            border-radius: 14px; border: 1px solid var(--glass-border);
            background: var(--glass-bg); color: var(--text);
            backdrop-filter: blur(16px); -webkit-backdrop-filter: blur(16px);
            font-size: 0.88rem; outline: none; transition: border-color 0.2s;
        }
        .search-input:focus { border-color: var(--accent); }
        .search-icon {
            position: absolute; left: 0.78rem; top: 50%; transform: translateY(-50%);
            opacity: 0.55; pointer-events: none; font-size: 0.88rem;
        }
        .search-clear {
            position: absolute; right: 0.6rem; top: 50%; transform: translateY(-50%);
            background: none; border: none; color: var(--text-muted);
            cursor: pointer; font-size: 1rem; display: none; padding: 2px 6px;
        }

        /* Glass Card & Tables */
        .card {
            background: var(--glass-bg);
            backdrop-filter: blur(18px) saturate(140%);
            -webkit-backdrop-filter: blur(18px) saturate(140%);
            border: 1px solid var(--glass-border);
            border-radius: 16px; padding: 0.75rem 0.9rem;
            box-shadow: var(--glass-shadow); margin-bottom: 1rem;
            overflow-x: auto;
        }
        table { width: 100%; border-collapse: collapse; }
        th {
            text-align: left; padding: 0.65rem 0.55rem; color: var(--text-muted);
            font-size: 0.74rem; font-weight: 700; text-transform: uppercase;
            letter-spacing: 0.04em; border-bottom: 1px solid var(--divider);
        }
        td { padding: 0.7rem 0.55rem; border-bottom: 1px solid var(--divider); vertical-align: middle; }
        tbody tr:last-child td { border-bottom: none; }
        .rank { font-weight: 700; width: 44px; text-align: center; font-variant-numeric: tabular-nums; }
        .score {
            font-weight: 800; color: var(--accent); text-align: center;
            font-size: 1.02rem; font-variant-numeric: tabular-nums;
        }
        .tb-col { text-align: center; color: var(--text-muted); font-size: 0.82rem; font-variant-numeric: tabular-nums; }
        .clickable-row { cursor: pointer; transition: background 0.15s; }
        .clickable-row:hover { background: var(--row-hover); }

        /* Round Nav */
        .round-nav { display: flex; gap: 0.45rem; overflow-x: auto; padding-bottom: 0.4rem; margin-bottom: 0.75rem; }
        .round-btn {
            padding: 0.45rem 0.95rem; border: 1px solid var(--glass-border);
            border-radius: 999px; cursor: pointer; background: var(--glass-bg);
            backdrop-filter: blur(12px); white-space: nowrap;
            font-weight: 600; font-size: 0.82rem; color: var(--text-muted);
            transition: all 0.15s;
        }
        .round-btn.active { background: var(--accent); color: var(--accent-text); border-color: var(--accent); }
        .round-btn:hover:not(.active) { border-color: var(--accent); color: var(--text); }

        /* Pairings specifics */
        .board-pill {
            display: inline-flex; align-items: center; justify-content: center;
            min-width: 28px; height: 26px; padding: 0 6px; border-radius: 8px;
            background: var(--accent-soft); color: var(--accent);
            font-weight: 700; font-size: 0.78rem; font-variant-numeric: tabular-nums;
        }
        .piece-dot {
            display: inline-block; width: 10px; height: 10px; border-radius: 3px;
            vertical-align: middle; margin: 0 4px;
        }
        .piece-w { background: #f8fafc; border: 1px solid #94a3b8; }
        .piece-b { background: #1e293b; border: 1px solid #64748b; }
        .res-pill {
            display: inline-block; padding: 3px 9px; border-radius: 8px;
            font-weight: 700; font-size: 0.82rem; white-space: nowrap;
            font-variant-numeric: tabular-nums;
            background: rgba(148, 163, 184, 0.12); color: var(--text);
        }
        .res-pill.pending { color: var(--text-muted); font-weight: 600; }
        .res-pill.decided { background: var(--accent-soft); color: var(--accent); }
        .res-pill.bye { background: var(--emerald-soft); color: var(--emerald); }

        /* Badges & Semantic Colors */
        .badge { padding: 2px 7px; border-radius: 6px; font-size: 0.68rem; font-weight: 800; text-transform: uppercase; letter-spacing: 0.03em; }
        .badge-title { background: var(--accent-soft); color: var(--accent); border: 1px solid var(--accent-border); }
        .badge-w { background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; }
        .badge-b { background: #1e293b; color: #f8fafc; border: 1px solid #475569; }
        .res-win { color: var(--emerald); font-weight: 700; }
        .res-loss { color: var(--danger); font-weight: 700; }
        .res-draw { color: var(--accent); font-weight: 700; }
        .delta-pos { color: var(--emerald); font-weight: 700; }
        .delta-neg { color: var(--danger); font-weight: 700; }
        .delta-zero { color: var(--text-muted); font-weight: 600; }
        .player-link:hover { text-decoration: underline; color: var(--accent); }

        /* Active Match Banner in Modal */
        .active-match-box {
            padding: 0.8rem 1rem; border-radius: 12px; margin-bottom: 1rem;
            background: var(--accent-soft); border: 1px solid var(--accent-border);
            display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 0.5rem;
        }
        .tb-strip {
            display: flex; flex-wrap: wrap; gap: 0.45rem; margin-bottom: 1.1rem;
        }
        .tb-chip {
            padding: 4px 10px; border-radius: 8px; font-size: 0.76rem;
            background: var(--glass-bg); border: 1px solid var(--glass-border);
            color: var(--text-muted);
        }
        .tb-chip b { color: var(--text); margin-left: 3px; }

        /* Modal */
        .modal {
            display: none; position: fixed; z-index: 1000; inset: 0;
            background: rgba(5, 7, 12, 0.72);
            backdrop-filter: blur(8px); -webkit-backdrop-filter: blur(8px);
            padding: 1rem; overflow-y: auto;
        }
        .modal-content {
            background: var(--glass-bg-strong);
            backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
            border: 1px solid var(--glass-border);
            box-shadow: 0 24px 60px rgba(0, 0, 0, 0.5);
            margin: 3vh auto; padding: 1.35rem; border-radius: 20px;
            width: 100%; max-width: 640px; max-height: 88vh; overflow-y: auto; position: relative;
        }
        .close {
            float: right; font-size: 1.45rem; cursor: pointer; font-weight: 700;
            color: var(--text-muted); line-height: 1; padding: 2px 8px; border-radius: 8px;
        }
        .close:hover { color: var(--text); background: var(--row-hover); }

        .stat-grid {
            display: grid; grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
            gap: 0.6rem; margin-bottom: 1rem;
        }
        .stat-card {
            padding: 0.7rem 0.6rem; text-align: center; border-radius: 12px;
            background: var(--glass-bg); border: 1px solid var(--glass-border);
        }

        .empty-state { text-align: center; padding: 2rem 1rem; color: var(--text-muted); font-size: 0.9rem; }
        .footer { text-align: center; color: var(--text-muted); font-size: 0.75rem; margin: 1.75rem 0 0.5rem; }

        @media (max-width: 600px) {
            .hide-sm { display: none; }
            td, th { padding: 0.58rem 0.35rem; }
            .card { padding: 0.55rem 0.6rem; }
            .modal-content { padding: 1rem; margin: 1vh auto; }
        }
    </style>
</head>
<body data-theme="dark">
    <header class="header">
        <div class="header-inner">
            <div class="brand-wrap">
                <div class="brand-icon"><img src="/logo.png" alt="Elite Chess"></div>
                <h1 id="tournament-name">Yükleniyor...</h1>
            </div>
            <div class="header-actions">
                <button id="lang-btn" class="icon-btn" onclick="toggleLang()" aria-label="Language">EN</button>
                <button id="theme-btn" class="icon-btn" onclick="toggleTheme()" aria-label="Theme">☀️</button>
            </div>
        </div>
    </header>

    <main class="container">
        <div class="status-strip" id="status-strip">
            <div class="status-pills">
                <span class="stat-chip"><span class="live-dot"></span><span id="live-label">Canlı</span></span>
                <span class="stat-chip" id="stat-round">—</span>
                <span class="stat-chip" id="stat-players">—</span>
                <span class="stat-chip" id="stat-progress"></span>
            </div>
            <span id="last-updated" style="font-size:0.74rem;">—</span>
        </div>

        <div class="controls-bar">
            <div class="tabs" role="tablist">
                <button class="tab active" onclick="switchTab('standings')" id="tab-standings" role="tab">Sıralama</button>
                <button class="tab" onclick="switchTab('pairings')" id="tab-pairings" role="tab">Eşlendirmeler</button>
                <button class="tab" onclick="switchTab('crosstable')" id="tab-crosstable" role="tab">Çapraz Tablo</button>
                <button class="tab" onclick="switchTab('teams')" id="tab-teams" role="tab" style="display:none;">Takımlar</button>
            </div>
            <div class="search-wrap">
                <span class="search-icon">🔍</span>
                <input id="search-input" class="search-input" type="search" placeholder="Sporcu, kulüp veya masa ara..." oninput="onSearchInput(this.value)" autocomplete="off">
                <button id="search-clear" class="search-clear" onclick="clearSearch()" aria-label="Temizle">&times;</button>
            </div>
        </div>

        <div id="content-standings">
            <div class="card">
                <table>
                    <thead>
                        <tr id="standings-head">
                            <th class="rank">#</th>
                            <th id="th-player">Sporcu</th>
                            <th id="th-score" style="text-align:center;">Puan</th>
                        </tr>
                    </thead>
                    <tbody id="standings-body"></tbody>
                </table>
            </div>
        </div>

        <div id="content-pairings" style="display:none;">
            <div class="round-nav" id="round-nav"></div>
            <div id="pairings-list"></div>
        </div>

        <div id="content-crosstable" style="display:none;">
            <div class="card">
                <table>
                    <thead><tr id="crosstable-head"></tr></thead>
                    <tbody id="crosstable-body"></tbody>
                </table>
            </div>
        </div>

        <div id="content-teams" style="display:none;">
            <div class="card">
                <table>
                    <thead>
                        <tr>
                            <th class="rank">#</th>
                            <th id="th-team">Takım</th>
                            <th id="th-mp" style="text-align:center;">Maç P.</th>
                            <th id="th-gp" style="text-align:center;">Masa P.</th>
                            <th id="th-tbh" class="hide-sm" style="text-align:center;">BH</th>
                        </tr>
                    </thead>
                    <tbody id="teams-body"></tbody>
                </table>
            </div>
        </div>

        <div class="footer">Elite Chess Tournament Manager • FIDE Compliant Live Broadcast</div>
    </main>

    <div id="playerModal" class="modal" role="dialog" aria-modal="true">
        <div class="modal-content">
            <span class="close" onclick="closeModal()" aria-label="Kapat">&times;</span>
            <div id="player-detail-content"></div>
        </div>
    </div>

    <script>
        let tournamentData = null;
        let selectedRound = 0;
        let userPinnedRound = false;
        let lastKnownMaxRound = 0;
        let activeTab = 'standings';
        let searchQuery = '';
        let openPlayerId = null;
        let currentLang = localStorage.getItem('lang') || 'tr';

        const I18N = {
            tr: {
                live: "Canlı", standings: "Sıralama", pairings: "Eşlendirmeler", crosstable: "Çapraz Tablo", teams: "Takımlar",
                player: "Sporcu", score: "Puan", team: "Takım", mp: "Maç P.", gp: "Masa P.",
                round: "Tur", playersLabel: "Sporcu", doneMatches: "maç bitti", updated: "Güncellendi",
                searchPh: "Sporcu, kulüp veya masa ara...", noMatch: "Aramanızla eşleşen kayıt bulunamadı.",
                unpaired: "Eşleşmeyenler", withdrawn: "Çekilen / Ayrılanlar",
                noPairings: "Henüz eşlendirme yayınlanmadı.", waiting: "Bağlantı Bekleniyor...",
                rank: "Sıralama", startRtg: "Başlangıç", liveRtg: "Canlı Rating", perf: "Perf. (TPR)",
                totalPts: "Toplam Puan", matches: "maç", history: "Maç Geçmişi", board: "Masa",
                white: "Beyaz", black: "Siyah", opponent: "Rakip", color: "Renk", result: "Sonuç",
                delta: "Canlı ΔR", unrated: "UKD'siz", whiteShort: "B", blackShort: "S",
                whiteWord: "Beyaz", blackWord: "Siyah", activeMatch: "Güncel Masa",
                tiebreaks: "Eşitlik Bozma", toggleBtn: "EN"
            },
            en: {
                live: "Live", standings: "Standings", pairings: "Pairings", crosstable: "Crosstable", teams: "Teams",
                player: "Player", score: "Pts", team: "Team", mp: "Match Pts", gp: "Game Pts",
                round: "Round", playersLabel: "Players", doneMatches: "games finished", updated: "Updated",
                searchPh: "Search player, club, or board...", noMatch: "No matching entries found.",
                unpaired: "Unpaired", withdrawn: "Withdrawn",
                noPairings: "No pairings published yet.", waiting: "Waiting for connection...",
                rank: "Rank", startRtg: "Initial", liveRtg: "Live Rating", perf: "Perf. (TPR)",
                totalPts: "Total Points", matches: "games", history: "Match History", board: "Board",
                white: "White", black: "Black", opponent: "Opponent", color: "Col", result: "Result",
                delta: "Live ΔR", unrated: "Unrated", whiteShort: "W", blackShort: "B",
                whiteWord: "White", blackWord: "Black", activeMatch: "Current Board",
                tiebreaks: "Tie-Breaks", toggleBtn: "TR"
            }
        };

        function t(key) { return (I18N[currentLang] || I18N.tr)[key] || key; }

        function normTr(s) {
            return String(s || '').replace(/İ/g, 'i').replace(/I/g, 'ı').toLowerCase().trim();
        }

        function escHtml(val) {
            return String(val === null || val === undefined ? '' : val)
                .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
        }

        function toggleLang() {
            currentLang = currentLang === 'tr' ? 'en' : 'tr';
            localStorage.setItem('lang', currentLang);
            applyLangLabels();
            render();
            if (openPlayerId) showPlayer(openPlayerId);
        }

        function applyLangLabels() {
            document.getElementById('lang-btn').innerText = t('toggleBtn');
            document.getElementById('live-label').innerText = t('live');
            document.getElementById('tab-standings').innerText = t('standings');
            document.getElementById('tab-pairings').innerText = t('pairings');
            document.getElementById('tab-crosstable').innerText = t('crosstable');
            document.getElementById('tab-teams').innerText = t('teams');
            document.getElementById('th-team').innerText = t('team');
            document.getElementById('th-mp').innerText = t('mp');
            document.getElementById('th-gp').innerText = t('gp');
            document.getElementById('search-input').placeholder = t('searchPh');
        }

        function updateThemeBtn() {
            const isDark = document.body.getAttribute('data-theme') === 'dark';
            document.getElementById('theme-btn').innerText = isDark ? '☀️' : '🌙';
        }

        function toggleTheme() {
            const theme = document.body.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            document.body.setAttribute('data-theme', theme);
            localStorage.setItem('theme', theme);
            updateThemeBtn();
        }
        if (localStorage.getItem('theme') === 'light') document.body.setAttribute('data-theme', 'light');
        updateThemeBtn();
        applyLangLabels();

        function switchTab(tab) {
            activeTab = tab;
            ['standings', 'pairings', 'crosstable', 'teams'].forEach(k => {
                document.getElementById('tab-' + k).className = 'tab' + (tab === k ? ' active' : '');
                document.getElementById('content-' + k).style.display = tab === k ? 'block' : 'none';
            });
        }

        function onSearchInput(val) {
            searchQuery = val || '';
            document.getElementById('search-clear').style.display = searchQuery ? 'block' : 'none';
            render();
        }

        function clearSearch() {
            const el = document.getElementById('search-input');
            el.value = '';
            onSearchInput('');
            el.focus();
        }

        async function update() {
            try {
                const res = await fetch('/api/data?t=' + Date.now());
                tournamentData = await res.json();
                const maxRnd = (tournamentData.rounds && tournamentData.rounds.length > 0)
                    ? tournamentData.rounds[tournamentData.rounds.length - 1].round_number
                    : 0;
                if (selectedRound === 0 || (!userPinnedRound && maxRnd > lastKnownMaxRound)) {
                    selectedRound = maxRnd;
                }
                lastKnownMaxRound = maxRnd;
                const nowStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' });
                document.getElementById('last-updated').innerText = `${t('updated')}: ${nowStr}`;
                render();
                if (openPlayerId) showPlayer(openPlayerId);
            } catch (e) {
                document.getElementById('tournament-name').innerText = t('waiting');
            }
        }

        function rankBadge(rank) {
            if (rank === 1) return '🥇';
            if (rank === 2) return '🥈';
            if (rank === 3) return '🥉';
            return String(rank);
        }

        function render() {
            if (!tournamentData) return;
            document.getElementById('tournament-name').innerText = tournamentData.name;
            const q = normTr(searchQuery);

            // Live status strip
            const latestRnd = (tournamentData.rounds && tournamentData.rounds.length > 0)
                ? tournamentData.rounds[tournamentData.rounds.length - 1]
                : null;
            const displayRndNum = latestRnd ? latestRnd.round_number : tournamentData.current_round;
            document.getElementById('stat-round').innerHTML = `${escHtml(t('round'))} ${displayRndNum}/${tournamentData.num_rounds}`;
            document.getElementById('stat-players').innerHTML = `${tournamentData.player_count} <span>${escHtml(t('playersLabel'))}</span>`;
            if (latestRnd && latestRnd.matches) {
                const realMatches = latestRnd.matches.filter(m => m.black_id !== 'BYE');
                const doneCount = realMatches.filter(m => m.is_completed).length;
                document.getElementById('stat-progress').innerHTML = `${doneCount}/${realMatches.length} <span>${escHtml(t('doneMatches'))}</span>`;
            } else {
                document.getElementById('stat-progress').innerHTML = '';
            }

            // Show Teams tab if team_standings exist
            const hasTeams = tournamentData.team_standings && tournamentData.team_standings.length > 0;
            document.getElementById('tab-teams').style.display = hasTeams ? '' : 'none';

            // Standings header with Starting No., top 3 tiebreaks, and Rp (Chess-Results parity)
            const tbKeys = (tournamentData.tiebreak_order || []).slice(0, 3);
            document.getElementById('standings-head').innerHTML = `
                <th class="rank">#</th>
                <th class="tb-col hide-sm">No.</th>
                <th>${escHtml(t('player'))}</th>
                <th style="text-align:center;">${escHtml(t('score'))}</th>
                ${tbKeys.map(k => `<th class="tb-col hide-sm">${escHtml(k)}</th>`).join('')}
                <th class="tb-col hide-sm">Rp</th>
            `;

            const filteredStandings = tournamentData.standings.filter(p => {
                if (!q) return true;
                return normTr(p.name).includes(q) || normTr(p.club).includes(q) || String(p.rank) === q || String(p.starting_no) === q;
            });

            if (filteredStandings.length === 0) {
                document.getElementById('standings-body').innerHTML =
                    `<tr><td colspan="${5 + tbKeys.length}" class="empty-state">${escHtml(t('noMatch'))}</td></tr>`;
            } else {
                document.getElementById('standings-body').innerHTML = filteredStandings.map(p => `
                    <tr class="clickable-row" data-pid="${escHtml(p.id)}">
                        <td class="rank">${rankBadge(p.rank)}</td>
                        <td class="tb-col hide-sm">${p.starting_no || '—'}</td>
                        <td>
                            ${p.title ? `<span class="badge badge-title" style="margin-right:4px;">${escHtml(p.title)}</span>` : ''}
                            <b>${escHtml(p.name)}</b><br>
                            <small style="color:var(--text-muted)">
                                ${p.rating > 0 ? p.rating : escHtml(t('unrated'))}
                                ${(p.delta !== null && p.delta !== undefined && p.delta !== 0) ? `<span style="color:${p.delta > 0 ? 'var(--emerald)' : 'var(--danger)'}; font-weight:600; margin-left:4px;">(${p.delta > 0 ? '+' : ''}${p.delta.toFixed(1)})</span>` : ''}
                                ${p.club ? ' • ' + escHtml(p.club) : ''}
                            </small>
                        </td>
                        <td class="score">${p.score.toFixed(1)}</td>
                        ${tbKeys.map(k => `<td class="tb-col hide-sm">${Number((p.tiebreaks || {})[k] || 0).toFixed(1)}</td>`).join('')}
                        <td class="tb-col hide-sm">${p.perf ? p.perf : '—'}</td>
                    </tr>
                `).join('');
            }

            // Cross-Table render (Chess-Results / Swiss-Manager style R1..Rn)
            const totalRnds = tournamentData.num_rounds || (tournamentData.rounds ? tournamentData.rounds.length : 0);
            const ctTbKeys = (tournamentData.tiebreak_order || []).slice(0, 2);
            const rankById = {};
            tournamentData.standings.forEach(p => { rankById[p.id] = p.rank; });
            let ctHead = `<th class="rank">#</th><th class="tb-col hide-sm">No.</th><th>${escHtml(t('player'))}</th>`;
            for (let r = 1; r <= totalRnds; r++) ctHead += `<th class="tb-col">R${r}</th>`;
            ctHead += `<th style="text-align:center;">${escHtml(t('score'))}</th>` + ctTbKeys.map(k => `<th class="tb-col hide-sm">${escHtml(k)}</th>`).join('');
            document.getElementById('crosstable-head').innerHTML = ctHead;

            if (filteredStandings.length === 0) {
                document.getElementById('crosstable-body').innerHTML =
                    `<tr><td colspan="${4 + totalRnds + ctTbKeys.length}" class="empty-state">${escHtml(t('noMatch'))}</td></tr>`;
            } else {
                document.getElementById('crosstable-body').innerHTML = filteredStandings.map(p => {
                    const mByRnd = {};
                    (p.matches || []).forEach(m => { mByRnd[m.round] = m; });
                    let cells = '';
                    for (let r = 1; r <= totalRnds; r++) {
                        const m = mByRnd[r];
                        let txt = '—';
                        if (m) {
                            if (m.opponent === 'BYE') {
                                txt = m.result;
                            } else {
                                const oppRk = rankById[m.opp_id] || '?';
                                const colCh = m.color === 'W' ? 'w' : 'b';
                                const resCh = m.result === '-' ? '*' : m.result.replace(' (H)', 'f');
                                txt = `${oppRk}${colCh}${resCh}`;
                            }
                        }
                        cells += `<td class="tb-col" style="white-space:nowrap;">${escHtml(txt)}</td>`;
                    }
                    return `
                        <tr class="clickable-row" data-pid="${escHtml(p.id)}">
                            <td class="rank">${rankBadge(p.rank)}</td>
                            <td class="tb-col hide-sm">${p.starting_no || '—'}</td>
                            <td style="white-space:nowrap;"><b>${escHtml(p.name)}</b></td>
                            ${cells}
                            <td class="score">${p.score.toFixed(1)}</td>
                            ${ctTbKeys.map(k => `<td class="tb-col hide-sm">${Number((p.tiebreaks || {})[k] || 0).toFixed(1)}</td>`).join('')}
                        </tr>
                    `;
                }).join('');
            }

            // Round Nav
            let navHtml = "";
            tournamentData.rounds.forEach(r => {
                navHtml += `<button class="round-btn ${selectedRound === r.round_number ? 'active' : ''}" onclick="setRound(${r.round_number})">${escHtml(t('round'))} ${r.round_number}</button>`;
            });
            document.getElementById('round-nav').innerHTML = navHtml;

            const rnd = tournamentData.rounds.find(r => r.round_number === selectedRound);
            if (rnd) {
                const filteredMatches = rnd.matches.filter(m => {
                    if (!q) return true;
                    return normTr(m.white).includes(q) || normTr(m.black).includes(q) || String(m.board) === q;
                });

                let unpairedHtml = "";
                const hasUnpaired = tournamentData.unpaired && tournamentData.unpaired.length > 0;
                const hasWithdrawn = tournamentData.withdrawn && tournamentData.withdrawn.length > 0;
                const isLatestSelected = latestRnd && selectedRound === latestRnd.round_number;

                if ((hasUnpaired || hasWithdrawn) && isLatestSelected && !q) {
                    let items = "";
                    if (hasUnpaired) {
                        items += `<h3 style="font-size:0.74rem; color:var(--text-muted); margin:0.5rem 0; text-transform:uppercase;">${escHtml(t('unpaired'))}</h3>`;
                        items += `<div style="display:flex; flex-wrap:wrap; gap:0.4rem; margin-bottom:0.8rem">`;
                        items += tournamentData.unpaired.map(name => `<span class="badge badge-title">${escHtml(name)}</span>`).join('');
                        items += `</div>`;
                    }
                    if (hasWithdrawn) {
                        items += `<h3 style="font-size:0.74rem; color:var(--text-muted); margin:0.5rem 0; text-transform:uppercase;">${escHtml(t('withdrawn'))}</h3>`;
                        items += `<div style="display:flex; flex-wrap:wrap; gap:0.4rem">`;
                        items += tournamentData.withdrawn.map(name => `<span class="badge" style="opacity:0.65; border:1px solid var(--glass-border); text-decoration:line-through">${escHtml(name)}</span>`).join('');
                        items += `</div>`;
                    }
                    unpairedHtml = `<div style="margin-top:1.1rem; border-top:1px solid var(--divider); padding-top:0.8rem">${items}</div>`;
                }

                const matchesBody = filteredMatches.length === 0
                    ? `<tr><td colspan="4" class="empty-state">${escHtml(t('noMatch'))}</td></tr>`
                    : filteredMatches.map(m => {
                        const resText = m.result_display || m.result || '—';
                        const isBye = m.black_id === 'BYE';
                        const pillCls = isBye ? 'bye' : (m.is_completed ? 'decided' : 'pending');
                        return `
                            <tr>
                                <td style="width:42px; text-align:center;"><span class="board-pill">${m.board}</span></td>
                                <td style="width:40%; cursor:pointer;" data-pid="${escHtml(m.white_id)}">
                                    <span class="piece-dot piece-w"></span><b class="player-link">${escHtml(m.white)}</b><br>
                                    <small style="color:var(--text-muted); margin-left:18px;">#${m.white_no || '—'} • ${escHtml(m.white_rating > 0 ? m.white_rating : t('unrated'))} • <b>${Number(m.white_score || 0).toFixed(1)}</b></small>
                                </td>
                                <td style="text-align:center; width:78px;"><span class="res-pill ${pillCls}">${escHtml(resText)}</span></td>
                                <td style="text-align:right; width:40%; ${!isBye ? 'cursor:pointer;' : ''}" ${!isBye ? `data-pid="${escHtml(m.black_id)}"` : ''}>
                                    <b class="${!isBye ? 'player-link' : ''}">${escHtml(m.black)}</b>${!isBye ? '<span class="piece-dot piece-b"></span>' : ''}<br>
                                    <small style="color:var(--text-muted); margin-right:${!isBye ? '18px' : '0'};">${!isBye ? `<b>${Number(m.black_score || 0).toFixed(1)}</b> • ${escHtml(m.black_rating > 0 ? m.black_rating : t('unrated'))} • #${m.black_no || '—'}` : '—'}</small>
                                </td>
                            </tr>
                        `;
                    }).join('');

                document.getElementById('pairings-list').innerHTML = `
                    <div class="card">
                        <table>
                            <thead>
                                <tr>
                                    <th style="text-align:center;">${escHtml(t('board'))}</th>
                                    <th><span class="piece-dot piece-w"></span>${escHtml(t('white'))}</th>
                                    <th style="text-align:center;">${escHtml(t('result'))}</th>
                                    <th style="text-align:right;">${escHtml(t('black'))}<span class="piece-dot piece-b"></span></th>
                                </tr>
                            </thead>
                            <tbody>${matchesBody}</tbody>
                        </table>
                        ${unpairedHtml}
                    </div>
                `;
            } else {
                document.getElementById('pairings-list').innerHTML = `<div class="card empty-state">${escHtml(t('noPairings'))}</div>`;
            }

            // Team standings render
            if (hasTeams) {
                const filteredTeams = tournamentData.team_standings.filter(tm => !q || normTr(tm.name).includes(q));
                document.getElementById('teams-body').innerHTML = filteredTeams.map(tm => `
                    <tr>
                        <td class="rank">${rankBadge(tm.rank)}</td>
                        <td><b>${escHtml(tm.name)}</b></td>
                        <td class="score">${tm.match_points.toFixed(1)}</td>
                        <td class="tb-col">${tm.game_points.toFixed(1)}</td>
                        <td class="tb-col hide-sm">${tm.team_buchholz.toFixed(1)}</td>
                    </tr>
                `).join('');
            }
        }

        function setRound(r) {
            selectedRound = r;
            userPinnedRound = (r !== lastKnownMaxRound);
            render();
        }

        document.addEventListener('click', function(e) {
            const target = e.target.closest('[data-pid]');
            if (target && target.getAttribute('data-pid')) {
                showPlayer(target.getAttribute('data-pid'));
            }
        });

        document.addEventListener('keydown', function(e) {
            if (e.key === 'Escape') closeModal();
        });

        function showPlayer(id) {
            if (!tournamentData) return;
            const p = tournamentData.standings.find(x => x.id == id);
            if (!p) return;
            openPlayerId = id;

            const liveRatingDisplay = (p.live_rating !== null && p.live_rating !== undefined)
                ? `${p.live_rating.toFixed(1)} <span class="badge" style="background:${p.delta >= 0 ? 'var(--emerald-soft)' : 'var(--danger-soft)'}; color:${p.delta >= 0 ? 'var(--emerald)' : 'var(--danger)'}; margin-left:4px;">${p.delta >= 0 ? '+' : ''}${p.delta.toFixed(1)}</span>`
                : '<span style="color:var(--text-muted)">—</span>';

            const perfDisplay = p.perf
                ? `<span style="color:var(--accent); font-weight:800; font-size:1.15rem">${p.perf}</span>`
                : '<span style="color:var(--text-muted)">—</span>';

            const baseRatingDisplay = p.rating > 0
                ? `${p.rating}`
                : `<span style="color:var(--text-muted)">${escHtml(t('unrated'))}</span>`;

            const playedMatchesCount = p.matches.filter(m => m.result !== '-').length;
            const kLabel = p.k_factor ? `FIDE B.02 (K=${p.k_factor})` : 'FIDE B.02';

            // Active / latest round match banner
            const latestMatch = p.matches.length > 0 ? p.matches[p.matches.length - 1] : null;
            let activeBanner = '';
            if (latestMatch) {
                const colWord = latestMatch.color === 'W' ? t('whiteWord') : t('blackWord');
                const colDot = latestMatch.color === 'W' ? 'piece-w' : 'piece-b';
                activeBanner = `
                    <div class="active-match-box">
                        <div>
                            <small style="color:var(--accent); font-weight:700; text-transform:uppercase; font-size:0.7rem;">📍 ${escHtml(t('activeMatch'))} • ${escHtml(t('round'))} ${latestMatch.round}</small>
                            <div style="font-weight:700; margin-top:2px;">
                                ${escHtml(t('board'))} ${latestMatch.board} &nbsp;•&nbsp;
                                <span class="piece-dot ${colDot}"></span>${escHtml(colWord)} vs ${escHtml(latestMatch.opponent)}
                            </div>
                        </div>
                        <span class="res-pill ${latestMatch.result === '-' ? 'pending' : 'decided'}">${escHtml(latestMatch.result === '-' ? 'vs' : latestMatch.result)}</span>
                    </div>
                `;
            }

            // Tiebreaks strip
            const tbEntries = Object.entries(p.tiebreaks || {});
            const tbStrip = tbEntries.length > 0 ? `
                <div class="tb-strip">
                    ${tbEntries.map(([k, v]) => `<span class="tb-chip">${escHtml(k)}: <b>${Number(v).toFixed(1)}</b></span>`).join('')}
                </div>
            ` : '';

            const content = `
                <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:0.9rem; border-bottom:1px solid var(--divider); padding-bottom:0.7rem; padding-right:1.8rem;">
                    <div>
                        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                            ${p.title ? `<span class="badge badge-title">${escHtml(p.title)}</span>` : ''}
                            <h2 style="margin:0; font-size:1.25rem;">${escHtml(p.name)}</h2>
                        </div>
                        ${p.club ? `<small style="color:var(--text-muted);">${escHtml(p.club)}</small>` : ''}
                    </div>
                    <div style="text-align:right; flex-shrink:0;">
                        <span style="font-size:0.75rem; color:var(--text-muted);">${escHtml(t('rank'))}</span>
                        <div style="font-size:1.35rem; font-weight:800; color:var(--accent);">#${p.rank}</div>
                    </div>
                </div>

                ${activeBanner}

                <div class="stat-grid">
                    <div class="stat-card">
                        <small style="color:var(--text-muted); text-transform:uppercase; font-size:0.68rem; font-weight:700;">${escHtml(t('startRtg'))}</small>
                        <div style="font-size:1.08rem; font-weight:700; margin-top:4px;">${baseRatingDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--text-muted);">UKD: ${p.ukd || '—'} | ELO: ${p.elo || '—'}</small>
                    </div>
                    <div class="stat-card">
                        <small style="color:var(--text-muted); text-transform:uppercase; font-size:0.68rem; font-weight:700;">${escHtml(t('liveRtg'))}</small>
                        <div style="font-size:1.08rem; font-weight:700; margin-top:4px;">${liveRatingDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--text-muted);">${escHtml(kLabel)}</small>
                    </div>
                    <div class="stat-card">
                        <small style="color:var(--text-muted); text-transform:uppercase; font-size:0.68rem; font-weight:700;">${escHtml(t('perf'))}</small>
                        <div style="margin-top:4px;">${perfDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--text-muted);">FIDE C.07</small>
                    </div>
                    <div class="stat-card">
                        <small style="color:var(--text-muted); text-transform:uppercase; font-size:0.68rem; font-weight:700;">${escHtml(t('totalPts'))}</small>
                        <div style="font-size:1.18rem; font-weight:800; color:var(--accent); margin-top:4px;">${p.score.toFixed(1)}</div>
                        <small style="font-size:0.7rem; color:var(--text-muted);">${playedMatchesCount} ${escHtml(t('matches'))}</small>
                    </div>
                </div>

                ${tbStrip}

                <h3 style="font-size:0.95rem; margin:0 0 0.6rem;">${escHtml(t('history'))}</h3>
                <table style="font-size:0.84rem">
                    <thead>
                        <tr>
                            <th style="width:36px;">${escHtml(t('round'))}</th>
                            <th style="width:45px;">${escHtml(t('board'))}</th>
                            <th>${escHtml(t('opponent'))}</th>
                            <th style="width:45px; text-align:center;">${escHtml(t('color'))}</th>
                            <th style="width:58px; text-align:center;">${escHtml(t('result'))}</th>
                            <th style="width:65px; text-align:right;">${escHtml(t('delta'))}</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${p.matches.map(m => {
                            let resClass = "";
                            if (m.result.startsWith('1')) resClass = "res-win";
                            else if (m.result.startsWith('0')) resClass = "res-loss";
                            else if (m.result.includes('½')) resClass = "res-draw";

                            let deltaClass = "delta-zero";
                            if (m.delta_val > 0) deltaClass = "delta-pos";
                            else if (m.delta_val < 0) deltaClass = "delta-neg";

                            const oppAttr = m.opp_id ? `data-pid="${escHtml(m.opp_id)}" class="player-link" style="cursor:pointer;"` : '';

                            return `
                                <tr>
                                    <td><b>${m.round}</b></td>
                                    <td><small style="color:var(--text-muted)">M.${m.board}</small></td>
                                    <td>
                                        <b ${oppAttr}>${escHtml(m.opponent)}</b>
                                        <br><small style="color:var(--text-muted)">(${escHtml(m.opp_rating_str)})</small>
                                    </td>
                                    <td style="text-align:center;">
                                        <span class="badge ${m.color === 'W' ? 'badge-w' : 'badge-b'}">${m.color === 'W' ? escHtml(t('whiteShort')) : escHtml(t('blackShort'))}</span>
                                    </td>
                                    <td style="text-align:center; font-size:1rem;" class="${resClass}"><b>${escHtml(m.result)}</b></td>
                                    <td style="text-align:right; font-weight:700;" class="${deltaClass}">${escHtml(m.delta_r)}</td>
                                </tr>
                            `;
                        }).join('')}
                    </tbody>
                </table>
            `;
            document.getElementById('player-detail-content').innerHTML = content;
            document.getElementById('playerModal').style.display = "block";
        }

        function closeModal() {
            openPlayerId = null;
            document.getElementById('playerModal').style.display = "none";
        }
        window.onclick = e => { if (e.target == document.getElementById('playerModal')) closeModal(); };

        update();
        setInterval(update, 5000);
    </script>
</body>
</html>"""

    def serve_resource_file(self, rel_path: str):
        """Safely serve static files strictly confined within the resources/ directory."""
        try:
            # Reject absolute paths, null bytes, or directory traversal attempts
            if not rel_path or '\x00' in rel_path or rel_path.startswith(('/', '\\')):
                self.send_error(403)
                return

            resources_root = os.path.realpath(resource_path('resources'))
            candidate = os.path.realpath(os.path.join(resources_root, rel_path))

            # Strictly verify containment within resources_root
            if candidate != resources_root and not candidate.startswith(resources_root + os.sep):
                self.send_error(403)
                return

            if not os.path.isfile(candidate):
                self.send_error(404)
                return

            with open(candidate, 'rb') as f:
                content = f.read()

            content_type, _ = mimetypes.guess_type(candidate)
            if content.startswith(b'\xff\xd8\xff'):
                content_type = 'image/jpeg'
            elif content.startswith(b'\x89PNG\r\n\x1a\n'):
                content_type = 'image/png'
            elif content[:4] == b'RIFF' and content[8:12] == b'WEBP':
                content_type = 'image/webp'
            if not content_type:
                content_type = 'application/octet-stream'

            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Cache-Control', 'public, max-age=86400')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(content)
        except Exception:
            self.send_error(404)

    def serve_json(self):
        srv = self.server_instance
        if not srv or not srv.tournament:
            self.send_error(500)
            return
        try:
            with srv._lock:
                data = self._prepare_data(srv.tournament)
            content = json.dumps(data, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(content)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            if srv:
                srv.log_signal.emit(f"JSON Hatası: {e}")
            self.send_error(500)

    def _prepare_data(self, t):
        standings = calculate_all_standings(t)
        standings_json = []
        for s in standings:
            p = s["player"]
            rated_opp_ratings = []
            rated_score = 0.0
            total_delta = 0.0
            player_matches = []

            for rnd in t.rounds:
                for m in rnd.matches:
                    if m.white_id != p.id and m.black_id != p.id:
                        continue

                    is_white = (m.white_id == p.id)
                    opp_id = m.black_id if is_white else m.white_id
                    color_code = "W" if is_white else "B"

                    is_bye = m.is_bye or (is_white and m.black_id == "BYE")
                    opp = t.get_player_by_id(opp_id) if not is_bye else None

                    opp_name = opp.full_name if opp else ("BYE" if is_bye else "—")
                    opp_rating = opp.rating if opp else 0
                    opp_rating_str = str(opp_rating) if opp_rating > 0 else ("—" if is_bye else "UKD'siz")

                    res_display = "-"
                    match_delta = None
                    delta_r_str = "—"

                    if m.result.is_decided:
                        raw_score = m.result.white_score if is_white else m.result.black_score
                        if m.result.is_played:
                            if raw_score == 1.0: res_display = "1"
                            elif raw_score == 0.5: res_display = "½"
                            else: res_display = "0"
                        elif m.result.is_forfeit:
                            res_display = f"{'1' if raw_score == 1.0 else '0'} (H)"
                        elif is_bye:
                            res_display = f"{'1' if raw_score == 1.0 else ('½' if raw_score == 0.5 else '0')} (BYE)"
                        else:
                            res_display = str(raw_score)

                        # Only actually played games against rated opponents count for rating change and TPR
                        if m.result.is_played and opp and opp.rating > 0:
                            rated_opp_ratings.append(opp.rating)
                            rated_score += raw_score

                            if p.rating > 0:
                                match_delta = calculate_fide_rating_delta(p, opp.rating, raw_score)
                                total_delta += match_delta
                                delta_r_str = f"{'+' if match_delta > 0 else ''}{match_delta:.1f}"

                    player_matches.append({
                        "round": rnd.round_number,
                        "board": m.board,
                        "opp_id": opp.id if opp else "",
                        "opponent": opp_name,
                        "opp_rating": opp_rating,
                        "opp_rating_str": opp_rating_str,
                        "result": res_display,
                        "color": color_code,
                        "is_played": m.result.is_played if m.result.is_decided else False,
                        "delta_r": delta_r_str,
                        "delta_val": match_delta
                    })

            # Calculate TPR (FIDE C.07 Art. 10.2) via shared single source of truth
            perf_rating = int(calculate_player_performance(rated_opp_ratings, rated_score)) if rated_opp_ratings else None

            live_rating = round(p.rating + total_delta, 1) if p.rating > 0 else None

            standings_json.append({
                "id": p.id,
                "rank": s["rank"],
                "starting_no": t.get_player_pairing_number(p.id),
                "name": p.full_name,
                "title": p.display_title,
                "rating": p.rating,
                "ukd": p.ukd,
                "elo": p.elo,
                "club": p.club,
                "score": s["score"],
                "perf": perf_rating,
                "live_rating": live_rating,
                "k_factor": get_fide_k_factor(p) if p.rating > 0 else None,
                "delta": round(total_delta, 1) if p.rating > 0 else None,
                "matches": player_matches,
                "tiebreaks": {tb.value: s["tiebreaks"].get(tb, 0.0) for tb in t.tiebreak_order}
            })

        result_labels = {
            MatchResult.NONE: "vs",
            MatchResult.WHITE_WIN: "1 - 0",
            MatchResult.BLACK_WIN: "0 - 1",
            MatchResult.DRAW: "½ - ½",
            MatchResult.BLACK_FORFEIT: "1 - 0 (H)",
            MatchResult.WHITE_FORFEIT: "0 - 1 (H)",
            MatchResult.DOUBLE_FORFEIT: "0 - 0 (H)",
            MatchResult.BYE: "1 (BYE)",
            MatchResult.HALF_POINT_BYE: "½ (BYE)",
            MatchResult.ZERO_POINT_BYE: "0 (BYE)",
        }

        rounds_json = []
        for r in t.rounds:
            matches_json = []
            for m in r.matches:
                wp = t.get_player_by_id(m.white_id)
                bp = t.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
                matches_json.append({
                    "board": m.board,
                    "white_id": m.white_id,
                    "white_no": t.get_player_pairing_number(m.white_id) if wp else 0,
                    "white_score": t.get_player_score_after_round(m.white_id, r.round_number - 1) if wp else 0.0,
                    "white": wp.full_name if wp else m.white_id,
                    "white_rating": wp.rating if wp else 0,
                    "white_rating_str": str(wp.rating) if wp and wp.rating > 0 else "UKD'siz",
                    "black_id": m.black_id,
                    "black_no": t.get_player_pairing_number(m.black_id) if bp else 0,
                    "black_score": t.get_player_score_after_round(m.black_id, r.round_number - 1) if bp else 0.0,
                    "black": bp.full_name if bp else "BYE",
                    "black_rating": bp.rating if bp else 0,
                    "black_rating_str": str(bp.rating) if bp and bp.rating > 0 else ("—" if m.black_id == "BYE" else "UKD'siz"),
                    "result": m.result.value,
                    "result_display": result_labels.get(m.result, m.result.value),
                    "is_completed": m.result.is_decided
                })
            rounds_json.append({
                "round_number": r.round_number,
                "is_completed": r.is_completed,
                "matches": matches_json
            })

        latest_rnd_num = max((r.round_number for r in t.rounds), default=0)
        paired_latest = set()
        for rnd in t.rounds:
            if rnd.round_number == latest_rnd_num:
                for m in rnd.matches:
                    paired_latest.add(m.white_id)
                    if m.black_id != "BYE":
                        paired_latest.add(m.black_id)

        team_standings_json = []
        if t.tournament_type == TournamentType.TEAM_SWISS or t.teams:
            for ts in calculate_team_standings(t):
                team_standings_json.append({
                    "rank": ts["rank"],
                    "name": ts["team"].name,
                    "match_points": ts["match_points"],
                    "game_points": ts["game_points"],
                    "team_buchholz": ts["team_buchholz"],
                })

        return {
            "name": t.name,
            "type": t.tournament_type.value,
            "current_round": t.current_round,
            "num_rounds": t.num_rounds,
            "tiebreak_order": [tb.value for tb in t.tiebreak_order],
            "standings": standings_json,
            "team_standings": team_standings_json,
            "rounds": rounds_json,
            "player_count": len(t.players),
            "unpaired": [p.full_name for p in t.players if p.is_active and p.is_registered and latest_rnd_num > 0 and p.id not in paired_latest],
            "withdrawn": [p.full_name for p in t.players if not p.is_active]
        }

class LiveServerThread(threading.Thread):
    class Signaler(QObject):
        log_signal = pyqtSignal(str)

    def __init__(self, tournament, port=8000):
        super().__init__(daemon=True)
        self.tournament = tournament
        self.port = port
        self.httpd = None
        self._lock = threading.RLock()
        self.signaler = self.Signaler()
        self.log_signal = self.signaler.log_signal

    def run(self):
        handler = TournamentHandler
        handler.server_instance = self
        try:
            self.httpd = http.server.ThreadingHTTPServer(('0.0.0.0', self.port), handler)
            self.log_signal.emit(f"Sunucu başlatıldı: port {self.port}")
            self.httpd.serve_forever()
        except Exception as e:
            self.log_signal.emit(f"Sunucu hatası: {e}")

    def update_tournament(self, new_tournament):
        with self._lock:
            self.tournament = new_tournament

    def stop(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
