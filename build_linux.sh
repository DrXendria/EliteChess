#!/usr/bin/env bash
set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "=== [1/4] Sanal Ortam ve Bağımlılıklar Hazırlanıyor ==="
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
fi
source .venv/bin/activate
pip install -r requirements.txt pyinstaller

# Stamp commit SHA into build_info.py for commit-aware auto-updates, then restore on exit
BUILD_INFO_BACKUP="$(mktemp)"
cp build_info.py "$BUILD_INFO_BACKUP"
cleanup_build_info() {
    if [ -f "$BUILD_INFO_BACKUP" ]; then
        cp "$BUILD_INFO_BACKUP" build_info.py
        rm -f "$BUILD_INFO_BACKUP"
    fi
}
trap cleanup_build_info EXIT

STAMP_SHA="${BUILD_COMMIT_SHA:-$(git rev-parse HEAD 2>/dev/null || true)}"
if [ -n "$STAMP_SHA" ]; then
    python build_info.py --stamp "$STAMP_SHA"
fi

echo "=== [2/4] PyInstaller ile Linux Binary Derleniyor ==="
python -m PyInstaller \
    --noconfirm \
    --clean \
    --noconsole \
    --name "elite-chess" \
    --icon "resources/logo.png" \
    --paths . \
    --add-data "resources:resources" \
    main.py

# Remove bundled libfontconfig so the binary uses the target distro's native fontconfig & fonts
rm -f dist/elite-chess/_internal/libfontconfig.so*

echo "=== [3/4] Taşınabilir Linux Arşivi (.tar.gz) Oluşturuluyor ==="
tar -czf dist/elite-chess-linux-x86_64.tar.gz -C dist elite-chess
echo "✓ Taşınabilir arşiv oluşturuldu: dist/elite-chess-linux-x86_64.tar.gz"

echo "=== [4/4] Fedora/RHEL için .rpm Paketi Oluşturuluyor ==="
if command -v rpmbuild >/dev/null 2>&1; then
    mkdir -p build/rpmbuild/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}
    mkdir -p dist/rpm
    rm -f dist/rpm/elite-chess-*.rpm
    rpmbuild \
        --define "_topdir $PROJECT_DIR/build/rpmbuild" \
        --define "project_root $PROJECT_DIR" \
        -bb packaging/rpm/elite-chess.spec
    
    cp -f build/rpmbuild/RPMS/x86_64/elite-chess-*.rpm dist/rpm/
    echo "✓ RPM Paketi oluşturuldu: $(ls -1 dist/rpm/elite-chess-*.rpm)"
else
    echo "UYARI: 'rpmbuild' bulunamadı, .rpm paketi atlandı."
fi

echo "=== Tamamlandı! ==="
echo "Binary: dist/elite-chess/elite-chess"
echo "Tarball: dist/elite-chess-linux-x86_64.tar.gz"
if [ -d "dist/rpm" ]; then
    echo "RPM Paketi: $(ls -1 dist/rpm/elite-chess-*.rpm 2>/dev/null || true)"
fi
