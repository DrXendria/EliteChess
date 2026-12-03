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

from models import calculate_fide_rating_delta, get_fide_k_factor
from tiebreak import calculate_all_standings, _percentage_to_rd, _round_half_up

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
    <style>
        :root {
            --bg-color: #f0f2f5; --card-bg: #ffffff; --text-color: #1f2937;
            --primary: #2563eb; --secondary: #64748b; --accent: #f59e0b;
            --border: #e5e7eb; --header-bg: #1e3a5f; --header-text: #ffffff;
        }
        [data-theme="dark"] {
            --bg-color: #0f172a; --card-bg: #1e293b; --text-color: #f1f5f9;
            --primary: #3b82f6; --secondary: #94a3b8; --accent: #fbbf24;
            --border: #334155; --header-bg: #0f172a; --header-text: #ffffff;
        }
        * { box-sizing: border-box; transition: background-color 0.2s, color 0.2s; }
        body { font-family: 'Inter', system-ui, sans-serif; margin: 0; background: var(--bg-color); color: var(--text-color); }
        .header { background: var(--header-bg); color: var(--header-text); padding: 1rem; display: flex; justify-content: space-between; align-items: center; position: sticky; top: 0; z-index: 100; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
        .container { max-width: 1000px; margin: 1rem auto; padding: 0 1rem; }
        .tabs { display: flex; background: var(--card-bg); border-radius: 12px; padding: 0.25rem; margin-bottom: 1rem; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
        .tab { flex: 1; padding: 0.75rem; text-align: center; cursor: pointer; border-radius: 10px; font-weight: 600; color: var(--secondary); }
        .tab.active { background: var(--primary); color: white; }
        .card { background: var(--card-bg); border-radius: 12px; padding: 1rem; box-shadow: 0 4px 6px -1px rgb(0 0 0 / 0.1); margin-bottom: 1rem; }
        table { width: 100%; border-collapse: collapse; }
        th { text-align: left; padding: 0.75rem; color: var(--secondary); font-size: 0.8rem; border-bottom: 2px solid var(--border); }
        td { padding: 0.75rem; border-bottom: 1px solid var(--border); }
        .rank { font-weight: bold; width: 40px; }
        .score { font-weight: 800; color: var(--primary); text-align: center; }
        .clickable-row { cursor: pointer; }
        .clickable-row:hover { background: rgba(0,0,0,0.02); }
        [data-theme="dark"] .clickable-row:hover { background: rgba(255,255,255,0.03); }
        
        .modal { display: none; position: fixed; z-index: 1000; left: 0; top: 0; width: 100%; height: 100%; background: rgba(0,0,0,0.7); backdrop-filter: blur(4px); }
        .modal-content { background: var(--card-bg); margin: 5% auto; padding: 1.5rem; border-radius: 16px; width: 95%; max-width: 600px; max-height: 85vh; overflow-y: auto; position: relative; }
        .close { float: right; font-size: 1.5rem; cursor: pointer; font-weight: bold; }
        
        .round-nav { display: flex; gap: 0.5rem; overflow-x: auto; padding-bottom: 0.5rem; margin-bottom: 1rem; }
        .round-btn { padding: 0.5rem 1rem; border: 1px solid var(--border); border-radius: 20px; cursor: pointer; background: var(--card-bg); white-space: nowrap; font-weight: 600; color: var(--secondary); }
        .round-btn.active { background: var(--primary); color: white; border-color: var(--primary); }
        
        .badge { padding: 2px 8px; border-radius: 6px; font-size: 0.7rem; font-weight: 800; text-transform: uppercase; }
        .badge-w { background: #e2e8f0; color: #475569; border: 1px solid #cbd5e1; }
        .badge-b { background: #1e293b; color: #f8fafc; border: 1px solid #334155; }
        .res-win { color: #16a34a; font-weight: bold; }
        .res-loss { color: #dc2626; font-weight: bold; }
        .res-draw { color: #d97706; font-weight: bold; }
        .delta-pos { color: #16a34a; font-weight: 700; }
        .delta-neg { color: #dc2626; font-weight: 700; }
        .delta-zero { color: var(--secondary); font-weight: 600; }
        .player-link:hover { text-decoration: underline; color: var(--primary); }
        .footer { text-align: center; color: var(--secondary); font-size: 0.75rem; margin: 2rem 0; }
    </style>
</head>
<body data-theme="dark">
    <div class="header">
        <h1 id="tournament-name">Yükleniyor...</h1>
        <div style="display:flex; gap:8px; align-items:center;">
            <button id="lang-btn" onclick="toggleLang()" style="background:none; border:1px solid white; color:white; border-radius:18px; padding:0 10px; height:34px; cursor:pointer; font-weight:700; font-size:0.8rem;">EN</button>
            <button onclick="toggleTheme()" style="background:none; border:1px solid white; color:white; border-radius:50%; width:36px; height:36px; cursor:pointer; display:flex; align-items:center; justify-content:center;">🌓</button>
        </div>
    </div>
    <div class="container">
        <div class="tabs">
            <div class="tab active" onclick="switchTab('standings')" id="tab-standings">Sıralama</div>
            <div class="tab" onclick="switchTab('pairings')" id="tab-pairings">Eşlendirmeler</div>
        </div>
        <div id="content-standings">
            <div class="card">
                <table>
                    <thead><tr><th>#</th><th id="th-player">Sporcu</th><th id="th-score" style="text-align:center">Puan</th></tr></thead>
                    <tbody id="standings-body"></tbody>
                </table>
            </div>
        </div>
        <div id="content-pairings" style="display:none">
            <div class="round-nav" id="round-nav"></div>
            <div id="pairings-list"></div>
        </div>
        <div class="footer">Elite Chess Tournament Manager | FIDE Compliant Live Broadcast</div>
    </div>

    <div id="playerModal" class="modal">
        <div class="modal-content">
            <span class="close" onclick="closeModal()">&times;</span>
            <div id="player-detail-content"></div>
        </div>
    </div>

    <script>
        let tournamentData = null;
        let selectedRound = 0;
        let currentLang = localStorage.getItem('lang') || 'tr';

        const I18N = {
            tr: {
                standings: "Sıralama", pairings: "Eşlendirmeler", player: "Sporcu", score: "Puan",
                round: "Tur", unpaired: "Eşleşmeyenler", withdrawn: "Çekilen / Ayrılanlar",
                noPairings: "Bu tur için eşlendirme bulunamadı.", waiting: "Bağlantı Bekleniyor...",
                rank: "Sıralama", startRtg: "Başlangıç", liveRtg: "Canlı Rating", perf: "Perf. (TPR)",
                totalPts: "Toplam Puan", matches: "maç", history: "Maç Geçmişi", board: "Masa",
                opponent: "Rakip", color: "Renk", result: "Sonuç", delta: "Canlı ΔR",
                unrated: "UKD'siz", whiteShort: "B", blackShort: "S", toggleBtn: "EN"
            },
            en: {
                standings: "Standings", pairings: "Pairings", player: "Player", score: "Pts",
                round: "Round", unpaired: "Unpaired", withdrawn: "Withdrawn",
                noPairings: "No pairings found for this round.", waiting: "Waiting for connection...",
                rank: "Rank", startRtg: "Initial", liveRtg: "Live Rating", perf: "Perf. (TPR)",
                totalPts: "Total Points", matches: "games", history: "Match History", board: "Board",
                opponent: "Opponent", color: "Col", result: "Result", delta: "Live ΔR",
                unrated: "Unrated", whiteShort: "W", blackShort: "B", toggleBtn: "TR"
            }
        };

        function t(key) { return (I18N[currentLang] || I18N.tr)[key] || key; }

        function escHtml(val) {
            return String(val === null || val === undefined ? '' : val)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
        }

        function toggleLang() {
            currentLang = currentLang === 'tr' ? 'en' : 'tr';
            localStorage.setItem('lang', currentLang);
            applyLangLabels();
            render();
        }

        function applyLangLabels() {
            document.getElementById('lang-btn').innerText = t('toggleBtn');
            document.getElementById('tab-standings').innerText = t('standings');
            document.getElementById('tab-pairings').innerText = t('pairings');
            document.getElementById('th-player').innerText = t('player');
            document.getElementById('th-score').innerText = t('score');
        }

        function toggleTheme() {
            const theme = document.body.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            document.body.setAttribute('data-theme', theme);
            localStorage.setItem('theme', theme);
        }
        if (localStorage.getItem('theme') === 'light') document.body.setAttribute('data-theme', 'light');
        applyLangLabels();

        function switchTab(tab) {
            document.getElementById('tab-standings').className = 'tab' + (tab === 'standings' ? ' active' : '');
            document.getElementById('tab-pairings').className = 'tab' + (tab === 'pairings' ? ' active' : '');
            document.getElementById('content-standings').style.display = tab === 'standings' ? 'block' : 'none';
            document.getElementById('content-pairings').style.display = tab === 'pairings' ? 'block' : 'none';
        }

        async function update() {
            try {
                const res = await fetch('/api/data?t=' + Date.now());
                tournamentData = await res.json();
                if (selectedRound === 0) selectedRound = tournamentData.current_round;
                render();
            } catch(e) { document.getElementById('tournament-name').innerText = t('waiting'); }
        }

        function render() {
            if (!tournamentData) return;
            document.getElementById('tournament-name').innerText = tournamentData.name;

            document.getElementById('standings-body').innerHTML = tournamentData.standings.map(p => `
                <tr class="clickable-row" data-pid="${escHtml(p.id)}">
                    <td class="rank">${p.rank}</td>
                    <td>
                        <small style="color:var(--accent)">${escHtml(p.title || '')}</small> <b>${escHtml(p.name)}</b><br>
                        <small style="color:var(--secondary)">
                            ${p.rating > 0 ? p.rating : escHtml(t('unrated'))}
                            ${(p.delta !== null && p.delta !== undefined) ? `<span style="color:${p.delta >= 0 ? '#16a34a' : '#dc2626'}; font-weight:600; margin-left:4px;">(${p.delta >= 0 ? '+' : ''}${p.delta.toFixed(1)})</span>` : ''}
                            ${p.club ? ' | ' + escHtml(p.club) : ''}
                        </small>
                    </td>
                    <td class="score">${p.score.toFixed(1)}</td>
                </tr>
            `).join('');

            let navHtml = "";
            tournamentData.rounds.forEach(r => {
                navHtml += `<button class="round-btn ${selectedRound===r.round_number?'active':''}" onclick="setRound(${r.round_number})">${escHtml(t('round'))} ${r.round_number}</button>`;
            });
            document.getElementById('round-nav').innerHTML = navHtml;

            const rnd = tournamentData.rounds.find(r => r.round_number === selectedRound);
            if (rnd) {
                let unpairedHtml = "";
                const hasUnpaired = tournamentData.unpaired && tournamentData.unpaired.length > 0;
                const hasWithdrawn = tournamentData.withdrawn && tournamentData.withdrawn.length > 0;

                if ((hasUnpaired || hasWithdrawn) && selectedRound === tournamentData.current_round) {
                    let items = "";
                    if (hasUnpaired) {
                        items += `<h3 style="font-size:0.75rem; color:var(--secondary); margin: 0.5rem 0; text-transform:uppercase;">${escHtml(t('unpaired'))}</h3>`;
                        items += `<div style="display:flex; flex-wrap:wrap; gap:0.5rem; margin-bottom:1rem">`;
                        items += tournamentData.unpaired.map(name => `<span class="badge badge-w" style="background:rgba(37, 99, 235, 0.1); color:var(--primary); border-color:var(--primary)">${escHtml(name)}</span>`).join('');
                        items += `</div>`;
                    }
                    if (hasWithdrawn) {
                        items += `<h3 style="font-size:0.75rem; color:var(--secondary); margin: 0.5rem 0; text-transform:uppercase;">${escHtml(t('withdrawn'))}</h3>`;
                        items += `<div style="display:flex; flex-wrap:wrap; gap:0.5rem">`;
                        items += tournamentData.withdrawn.map(name => `<span class="badge badge-w" style="opacity:0.6; text-decoration:line-through">${escHtml(name)}</span>`).join('');
                        items += `</div>`;
                    }

                    unpairedHtml = `
                        <div style="margin-top:1.5rem; border-top:1px solid var(--border); padding-top:1rem">
                            ${items}
                        </div>
                    `;
                }

                document.getElementById('pairings-list').innerHTML = `
                    <div class="card">
                        <table>
                            ${rnd.matches.map(m => `
                                <tr>
                                    <td style="width:30px"><small>${m.board}</small></td>
                                    <td style="width:40%; cursor:pointer; color:var(--primary)" data-pid="${escHtml(m.white_id)}">
                                        <b>${escHtml(m.white)}</b><br><small style="color:var(--secondary)">${escHtml(m.white_rating > 0 ? m.white_rating : t('unrated'))}</small>
                                    </td>
                                    <td style="text-align:center; font-weight:bold; width:60px">${escHtml(m.result)}</td>
                                    <td style="text-align:right; width:40%; ${m.black_id !== 'BYE' ? 'cursor:pointer; color:var(--primary)' : ''}" ${m.black_id !== 'BYE' ? `data-pid="${escHtml(m.black_id)}"` : ''}>
                                        <b>${escHtml(m.black)}</b><br><small style="color:var(--secondary)">${escHtml(m.black_rating > 0 ? m.black_rating : (m.black_id === 'BYE' ? '—' : t('unrated')))}</small>
                                    </td>
                                </tr>
                            `).join('')}
                        </table>
                        ${unpairedHtml}
                    </div>
                `;
            } else {
                document.getElementById('pairings-list').innerHTML = `<div class="card">${escHtml(t('noPairings'))}</div>`;
            }
        }

        function setRound(r) { selectedRound = r; render(); }

        document.addEventListener('click', function(e) {
            const target = e.target.closest('[data-pid]');
            if (target && target.getAttribute('data-pid')) {
                showPlayer(target.getAttribute('data-pid'));
            }
        });

        function showPlayer(id) {
            const p = tournamentData.standings.find(x => x.id == id);
            if (!p) return;

            const liveRatingDisplay = (p.live_rating !== null && p.live_rating !== undefined)
                ? `${p.live_rating.toFixed(1)} <span class="badge" style="background:${p.delta >= 0 ? 'rgba(22,163,74,0.15)' : 'rgba(220,38,38,0.15)'}; color:${p.delta >= 0 ? '#16a34a' : '#dc2626'}; margin-left:4px;">${p.delta >= 0 ? '+' : ''}${p.delta.toFixed(1)}</span>`
                : '<span style="color:var(--secondary)">—</span>';

            const perfDisplay = p.perf
                ? `<span style="color:var(--primary); font-weight:800; font-size:1.15rem">${p.perf}</span>`
                : '<span style="color:var(--secondary)">—</span>';

            const baseRatingDisplay = p.rating > 0
                ? `${p.rating}`
                : `<span style="color:var(--secondary)">${escHtml(t('unrated'))}</span>`;

            const playedMatchesCount = p.matches.filter(m => m.result !== '-').length;
            const kLabel = p.k_factor ? `FIDE B.02 (K=${p.k_factor})` : 'FIDE B.02';

            const content = `
                <div style="display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:1rem; border-bottom:1px solid var(--border); padding-bottom:0.75rem;">
                    <div>
                        <div style="display:flex; align-items:center; gap:8px;">
                            ${p.title ? `<span class="badge" style="background:var(--accent); color:#000;">${escHtml(p.title)}</span>` : ''}
                            <h2 style="margin:0; font-size:1.3rem;">${escHtml(p.name)}</h2>
                        </div>
                        ${p.club ? `<small style="color:var(--secondary);">${escHtml(p.club)}</small>` : ''}
                    </div>
                    <div style="text-align:right;">
                        <span style="font-size:0.8rem; color:var(--secondary);">${escHtml(t('rank'))}</span>
                        <div style="font-size:1.4rem; font-weight:800; color:var(--primary);">#${p.rank}</div>
                    </div>
                </div>

                <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(120px, 1fr)); gap:10px; margin-bottom:1.5rem;">
                    <div class="card" style="margin:0; padding:0.75rem; text-align:center; background:rgba(0,0,0,0.02); border:1px solid var(--border);">
                        <small style="color:var(--secondary); text-transform:uppercase; font-size:0.7rem; font-weight:700;">${escHtml(t('startRtg'))}</small>
                        <div style="font-size:1.1rem; font-weight:700; margin-top:4px;">${baseRatingDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--secondary);">UKD: ${p.ukd || '—'} | ELO: ${p.elo || '—'}</small>
                    </div>
                    <div class="card" style="margin:0; padding:0.75rem; text-align:center; background:rgba(0,0,0,0.02); border:1px solid var(--border);">
                        <small style="color:var(--secondary); text-transform:uppercase; font-size:0.7rem; font-weight:700;">${escHtml(t('liveRtg'))}</small>
                        <div style="font-size:1.1rem; font-weight:700; margin-top:4px;">${liveRatingDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--secondary);">${escHtml(kLabel)}</small>
                    </div>
                    <div class="card" style="margin:0; padding:0.75rem; text-align:center; background:rgba(0,0,0,0.02); border:1px solid var(--border);">
                        <small style="color:var(--secondary); text-transform:uppercase; font-size:0.7rem; font-weight:700;">${escHtml(t('perf'))}</small>
                        <div style="margin-top:4px;">${perfDisplay}</div>
                        <small style="font-size:0.7rem; color:var(--secondary);">FIDE C.07</small>
                    </div>
                    <div class="card" style="margin:0; padding:0.75rem; text-align:center; background:rgba(0,0,0,0.02); border:1px solid var(--border);">
                        <small style="color:var(--secondary); text-transform:uppercase; font-size:0.7rem; font-weight:700;">${escHtml(t('totalPts'))}</small>
                        <div style="font-size:1.2rem; font-weight:800; color:var(--primary); margin-top:4px;">${p.score.toFixed(1)}</div>
                        <small style="font-size:0.7rem; color:var(--secondary);">${playedMatchesCount} ${escHtml(t('matches'))}</small>
                    </div>
                </div>

                <h3 style="font-size:1rem; margin-bottom:0.75rem;">${escHtml(t('history'))}</h3>
                <table style="font-size:0.85rem">
                    <thead>
                        <tr>
                            <th style="width:36px;">${escHtml(t('round'))}</th>
                            <th style="width:45px;">${escHtml(t('board'))}</th>
                            <th>${escHtml(t('opponent'))}</th>
                            <th style="width:45px; text-align:center;">${escHtml(t('color'))}</th>
                            <th style="width:55px; text-align:center;">${escHtml(t('result'))}</th>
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
                                    <td><small style="color:var(--secondary)">M.${m.board}</small></td>
                                    <td>
                                        <b ${oppAttr}>${escHtml(m.opponent)}</b>
                                        <br><small style="color:var(--secondary)">(${escHtml(m.opp_rating_str)})</small>
                                    </td>
                                    <td style="text-align:center;">
                                        <span class="badge ${m.color === 'W' ? 'badge-w' : 'badge-b'}">${m.color === 'W' ? escHtml(t('whiteShort')) : escHtml(t('blackShort'))}</span>
                                    </td>
                                    <td style="text-align:center; font-size:1.05rem;" class="${resClass}"><b>${escHtml(m.result)}</b></td>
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

        function closeModal() { document.getElementById('playerModal').style.display = "none"; }
        window.onclick = e => { if(e.target == document.getElementById('playerModal')) closeModal(); }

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

            content_type, _ = mimetypes.guess_type(candidate)
            if not content_type:
                content_type = 'application/octet-stream'

            with open(candidate, 'rb') as f:
                content = f.read()
            self.send_response(200)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(content)))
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

            # Calculate TPR (FIDE C.07 Art. 10.2) with official half-up rounding
            perf_rating = None
            if rated_opp_ratings:
                aro = sum(rated_opp_ratings) / len(rated_opp_ratings)
                score_pct = rated_score / len(rated_opp_ratings)
                dp = _percentage_to_rd(score_pct)
                perf_rating = int(_round_half_up(aro + dp))

            live_rating = round(p.rating + total_delta, 1) if p.rating > 0 else None

            standings_json.append({
                "id": p.id,
                "rank": s["rank"],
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

        rounds_json = []
        for r in t.rounds:
            matches_json = []
            for m in r.matches:
                wp = t.get_player_by_id(m.white_id)
                bp = t.get_player_by_id(m.black_id) if m.black_id != "BYE" else None
                matches_json.append({
                    "board": m.board,
                    "white_id": m.white_id,
                    "white": wp.full_name if wp else m.white_id,
                    "white_rating": wp.rating if wp else 0,
                    "white_rating_str": str(wp.rating) if wp and wp.rating > 0 else "UKD'siz",
                    "black_id": m.black_id,
                    "black": bp.full_name if bp else "BYE",
                    "black_rating": bp.rating if bp else 0,
                    "black_rating_str": str(bp.rating) if bp and bp.rating > 0 else ("—" if m.black_id == "BYE" else "UKD'siz"),
                    "result": m.result.value,
                    "is_completed": m.result.is_decided
                })
            rounds_json.append({
                "round_number": r.round_number,
                "is_completed": r.is_completed,
                "matches": matches_json
            })

        return {
            "name": t.name,
            "type": t.tournament_type.value,
            "current_round": t.current_round,
            "num_rounds": t.num_rounds,
            "standings": standings_json,
            "rounds": rounds_json,
            "player_count": len(t.players),
            "unpaired": [p.full_name for p in t.players if p.is_active and p.is_registered and p.id not in [m.white_id for rnd in t.rounds if rnd.round_number == t.current_round for m in rnd.matches] and p.id not in [m.black_id for rnd in t.rounds if rnd.round_number == t.current_round for m in rnd.matches]],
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
