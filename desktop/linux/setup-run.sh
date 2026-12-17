#!/bin/bash
set -euo pipefail
self=$(realpath -- "$0")
if [[ ! -t 0 && -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} && ${1:-} != --window ]]; then
    exec x-terminal-emulator -e /bin/bash "$self" --window
fi
work=''
changed=0
finish() {
    rc=$?
    trap - EXIT INT TERM HUP
    set +e
    keep=0
    if ((rc && changed)); then
        for i in "${!files[@]}"; do
            if [[ -f $work/old-$i ]]; then
                cp -p --remove-destination -- "$work/old-$i" "${files[i]}" || keep=1
            else
                rm -f -- "${files[i]}" || keep=1
            fi
        done
    fi
    if ((keep)); then echo "Копия старой программы: $work"; elif [[ -n $work ]]; then rm -rf -- "$work"; fi
    if ((rc)); then echo 'Установка не завершена. Проверьте сообщения выше.' >&2; fi
    if [[ ${1:-} == --window || ( -t 0 && -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ) ]]; then
        read -r -p 'Нажмите Enter для выхода…' _ || :
    fi
    exit "$rc"
}
trap 'finish "${1:-}"' EXIT
trap 'exit 130' INT TERM HUP
fail() { echo "$1" >&2; exit 1; }
(( EUID != 0 )) || fail 'Запустите установщик от обычного пользователя без sudo.'
[[ $(uname -m) == x86_64 ]] || fail 'Требуется Linux x86-64.'
[[ -n ${HOME:-} && $HOME == /* && $HOME != / ]] || fail 'Не найден домашний каталог.'
if [[ -e /sys/class/net/kawoll ]] || pgrep -u "$UID" -x KawollVPN >/dev/null; then
    fail 'Отключите VPN и полностью закройте KawollVPN перед обновлением.'
fi
unset PREFIX KAWOLL_HELPER_PATH KAWOLL_SUDOERS_PATH SUDO_USER
export USER=$(id -un)
[[ $USER =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || fail 'Имя пользователя не поддерживается.'
prefix=$HOME/.local
mkdir -p -- "$prefix"
exec 9<"$prefix"
flock -n 9 || fail 'Другая установка уже запущена.'
files=("$prefix/bin/KawollVPN" "$prefix/share/applications/kawollvpn.desktop" "$prefix/share/icons/hicolor/scalable/apps/kawollvpn.svg")
work=$(mktemp -d)
echo 'KawollVPN • Проверка архива и распаковка…'
tail -n +@LINE@ -- "$self" > "$work/package.tar.gz"
(cd "$work" && printf '%s  package.tar.gz\n' '@SHA256@' | sha256sum --check --status) || fail 'Архив повреждён. Скачайте файл заново.'
tar --no-same-owner -xzf "$work/package.tar.gz" -C "$work"
for i in "${!files[@]}"; do
    file=${files[i]}
    [[ ! -L $file ]] || fail "Вместо файла обнаружена ссылка: $file"
    if [[ -e $file ]]; then
        [[ -f $file ]] || fail "Нестандартная установка: $file"
        cp -p -- "$file" "$work/old-$i"
    fi
done
# 0.8.x uses the same XDG profile directory. Never copy keys to staging.
echo 'Профиль и настройки сохраняются. Для установки зависимостей и помощника потребуется sudo.'
sudo -v
changed=1
/bin/bash "$work/install-linux.sh" --prefix "$prefix" --passwordless "$work/KawollVPN"
cmp -s "$work/KawollVPN" "${files[0]}" || fail 'Не удалось проверить установленное приложение.'
changed=0
echo 'Готово. Откройте KawollVPN из меню приложений.'
exit 0
