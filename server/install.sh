#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-}"
ETC_DIR="${PREFIX}/etc/amnezia"
INSTALL_DIR="${PREFIX}/usr/local"

if [[ ${EUID} -ne 0 && -z ${PREFIX} ]]; then
    echo "Запустите установку от root или укажите PREFIX для проверки без установки." >&2
    exit 1
fi

if [[ -z ${PREFIX} ]]; then
    if [[ ! -r /etc/os-release ]]; then
        echo "Не удалось определить операционную систему." >&2
        exit 1
    fi
    . /etc/os-release
    if [[ ${ID:-} != ubuntu || ${VERSION_ID:-} != 22.04 ]]; then
        echo "Поддерживается только Ubuntu 22.04." >&2
        exit 1
    fi

    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y software-properties-common python3-launchpadlib gnupg2 \
        "linux-headers-$(uname -r)" nftables curl
    add-apt-repository -y ppa:amnezia/ppa
    apt-get update
    apt-get install -y amneziawg
fi

install -d -m 0750 "${ETC_DIR}/amneziawg" "${ETC_DIR}/protocol-vpn"
install -d -m 0755 "${PREFIX}/etc/sysctl.d" "${INSTALL_DIR}/bin" "${INSTALL_DIR}/lib/protocol-vpn"
install -m 0755 "${SCRIPT_DIR}/vpn-admin.py" "${INSTALL_DIR}/lib/protocol-vpn/vpn-admin.py"
ln -sfn "${INSTALL_DIR}/lib/protocol-vpn/vpn-admin.py" "${INSTALL_DIR}/bin/vpn-admin"
install -m 0644 "${SCRIPT_DIR}/sysctl.conf" "${PREFIX}/etc/sysctl.d/90-protocol-vpn.conf"

if [[ ! -f ${ETC_DIR}/protocol-vpn/server.env ]]; then
    install -m 0640 "${SCRIPT_DIR}/config/server.env.example" "${ETC_DIR}/protocol-vpn/server.env"
fi

install -d -m 0755 "${PREFIX}/etc/nftables.d"
python3 - "${SCRIPT_DIR}/nftables.conf.template" "${ETC_DIR}/protocol-vpn/server.env" \
    "${PREFIX}/etc/nftables.d/protocol-vpn.nft" <<'PY'
import pathlib
import sys

template = pathlib.Path(sys.argv[1]).read_text()
env = {}
for line in pathlib.Path(sys.argv[2]).read_text().splitlines():
    if line and not line.startswith("#"):
        key, value = line.split("=", 1)
        env[key] = value
for key, value in env.items():
    template = template.replace(f"@{key}@", value)
pathlib.Path(sys.argv[3]).write_text(template)
PY

NFT_MAIN="${PREFIX}/etc/nftables.conf"
INCLUDE_LINE="include \"${PREFIX}/etc/nftables.d/protocol-vpn.nft\""
touch "${NFT_MAIN}"
if ! grep -Fqx "${INCLUDE_LINE}" "${NFT_MAIN}"; then
    printf '\n%s\n' "${INCLUDE_LINE}" >> "${NFT_MAIN}"
fi

if [[ -z ${PREFIX} ]]; then
    nft -c -f /etc/nftables.conf
    sysctl --system
    systemctl enable nftables
    echo "Проверьте server.env, добавьте публичные ключи и выполните: vpn-admin apply"
else
    echo "Файлы установлены в ${PREFIX}; системные службы не изменялись."
fi
