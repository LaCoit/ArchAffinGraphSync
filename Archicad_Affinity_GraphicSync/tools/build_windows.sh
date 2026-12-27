#!/bin/bash
# Monta o pacote para Windows, com Python, janela e bibliotecas incluídos: não há nada para instalar.
#   tools/build_windows.sh PASTA_DE_TRABALHO [GraphicSync.apx]
# Precisa de curl, unzip, 7z, zip, wine (só para abrir o .msi oficial do Tk) e pip.
set -euo pipefail
PYTHON=3.13.17
SHORT=313
HERE=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mkdir -p "$1" && cd "$1" && pwd)
VERSION=$(sed -n 's/^version = "\(.*\)"/\1/p' "$HERE/engine/pyproject.toml")
NAME=GraphicSync-$VERSION-Windows
OUT=$WORK/$NAME
CACHE=$WORK/cache
SITE=https://www.python.org/ftp/python/$PYTHON
mkdir -p "$CACHE"
rm -rf "$OUT"
[ -f "$CACHE/python.zip" ] || curl -sfL -o "$CACHE/python.zip" "$SITE/python-$PYTHON-embed-amd64.zip"
[ -f "$CACHE/tcltk.msi" ] || curl -sfL -o "$CACHE/tcltk.msi" "$SITE/amd64/tcltk.msi"
[ -d "$CACHE/wheels" ] || python3 -m pip download -q --only-binary=:all: --platform win_amd64 --python-version ${SHORT:0:1}.${SHORT:1} \
    --implementation cp --abi cp$SHORT --abi abi3 --abi none -d "$CACHE/wheels" 'pypdfium2>=5.0,<6' 'pikepdf>=9.4,<11'
if [ ! -d "$CACHE/tk" ]; then
    export WINEPREFIX=${WINEPREFIX:-$WORK/wine} WINEDEBUG=-all
    wine msiexec /a "$(winepath -w "$CACHE/tcltk.msi")" /qn TARGETDIR="$(winepath -w "$CACHE/tk")" >/dev/null 2>&1
    wineserver -w
fi

PY=$OUT/motor/python
mkdir -p "$PY/tcl"
unzip -q "$CACHE/python.zip" -d "$PY"
for wheel in "$CACHE"/wheels/*.whl; do unzip -qo "$wheel" -d "$PY/site-packages"; done
rm -f "$PY"/site-packages/PIL/_avif*.pyd   # 8 MB para um formato que não se usa
cp -r "$CACHE/tk/Lib/tkinter" "$PY/site-packages/"
cp "$CACHE"/tk/DLLs/{_tkinter.pyd,tcl86t.dll,tk86t.dll,zlib1.dll} "$PY/"
cp -r "$CACHE"/tk/tcl/{tcl8.6,tk8.6} "$PY/tcl/"
rm -rf "$PY"/tcl/tcl8.6/tzdata "$PY"/tcl/tk8.6/demos
printf 'python%s.zip\r\n.\r\nsite-packages\r\n..\r\n' $SHORT > "$PY/python$SHORT._pth"
cp -r "$HERE/engine/graphicsync" "$OUT/motor/"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
cp "$HERE/affinity/GraphicSync.afscript" "$OUT/"
cp "$HERE/tools/windows/"* "$OUT/"
sed -i 's/\r*$/\r/' "$OUT"/*.bat
[ $# -lt 2 ] || install -Dm644 "$2" "$OUT/AddOn-Archicad30/GraphicSync.apx"
echo "$OUT"
