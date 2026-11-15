# Protocol VPN

Частный VPN для четырёх пользователей на базе AmneziaWG. Обязательные требования находятся в [CONSTITUTION.md](CONSTITUTION.md).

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
sudo vpn-admin apply
```

Перед установкой нужно настроить SSH-доступ по ключам и убедиться, что отключение парольного входа не закроет доступ администратору. На основном сервере доступны внешние транспорты: QUIC на UDP `5443` и резервный TLS 1.3 на TCP `9443`. Оба используют сертификат `vpn.kawoll.pro`; резервный порт выбран потому, что TCP `443` и `8443` заняты существующими сервисами. Модули расположены в `quic-transport`, systemd-конфигурации — в `server/quic-relay.service` и `server/tls-relay.service`.

`vpn-admin` принимает только публичные ключи клиентов. Закрытые ключи должны создаваться на их устройствах.

Полезные команды:

```bash
sudo vpn-admin list
sudo vpn-admin write-config
sudo vpn-admin revoke user1
```

Серверный закрытый ключ и состояние пользователей хранятся в `/etc/amnezia/protocol-vpn` с доступом только для root.
