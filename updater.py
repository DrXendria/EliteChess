"""
Commit-aware GitHub Auto-Updater for Elite Chess Tournament Manager.
Detects both official versioned releases (v*) AND single-commit rolling builds (latest-build)
on main, downloads with 3-layer SSL/OS fallback, atomically replaces the running binary,
and relaunches cleanly on Windows, Linux, and source checkouts.
"""
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from dataclasses import dataclass
from typing import Optional

from build_info import APP_VERSION, BUILD_DATE, GITHUB_REPO, get_local_commit, get_short_commit

try:
    from PyQt6.QtCore import QThread, pyqtSignal, Qt
    from PyQt6.QtWidgets import (
        QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
        QProgressBar, QTextEdit, QMessageBox, QApplication
    )
    HAS_QT = True
except ImportError:
    HAS_QT = False
    class QThread:
        pass
    def pyqtSignal(*args):
        return None


@dataclass
class UpdateInfo:
    has_update: bool = False
    can_auto_install: bool = False
    install_mode: str = "manual"  # windows_exe | linux_tarball | linux_rpm | git_source | manual
    local_version: str = APP_VERSION
    local_commit: str = ""
    remote_version: str = ""
    remote_commit: str = ""
    remote_main_commit: str = ""
    commit_message: str = ""
    published_at: str = ""
    download_url: str = ""
    asset_name: str = ""
    asset_size: int = 0
    release_url: str = f"https://github.com/{GITHUB_REPO}/releases"
    status_note: str = ""


