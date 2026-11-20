#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
BINARY=""
UNINSTALL=0

usage() {
    cat <<'EOF'
Установка kawollVPN в меню приложений Linux.

Использование:
  ./install-linux.sh [--prefix КАТАЛОГ] [--uninstall] [ПУТЬ_К_KAWOLLVPN]

Без аргументов берётся dist/KawollVPN рядом со скриптом.
По умолчанию устанавливается в ~/.local; для системной установки:
  sudo PREFIX=/usr/local ./install-linux.sh
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --prefix)
            [[ $# -ge 2 ]] || { echo "Не указан каталог для --prefix" >&2; exit 1; }
            PREFIX="$2"
            shift 2
            ;;
        --prefix=*)
            PREFIX="${1#--prefix=}"
            shift
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            BINARY="$1"
            shift
            ;;
    esac
done

BIN_PATH="$PREFIX/bin/KawollVPN"
ICON_PATH="$PREFIX/share/icons/hicolor/scalable/apps/kawollvpn.svg"
DESKTOP_PATH="$PREFIX/share/applications/kawollvpn.desktop"

refresh_caches() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$PREFIX/share/applications" >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f -t "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true
    fi
}

if [[ $UNINSTALL -eq 1 ]]; then
    rm -f "$BIN_PATH" "$ICON_PATH" "$DESKTOP_PATH"
    refresh_caches
    echo "kawollVPN удалён из $PREFIX"
    exit 0
fi

if [[ -z $BINARY ]]; then
    if [[ -x "$SCRIPT_DIR/dist/KawollVPN" ]]; then
        BINARY="$SCRIPT_DIR/dist/KawollVPN"
    elif [[ -x "$SCRIPT_DIR/KawollVPN" ]]; then
        BINARY="$SCRIPT_DIR/KawollVPN"
    else
        BINARY="$SCRIPT_DIR/dist/KawollVPN"
    fi
fi

if [[ ! -x $BINARY ]]; then
    echo "Не найден исполняемый файл: $BINARY" >&2
    echo "Скачайте Linux-сборку или укажите путь к ней." >&2
    exit 1
fi

install -Dm755 "$BINARY" "$BIN_PATH"
install -Dm644 "$SCRIPT_DIR/kawollvpn.svg" "$ICON_PATH"
install -d -m 0755 "$PREFIX/share/applications"

desktop_exec="$BIN_PATH"
desktop_icon="$ICON_PATH"
if [[ $desktop_exec == *" "* ]]; then
    desktop_exec="\"$desktop_exec\""
fi
if [[ $desktop_icon == *" "* ]]; then
    desktop_icon="\"$desktop_icon\""
fi
desktop_exec="${desktop_exec//\\/\\\\}"
desktop_exec="${desktop_exec//&/\\&}"
desktop_icon="${desktop_icon//\\/\\\\}"
desktop_icon="${desktop_icon//&/\\&}"

sed -e "s|@EXEC@|$desktop_exec|g" -e "s|@ICON@|$desktop_icon|g" \
    "$SCRIPT_DIR/kawollvpn.desktop.in" > "$DESKTOP_PATH"
chmod 0644 "$DESKTOP_PATH"

if command -v desktop-file-validate >/dev/null 2>&1; then
    desktop-file-validate "$DESKTOP_PATH" || {
        echo "Не удалось проверить .desktop-файл" >&2
        exit 1
    }
fi

refresh_caches

echo "Установлено:"
echo "  приложение: $BIN_PATH"
echo "  ярлык:      $DESKTOP_PATH"
echo "  иконка:     $ICON_PATH"
echo
echo "kawollVPN появится в меню приложений (раздел «Сеть» или «Интернет»)."
echo "Запускать можно без терминала."
