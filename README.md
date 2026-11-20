# Protocol VPN

Частный VPN для шести пользователей на базе AmneziaWG. Обязательные требования находятся в [CONSTITUTION.md](CONSTITUTION.md).

## Сервер

Серверная часть рассчитана на Ubuntu 24.04 LTS. Установка выполняется только после проверки внешнего интерфейса в `server/config/server.env.example`.

```bash
cd server
sudo cp config/server.env.example /tmp/protocol-vpn-server.env
sudo ./install.sh
sudo vpn-admin init
sudo vpn-admin add user1 USER1_PUBLIC_KEY
sudo vpn-admin add user2 USER2_PUBLIC_KEY
sudo vpn-admin add user3 USER3_PUBLIC_KEY
sudo vpn-admin add user4 USER4_PUBLIC_KEY
sudo vpn-admin check
sudo vpn-admin apply
```

Если сервер уже настроен вручную, `vpn-admin import` строит `peers.json` из текущего `awg0.conf`: публичные ключи, IPv4- и IPv6-адреса. Для новых peer IPv6-адрес выводится автоматически из `AWG_IPV6_NETWORK`. `vpn-admin apply` не перезаписывает конфигурацию, если сгенерированный файл отличается от рабочего; отличия показываются, а для осознанного изменения нужен флаг `--force`. Перед применением полезно выполнить `vpn-admin check` и `vpn-admin write-config --output /tmp/awg0.check.conf`.

Перед установкой нужно настроить SSH-доступ по ключам и убедиться, что отключение парольного входа не закроет доступ администратору. Для подключения по IPv6 в DNS должны быть записи `A` с адресом из `VPN_SERVER_IPV4` и `AAAA` с адресом из `VPN_SERVER_IPV6`; серверные транспорты слушают оба семейства адресов. Внешние транспорты используют настоящие HTTP/3 поверх QUIC на UDP `443` и HTTP/2 поверх TLS 1.3 на TCP `443`, с сертификатом `vvv.kawoll.pro`. VPN-поток открывается только POST-запросом на секретный путь, который сервер читает из `/etc/amnezia/protocol-vpn/transport-path`; остальные запросы получают обычную HTML-страницу. Модули расположены в `quic-transport`, systemd-конфигурации — в `server/quic-relay.service` и `server/tls-relay.service`.

`vpn-admin` принимает только публичные ключи клиентов. Закрытые ключи должны создаваться на их устройствах.

Полезные команды:

```bash
sudo vpn-admin list
sudo vpn-admin write-config
sudo vpn-admin revoke user1
```

Серверный закрытый ключ и состояние пользователей хранятся в `/etc/amnezia/protocol-vpn` с доступом только для root.

## Android

Исходный код клиента находится в `android`. Приложение создаёт закрытый ключ на устройстве и шифрует его через Android Keystore. Для добавления пользователя администратору передаётся только публичный ключ с экрана приложения, затем используется `vpn-admin add` и назначенный VPN-адрес указывается в настройках.

Поддерживаются полный туннель, список разрешённых приложений и список исключений. Сначала приложение пробует QUIC, затем TLS без снятия VPN-маршрутов между попытками. Перед подключением нужно сохранить домен, порты, секретный HTTP-путь, VPN-адрес, публичный ключ AmneziaWG и `HeaderProtectionKey` сервера.

Для сборки требуются JDK 17, Android SDK 36 и Go. Транспортные исполняемые файлы для ARM64 и эмулятора x86_64 создаются командой `./android/build-relays.sh`; затем выполняется `./gradlew assembleDebug` в каталоге `android`.

## Windows и Linux Mint

Общее desktop-приложение находится в `desktop`. Оно поддерживает профили Android, автоматический выбор QUIC/TLS, полный туннель и маршруты по доменам/IP. В Windows используется туннельная служба AmneziaWG, в Linux — `awg-quick` через `pkexec`. Требования и инструкция находятся в [desktop/README.md](desktop/README.md), автоматическая сборка обеих платформ — в `.github/workflows/desktop.yml`.
