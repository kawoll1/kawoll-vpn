#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-$HOME/.local}"
BINARY=""
UNINSTALL=0
PASSWORDLESS=1
SKIP_DEPENDENCIES=0

usage() {
    cat <<'EOF'
Установка kawollVPN в меню приложений Linux.

Использование:
  ./install-linux.sh [--prefix КАТАЛОГ] [--ask-password] [--uninstall] [ПУТЬ_К_KAWOLLVPN]

Без аргументов берётся dist/KawollVPN рядом со скриптом.
Установщик сам ставит недостающие системные пакеты через APT.
--skip-dependencies пропускает установку пакетов (для тестирования).
По умолчанию устанавливается в ~/.local; для системной установки:
  sudo PREFIX=/usr/local ./install-linux.sh

По умолчанию ставится ограниченный помощник /usr/local/libexec/kawoll-tunnel
и правило sudo, чтобы подключение и отключение не спрашивали пароль (пароль
администратора запрашивается один раз при установке). Помощник проверяет конфиг
по шаблону, поэтому право на запуск не даёт полного доступа к root.
--ask-password отключает помощника: пароль будет запрашиваться при каждом
подключении через pkexec.
EOF
}

install_sudo_helper() {
    local helper="$SCRIPT_DIR/linux/kawoll-tunnel"
    if [[ ! -f $helper ]]; then
        echo "Не найден помощник: $helper" >&2
        return 1
    fi
    local target_user="${SUDO_USER:-$USER}"
    if [[ $target_user == root ]]; then
        echo "Запустите от обычного пользователя, а не от root" >&2
        return 1
    fi
    if ! command -v sudo >/dev/null 2>&1; then
        echo "Для беспарольного подключения нужен sudo" >&2
        return 1
    fi
    sudo install -Dm755 "$helper" "$HELPER_PATH"
    local rule
    rule="$(mktemp)"
    {
        echo "# Установлено kawollVPN: запуск и остановка туннеля без пароля."
        echo "Cmnd_Alias KAWOL_TUNNEL = $HELPER_PATH up *, $HELPER_PATH down *"
        echo "$target_user ALL=(root) NOPASSWD: KAWOL_TUNNEL"
    } > "$rule"
    sudo install -Dm440 "$rule" "$SUDOERS_PATH"
    rm -f "$rule"
    if command -v visudo >/dev/null 2>&1; then
        sudo visudo -cf "$SUDOERS_PATH" || {
            sudo rm -f "$SUDOERS_PATH"
            echo "Правило sudo отклонено проверкой" >&2
            return 1
        }
    fi
    echo "Подключение без пароля включено для пользователя $target_user."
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
        --passwordless)
            PASSWORDLESS=1
            shift
            ;;
        --ask-password)
            PASSWORDLESS=0
            shift
            ;;
        --skip-dependencies)
            SKIP_DEPENDENCIES=1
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
HELPER_PATH="${KAWOLL_HELPER_PATH:-/usr/local/libexec/kawoll-tunnel}"
SUDOERS_PATH="${KAWOLL_SUDOERS_PATH:-/etc/sudoers.d/kawoll-tunnel}"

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
    if [[ -f $SUDOERS_PATH ]]; then
        sudo rm -f "$SUDOERS_PATH" "$HELPER_PATH"
    fi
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

if [[ $SKIP_DEPENDENCIES -eq 0 ]]; then
    source "$SCRIPT_DIR/linux/install-dependencies.sh"
    install_dependencies || { echo "Не удалось установить системные зависимости kawollVPN." >&2; exit 1; }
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

if [[ $PASSWORDLESS -eq 1 ]]; then
    if ! install_sudo_helper; then
        echo "Не удалось включить беспарольное подключение — при подключении будет запрашиваться пароль." >&2
    fi
else
    echo "Беспарольное подключение отключено (--ask-password): при подключении будет запрашиваться пароль."
fi

echo "Установлено:"
echo "  приложение: $BIN_PATH"
echo "  ярлык:      $DESKTOP_PATH"
echo "  иконка:     $ICON_PATH"
echo
echo "kawollVPN появится в меню приложений (раздел «Сеть» или «Интернет»)."
echo "Запускать можно без терминала."