def _parse_version_tuple(tag: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", tag or "")
    return tuple(int(x) for x in nums) if nums else (0,)


def _commits_match(sha_a: str, sha_b: str) -> bool:
    a = (sha_a or "").strip().lower()
    b = (sha_b or "").strip().lower()
    if not a or not b:
        return False
    n = min(len(a), len(b))
    if n < 7:
        return a == b
    return a[:n] == b[:n]


def _extract_commit_from_body(body: str) -> str:
    if not body:
        return ""
    m = re.search(r"(?:Build\s*Commit|Commit)\s*:\s*`?([0-9a-fA-F]{7,40})`?", body)
    return m.group(1) if m else ""


def _fetch_json(url: str, timeout: int = 12) -> Optional[dict | list]:
    """Fetch JSON from GitHub API with certifi SSL + OS-native curl fallback."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"EliteChess/{APP_VERSION}",
    }
    try:
        import ssl
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        pass

    # Fallback to native OS curl (respects Windows Schannel / macOS Keychain / system proxy)
    curl_bin = shutil.which("curl.exe" if os.name == "nt" else "curl")
    if curl_bin:
        try:
            kwargs = dict(capture_output=True, text=True, timeout=timeout + 3, shell=False)
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run(
                [curl_bin, "-fsSL", "-H", "Accept: application/vnd.github+json", "-H", f"User-Agent: EliteChess/{APP_VERSION}", url],
                **kwargs,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return json.loads(proc.stdout)
        except Exception:
            pass
    return None


def _select_platform_asset(assets: list[dict], is_frozen: bool, exe_path: str) -> tuple[Optional[dict], str]:
    """Pick the best downloadable release asset & install_mode for the current environment."""
    if not is_frozen:
        repo_git = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".git")
        if os.path.exists(repo_git) and shutil.which("git"):
            return (None, "git_source")

    if sys.platform.startswith("win"):
        for a in assets:
            name = (a.get("name") or "").lower()
            if name.endswith(".exe"):
                return (a, "windows_exe" if is_frozen else "manual")
        return (None, "manual")

    if sys.platform.startswith("linux"):
        install_dir = os.path.dirname(os.path.abspath(exe_path)) if exe_path else ""
        writable = bool(is_frozen and install_dir and os.access(install_dir, os.W_OK))
        if writable:
            for a in assets:
                name = (a.get("name") or "").lower()
                if name.endswith(".tar.gz") and "linux" in name:
                    return (a, "linux_tarball")
        for a in assets:
            name = (a.get("name") or "").lower()
            if name.endswith(".rpm"):
                return (a, "linux_rpm")
        for a in assets:
            name = (a.get("name") or "").lower()
            if name.endswith(".tar.gz") and "linux" in name:
                return (a, "linux_tarball" if writable else "manual")
        return (None, "manual")

    return (None, "manual")


def _compare_commits(base_sha: str, head_sha: str, timeout: int = 8) -> str:
    """Ask GitHub Compare API whether head_sha is 'ahead', 'behind', 'identical', or 'diverged' from base_sha."""
    base = (base_sha or "").strip()
    head = (head_sha or "").strip()
    if not base or not head:
        return ""
    if _commits_match(base, head):
        return "identical"
    data = _fetch_json(f"https://api.github.com/repos/{GITHUB_REPO}/compare/{base}...{head}", timeout=timeout)
    if isinstance(data, dict):
        status = (data.get("status") or "").strip().lower()
        if status in ("ahead", "behind", "identical", "diverged"):
            return status
    return ""


def check_for_updates(timeout: int = 12) -> UpdateInfo:
    """Check GitHub main branch commits AND releases (including rolling latest-build) for forward-only updates."""
    local_commit = get_local_commit()
    is_frozen = bool(getattr(sys, "frozen", False))
    exe_path = sys.executable if is_frozen else os.path.abspath(__file__)

    info = UpdateInfo(
        local_version=APP_VERSION,
        local_commit=local_commit,
    )

    # 1. Fetch latest commit on `main` (catches EVERY single commit!)
    main_data = _fetch_json(f"https://api.github.com/repos/{GITHUB_REPO}/commits/main", timeout=timeout)
    if isinstance(main_data, dict) and main_data.get("sha"):
        info.remote_main_commit = main_data["sha"]
        commit_obj = main_data.get("commit") or {}
        info.commit_message = (commit_obj.get("message") or "").splitlines()[0].strip()
        info.published_at = ((commit_obj.get("committer") or {}).get("date") or "")

    # 2. Fetch recent releases (both official v* releases and rolling `latest-build` commit builds)
    releases = _fetch_json(f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=10", timeout=timeout)
    if not isinstance(releases, list):
        releases = []

    if not main_data and not releases:
        info.status_note = "GitHub'a erişilemedi. İnternet bağlantınızı kontrol edin."
        return info

    # Running from git source checkout: compare directly against `main` (forward-only)!
    repo_git = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".git")
    if not is_frozen and os.path.exists(repo_git) and shutil.which("git") and info.remote_main_commit:
        info.install_mode = "git_source"
        info.remote_commit = info.remote_main_commit
        info.remote_version = f"v{APP_VERSION}"
        if _commits_match(local_commit, info.remote_main_commit):
            info.status_note = "Uygulama en güncel commit ile çalışıyor."
            return info
        cmp_main = _compare_commits(local_commit, info.remote_main_commit, timeout=min(timeout, 8))
        if cmp_main == "behind":
            info.status_note = "Yerel geliştirme sürümü GitHub main dalından daha güncel."
        elif cmp_main == "ahead":
            info.has_update = True
            info.can_auto_install = True
            info.status_note = "GitHub main dalında yeni commit bulundu (git pull ile güncellenebilir)."
        else:
            info.status_note = "Yerel commit GitHub ile farklılaşmış (manuel git kontrolü önerilir)."
        return info

    # Fast path for packaged binaries: if already running the exact HEAD of `main`, never downgrade to older releases!
    if local_commit and info.remote_main_commit and _commits_match(local_commit, info.remote_main_commit):
        info.remote_version = f"v{APP_VERSION}"
        info.remote_commit = info.remote_main_commit
        info.status_note = "En güncel sürüm ve commit yüklü!"
        return info

    # Check whether GitHub `main` is strictly ahead or behind our local commit
    main_cmp = ""
    if local_commit and info.remote_main_commit:
        main_cmp = _compare_commits(local_commit, info.remote_main_commit, timeout=min(timeout, 8))
        if main_cmp == "behind":
            info.remote_version = f"v{APP_VERSION}"
            info.remote_commit = info.remote_main_commit
            info.status_note = "Yerel derleme GitHub main dalından daha güncel."
            return info

    # Packaged binary mode: inspect releases and match commit/version + OS asset
    best_rel = None
    best_asset = None
    best_mode = "manual"
    best_commit = ""
    best_pub = ""
    best_score = (-1, "", (0,))

    for rel in releases:
        if rel.get("draft"):
            continue
        assets = rel.get("assets") or []
        asset, mode = _select_platform_asset(assets, is_frozen, exe_path)
        tag = rel.get("tag_name") or ""
        rel_commit = _extract_commit_from_body(rel.get("body") or "")
        if not rel_commit and tag:
            ref_data = _fetch_json(f"https://api.github.com/repos/{GITHUB_REPO}/git/ref/tags/{tag}", timeout=6)
            if isinstance(ref_data, dict):
                obj = ref_data.get("object") or {}
                rel_commit = obj.get("sha") or ""
        timestamps = [rel.get("published_at") or "", rel.get("created_at") or ""]
        timestamps.extend((a.get("updated_at") or "") for a in assets)
        pub = max(timestamps) if timestamps else ""
        ver_t = _parse_version_tuple(tag) if tag.startswith("v") else (0,)
        # Prefer the freshest published/updated release that carries an executable asset for this OS
        has_asset_flag = 1 if asset else 0
        cand_score = (has_asset_flag, pub, ver_t)
        if best_rel is None or cand_score > best_score:
            best_rel = rel
            best_asset = asset
            best_mode = mode
            best_commit = rel_commit
            best_pub = pub
            best_score = cand_score

    release_is_newer = False
    if best_rel:
        tag = best_rel.get("tag_name") or APP_VERSION
        local_ver_t = _parse_version_tuple(APP_VERSION)
        remote_ver_t = _parse_version_tuple(tag) if tag.startswith("v") else None
        version_newer = bool(remote_ver_t is not None and remote_ver_t > local_ver_t)
        version_older = bool(remote_ver_t is not None and remote_ver_t < local_ver_t)
        same_commit = bool(best_commit and local_commit and _commits_match(local_commit, best_commit))

        if not version_older and not same_commit:
            if best_commit and local_commit:
                rel_cmp = _compare_commits(local_commit, best_commit, timeout=min(timeout, 8))
                if rel_cmp == "ahead":
                    release_is_newer = True
                elif rel_cmp in ("behind", "identical"):
                    release_is_newer = False
                else:
                    # Unknown compare (e.g., unpushed local SHA): only upgrade if version or build date is strictly newer
                    release_is_newer = version_newer or bool(BUILD_DATE and best_pub and best_pub > BUILD_DATE)
            else:
                date_newer = bool(not best_commit and BUILD_DATE and best_pub and best_pub > BUILD_DATE)
                unknown_local = bool(not local_commit and (version_newer or date_newer or bool(best_commit)))
                release_is_newer = version_newer or date_newer or unknown_local

        if release_is_newer:
            info.remote_version = tag
            info.remote_commit = best_commit or info.remote_main_commit
            info.release_url = best_rel.get("html_url") or info.release_url
            if best_pub:
                info.published_at = best_pub
            if best_asset:
                info.download_url = best_asset.get("browser_download_url") or ""
                info.asset_name = best_asset.get("name") or ""
                info.asset_size = int(best_asset.get("size") or 0)
                info.install_mode = best_mode

            info.has_update = True
            info.can_auto_install = bool(
                info.download_url and best_mode in ("windows_exe", "linux_tarball", "linux_rpm")
            )
            if info.can_auto_install:
                info.status_note = "Yeni sürüm / commit paketi indirip kurulmaya hazır!"
            else:
                info.status_note = "Yeni güncelleme bulundu (GitHub Releases sayfasından indirebilirsiniz)."
            return info

    # No newer release package exists yet; check if `main` has newer commits awaiting CI build
    if main_cmp == "ahead":
        info.has_update = True
        info.can_auto_install = False
        info.remote_version = "main"
        info.remote_commit = info.remote_main_commit
        info.status_note = (
            "GitHub'da yeni bir commit tespit edildi; otomatik derleme tamamlandığında "
            "tek tıkla indirilebilecek (birkaç dakika sonra tekrar deneyin)."
        )
    else:
        info.remote_version = f"v{APP_VERSION}"
        info.remote_commit = info.remote_main_commit or local_commit
        info.status_note = "En güncel sürüm ve commit yüklü!"

    return info


def download_file_resilient(url: str, dest_path: str, progress_cb=None) -> None:
    """Download file using 3-layer fallback: urllib+certifi -> curl -> PowerShell."""
    try:
        import ssl
        try:
            import certifi
            ctx = ssl.create_default_context(cafile=certifi.where())
        except Exception:
            ctx = ssl.create_default_context()
        req = urllib.request.Request(url, headers={"User-Agent": f"EliteChess/{APP_VERSION}"})
        with urllib.request.urlopen(req, timeout=180, context=ctx) as resp, open(dest_path, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            last_pct = -1
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if progress_cb and total > 0:
                    pct = min(99, int(done * 100 / total))
                    if pct != last_pct:
                        last_pct = pct
                        progress_cb(pct)
        if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 100_000:
            if progress_cb:
                progress_cb(100)
            return
    except Exception:
        pass

    kwargs = dict(capture_output=True, text=True, timeout=240, shell=False)
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

    curl_bin = shutil.which("curl.exe" if os.name == "nt" else "curl")
    if curl_bin:
        if progress_cb:
            progress_cb(30)
        proc = subprocess.run([curl_bin, "-fSL", "--retry", "2", "-o", dest_path, url], **kwargs)
        if proc.returncode == 0 and os.path.isfile(dest_path) and os.path.getsize(dest_path) > 100_000:
            if progress_cb:
                progress_cb(100)
            return

    if sys.platform.startswith("win"):
        ps_bin = shutil.which("powershell.exe") or shutil.which("powershell")
        if ps_bin:
            cmd = (
                "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; "
                f"Invoke-WebRequest -Uri '{url}' -OutFile '{dest_path}' -UseBasicParsing"
            )
            proc = subprocess.run([ps_bin, "-NoProfile", "-Command", cmd], **kwargs)
            if proc.returncode == 0 and os.path.isfile(dest_path) and os.path.getsize(dest_path) > 100_000:
                if progress_cb:
                    progress_cb(100)
                return

    raise RuntimeError("Güncelleme dosyası indirilemedi.")


def build_windows_swap_script(current_exe: str, new_exe: str) -> str:
    return (
        "@echo off\r\n"
        "timeout /t 2 /nobreak >nul\r\n"
        ":retry\r\n"
        f'move /y "{new_exe}" "{current_exe}" >nul 2>&1\r\n'
        "if errorlevel 1 (\r\n"
        "    timeout /t 1 /nobreak >nul\r\n"
        "    goto retry\r\n"
        ")\r\n"
        f'start "" "{current_exe}"\r\n'
        'del "%~f0"\r\n'
    )


def build_linux_swap_script(install_dir: str, staging_dir: str, exe_name: str = "elite-chess") -> str:
    return (
        "#!/bin/sh\n"
        "sleep 1.5\n"
        f'BAK="{install_dir}.bak"\n'
        'rm -rf "$BAK"\n'
        f'if mv "{install_dir}" "$BAK" && mv "{staging_dir}" "{install_dir}"; then\n'
        '    rm -rf "$BAK"\n'
        f'    rm -f "{install_dir}/_internal/libfontconfig.so"*\n'
        f'    chmod +x "{install_dir}/{exe_name}"\n'
        f'    nohup "{install_dir}/{exe_name}" >/dev/null 2>&1 &\n'
        "else\n"
        f'    [ -d "$BAK" ] && [ ! -d "{install_dir}" ] && mv "$BAK" "{install_dir}"\n'
        "fi\n"
        'rm -f "$0"\n'
    )


def apply_update(info: UpdateInfo, progress_cb=None, status_cb=None) -> tuple[bool, bool, str]:
    """Download & stage/apply the update.
    Returns (success, should_quit_app, user_message).
    """
    mode = info.install_mode

    if mode == "git_source":
        repo_dir = os.path.dirname(os.path.abspath(__file__))
        if status_cb:
            status_cb("Git deposu güncelleniyor (git pull --ff-only)...")
        proc = subprocess.run(["git", "pull", "--ff-only"], cwd=repo_dir, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "git pull başarısız.")
        if progress_cb:
            progress_cb(100)
        main_py = os.path.join(repo_dir, "main.py")
        subprocess.Popen([sys.executable, main_py], cwd=repo_dir, start_new_session=(os.name != "nt"))
        return (True, True, "Güncelleme tamamlandı, uygulama yeniden başlatılıyor...")

    if mode == "windows_exe":
        current_exe = os.path.abspath(sys.executable)
        new_exe = current_exe + ".new"
        if status_cb:
            status_cb("Yeni Windows paketi indiriliyor...")
        download_file_resilient(info.download_url, new_exe, progress_cb=progress_cb)
        if os.path.getsize(new_exe) < 5_000_000:
            os.remove(new_exe)
            raise RuntimeError("İndirilen .exe dosyası eksik veya bozuk görünüyor.")

        bat_path = os.path.join(tempfile.gettempdir(), "elitechess_update.bat")
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(build_windows_swap_script(current_exe, new_exe))

        subprocess.Popen(
            ["cmd.exe", "/c", bat_path],
            creationflags=subprocess.CREATE_NO_WINDOW,
            shell=False,
        )
        return (True, True, "Güncelleme indirildi! Uygulama kapanıp yeni sürümle yeniden başlayacak.")

    if mode == "linux_tarball":
        current_exe = os.path.abspath(sys.executable)
        install_dir = os.path.dirname(current_exe)
        exe_name = os.path.basename(current_exe)
        tar_path = os.path.join(tempfile.gettempdir(), "elitechess_update.tar.gz")
        staging_dir = install_dir + ".new"

        if status_cb:
            status_cb("Yeni Linux paketi indiriliyor...")
        download_file_resilient(info.download_url, tar_path, progress_cb=progress_cb)

        if status_cb:
            status_cb("Paket açılıyor ve doğrulanıyor...")
        if os.path.exists(staging_dir):
            shutil.rmtree(staging_dir, ignore_errors=True)
        os.makedirs(staging_dir, exist_ok=True)

        with tarfile.open(tar_path, "r:gz") as tf:
            # Safe extraction (prevent path traversal)
            for member in tf.getmembers():
                dest = os.path.realpath(os.path.join(staging_dir, member.name))
                if not dest.startswith(os.path.realpath(staging_dir) + os.sep) and dest != os.path.realpath(staging_dir):
                    raise RuntimeError("Güvenlik hatası: arşiv içinde geçersiz yol tespit edildi.")
            tf.extractall(staging_dir)
        os.remove(tar_path)

        # Unwrap single top-level directory (e.g., `elite-chess/`) if present
        entries = os.listdir(staging_dir)
        if len(entries) == 1 and os.path.isdir(os.path.join(staging_dir, entries[0])):
            inner = os.path.join(staging_dir, entries[0])
            unwrapped = install_dir + ".new_unwrapped"
            if os.path.exists(unwrapped):
                shutil.rmtree(unwrapped, ignore_errors=True)
            shutil.move(inner, unwrapped)
            shutil.rmtree(staging_dir, ignore_errors=True)
            os.rename(unwrapped, staging_dir)

        new_bin = os.path.join(staging_dir, exe_name)
        if not os.path.isfile(new_bin):
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise RuntimeError("İndirilen arşivde çalıştırılabilir elite-chess bulunamadı.")

        st = os.stat(new_bin)
        os.chmod(new_bin, st.st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

        sh_path = os.path.join(tempfile.gettempdir(), "elitechess_update.sh")
        with open(sh_path, "w", encoding="utf-8") as f:
            f.write(build_linux_swap_script(install_dir, staging_dir, exe_name=exe_name))
        os.chmod(sh_path, 0o755)

        subprocess.Popen(["/bin/sh", sh_path], start_new_session=True)
        return (True, True, "Güncelleme hazır! Uygulama kapanıp yeni sürümle yeniden başlatılıyor.")

    if mode == "linux_rpm":
        dl_dir = os.path.join(os.path.expanduser("~"), "Downloads")
        os.makedirs(dl_dir, exist_ok=True)
        rpm_path = os.path.join(dl_dir, info.asset_name or "elite-chess-latest.rpm")
        if status_cb:
            status_cb("RPM paketi indiriliyor...")
        download_file_resilient(info.download_url, rpm_path, progress_cb=progress_cb)
        return (
            True,
            False,
            f"RPM paketi indirildi:\n{rpm_path}\n\nKurmak için terminalde çalıştırın:\nsudo dnf install -y \"{rpm_path}\"",
        )

    raise RuntimeError("Bu kurulum türü için otomatik değiştirme desteklenmiyor.")


if HAS_QT:
    class UpdateCheckThread(QThread):
        result_ready = pyqtSignal(object)

        def run(self):
            info = check_for_updates()
            self.result_ready.emit(info)


    class UpdateInstallThread(QThread):
        progress = pyqtSignal(int)
        status = pyqtSignal(str)
        finished_ok = pyqtSignal(bool, str)
        failed = pyqtSignal(str)

        def __init__(self, info: UpdateInfo):
            super().__init__()
            self.info = info

        def run(self):
            try:
                ok, should_quit, msg = apply_update(
                    self.info,
                    progress_cb=self.progress.emit,
                    status_cb=self.status.emit,
                )
                self.finished_ok.emit(should_quit, msg)
            except Exception as e:
                self.failed.emit(str(e))


    class UpdateDialog(QDialog):
        """Clean Granite Monochrome update checker & 1-click self-updater dialog."""

        def __init__(self, parent=None, preloaded_info: Optional[UpdateInfo] = None):
            super().__init__(parent)
            self.setWindowTitle("Güncelleme Kontrolü — Elite Chess")
            self.setMinimumWidth(480)
            self._info: Optional[UpdateInfo] = preloaded_info
            self._check_thread = None
            self._install_thread = None
            self._init_ui()
            if preloaded_info is not None:
                self._render_info(preloaded_info)
            else:
                self._start_check()

        def _init_ui(self):
            v = QVBoxLayout(self)
            v.setSpacing(10)

            self.lbl_title = QLabel("GitHub güncellemeleri kontrol ediliyor...")
            self.lbl_title.setStyleSheet("font-size: 15px; font-weight: 700;")
            v.addWidget(self.lbl_title)

            self.lbl_versions = QLabel(f"Mevcut: v{APP_VERSION} ({get_short_commit()})")
            self.lbl_versions.setProperty("muted", True)
            v.addWidget(self.lbl_versions)

            self.txt_details = QTextEdit()
            self.txt_details.setReadOnly(True)
            self.txt_details.setFixedHeight(110)
            v.addWidget(self.txt_details)

            self.progress_bar = QProgressBar()
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setVisible(False)
            v.addWidget(self.progress_bar)

            self.lbl_status = QLabel("")
            self.lbl_status.setProperty("muted", True)
            v.addWidget(self.lbl_status)

            btn_row = QHBoxLayout()
            btn_row.setSpacing(8)
            self.btn_recheck = QPushButton("Tekrar Kontrol Et")
            self.btn_recheck.setProperty("secondary", True)
            self.btn_recheck.clicked.connect(self._start_check)
            btn_row.addWidget(self.btn_recheck)

            btn_row.addStretch()

            self.btn_close = QPushButton("Kapat")
            self.btn_close.setProperty("secondary", True)
            self.btn_close.clicked.connect(self.reject)
            btn_row.addWidget(self.btn_close)

            self.btn_install = QPushButton("İndir ve Güncelle")
            self.btn_install.setVisible(False)
            self.btn_install.clicked.connect(self._start_install)
            btn_row.addWidget(self.btn_install)
            v.addLayout(btn_row)

        def _start_check(self):
            self.btn_recheck.setEnabled(False)
            self.btn_install.setVisible(False)
            self.lbl_title.setText("GitHub kontrol ediliyor...")
            self.txt_details.setPlainText("Son sürüm ve en son commit bilgileri alınıyor...")
            self._check_thread = UpdateCheckThread()
            self._check_thread.result_ready.connect(self._render_info)
            self._check_thread.start()

        def _render_info(self, info: UpdateInfo):
            self._info = info
            self.btn_recheck.setEnabled(True)
            local_c = get_short_commit(info.local_commit)
            remote_c = get_short_commit(info.remote_commit or info.remote_main_commit)

            self.lbl_versions.setText(
                f"Mevcut: v{info.local_version} ({local_c})   →   GitHub: {info.remote_version or 'main'} ({remote_c})"
            )

            lines = [info.status_note]
            if info.commit_message:
                lines.append(f"\nSon Commit: {info.commit_message}")
            if info.asset_name and info.asset_size > 0:
                mb = info.asset_size / (1024 * 1024)
                lines.append(f"Paket: {info.asset_name} ({mb:.1f} MB)")
            self.txt_details.setPlainText("\n".join(lines))

            if info.has_update:
                self.lbl_title.setText("Yeni Güncelleme Mevcut")
                self.btn_install.setVisible(True)
                if info.can_auto_install:
                    self.btn_install.setText(
                        "Git Pull ile Güncelle" if info.install_mode == "git_source" else "İndir ve Güncelle"
                    )
                else:
                    self.btn_install.setText("GitHub Sayfasını Aç")
            else:
                self.lbl_title.setText("Elite Chess Güncel")
                self.btn_install.setVisible(False)

        def _start_install(self):
            if not self._info:
                return
            if not self._info.can_auto_install:
                if self.parent() and hasattr(self.parent(), "_open_url_in_browser"):
                    self.parent()._open_url_in_browser(self._info.release_url)
                return

            self.btn_install.setEnabled(False)
            self.btn_recheck.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self.lbl_status.setText("Güncelleme başlatılıyor...")

            self._install_thread = UpdateInstallThread(self._info)
            self._install_thread.progress.connect(self.progress_bar.setValue)
            self._install_thread.status.connect(self.lbl_status.setText)
            self._install_thread.finished_ok.connect(self._on_install_ok)
            self._install_thread.failed.connect(self._on_install_failed)
            self._install_thread.start()

        def _on_install_ok(self, should_quit: bool, msg: str):
            self.lbl_status.setText(msg)
            QMessageBox.information(self, "Güncelleme", msg)
            if should_quit:
                self.accept()
                # Force clean exit without unsaved-prompt blocking the swap
                p = self.parent()
                if p and hasattr(p, "_updating_restart"):
                    p._updating_restart = True
                QApplication.instance().quit()

        def _on_install_failed(self, err: str):
            self.btn_install.setEnabled(True)
            self.btn_recheck.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.lbl_status.setText(f"Hata: {err}")
            QMessageBox.warning(self, "Güncelleme Hatası", f"Güncelleme uygulanamadı:\n{err}")
