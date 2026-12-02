# Sourced by install-linux.sh. APT verifies all package signatures.
as_root() {
    if [[ $EUID -eq 0 ]]; then "$@"; else sudo "$@"; fi
}

installed() {
    [[ $(dpkg-query -W -f='${db:Status-Status}' "$1" 2>/dev/null) == installed ]]
}

has_candidate() {
    LC_ALL=C apt-cache policy "$1" | awk '$1=="Candidate:" && $2!="(none)" {found=1} END {exit !found}'
}

add_amnezia_source() (
    . /etc/os-release
    local suite="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
    case "$suite" in
        noble|jammy) ;;
        *) printf '%s\n' 'Для этой версии Linux нет настроенного источника AmneziaWG.' >&2; return 1 ;;
    esac
    if grep -Es 'ppa\.launchpad(content)?\.net/amnezia/ppa' /etc/apt/sources.list /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources >/dev/null; then
        printf '%s\n' 'Репозиторий AmneziaWG уже указан в APT, но пакеты недоступны. Проверьте вывод APT.' >&2
        return 1
    fi
    local missing=() pkg
    for pkg in curl gnupg ca-certificates; do installed "$pkg" || missing+=("$pkg"); done
    if ((${#missing[@]})); then as_root apt-get install -y "${missing[@]}" || return; fi
    local staging fingerprint
    staging=$(mktemp -d) || return
    trap 'rm -rf -- "$staging"' EXIT
    fingerprint=75C9DD72C799870E310542E24166F2C257290828
    printf 'Подключается официальный репозиторий AmneziaWG (%s).\n' "$suite"
    curl -fsSL --max-time 30 "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$fingerprint" -o "$staging/key.asc" || return
    gpg --homedir "$staging" --batch --with-colons --show-keys "$staging/key.asc" > "$staging/metadata" || return
    if [[ $(awk -F: '$1=="pub"{primary=1;next} primary && $1=="fpr"{print $10;primary=0}' "$staging/metadata") != "$fingerprint" ]]; then
        printf '%s\n' 'Не совпал отпечаток ключа репозитория AmneziaWG.' >&2
        return 1
    fi
    printf 'deb [signed-by=/etc/apt/keyrings/kawoll-amnezia.asc] https://ppa.launchpadcontent.net/amnezia/ppa/ubuntu %s main\n' "$suite" > "$staging/source.list" || return
    as_root install -Dm644 "$staging/key.asc" /etc/apt/keyrings/kawoll-amnezia.asc || return
    as_root install -Dm644 "$staging/source.list" /etc/apt/sources.list.d/kawoll-amnezia.list
)

install_dependencies() {
    local missing=() pkg
    for pkg in amneziawg amneziawg-tools pkexec systemd-resolved libegl1 libgl1 libxkbcommon0 libxcb-cursor0 libxkbcommon-x11-0; do
        installed "$pkg" || missing+=("$pkg")
    done
    ((${#missing[@]})) || return 0
    printf 'Недостающие пакеты: %s\n' "${missing[*]}"
    as_root apt-get update || return
    if { ! installed amneziawg && ! has_candidate amneziawg; } ||
       { ! installed amneziawg-tools && ! has_candidate amneziawg-tools; }; then
        add_amnezia_source || return
        as_root apt-get update || return
    fi
    if ! installed amneziawg && ! installed amneziawg-dkms && ! installed amneziawg-modules; then
        pkg="linux-headers-$(uname -r)"
        installed "$pkg" || missing+=("$pkg")
    fi
    as_root apt-get install -y "${missing[@]}"
}
