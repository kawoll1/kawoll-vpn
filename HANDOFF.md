# Полный handoff проекта kawollVPN

## 1. Суть проекта

Частный VPN на базе **AmneziaWG** с собственным приложением и дополнительным транспортным слоем обфускации.

Сейчас проект рассчитан на **6 пользователей/устройств**. Каждое устройство получает отдельный peer и отдельную пару ключей.

Поддерживаются:

- Android;
- Windows;
- Linux Mint;
- IPv4 и IPv6;
- QUIC и TLS-транспорты;
- полный и выборочный туннель.

Основные требования находятся в `CONSTITUTION.md`. Её нужно соблюдать при всех дальнейших изменениях. Нельзя обещать полную незаметность или гарантированный обход любых блокировок.

## 2. Рабочее окружение

Локальный проект:

```text
/home/kawoll/Downloads/protocol
```

GitHub:

```text
https://github.com/kawoll1/kawoll-vpn
```

Ветка:

```text
master
```

Актуальную вершину смотрите командой `git log -1`: handoff обновляется отдельным коммитом, поэтому его собственный хеш здесь не фиксируется.

GitHub CLI:

```bash
build/github-cli/bin/gh
```

Пользователь просил сохранять версии в Git и публиковать их на GitHub для возможности отката.

## 3. Текущий сервер

Актуальный VPS:

```text
178.236.248.232
```

Ubuntu 24.04, Amsterdam. Провайдер ранее менялся; старые IP из переписки больше использовать не нужно.

SSH-доступ работает:

```bash
ssh -o BatchMode=yes root@178.236.248.232
```

Домен:

```text
vvv.kawoll.pro
```

DNS у REG.ru:

```text
A     vvv.kawoll.pro → 178.236.248.232
AAAA  vvv.kawoll.pro → 2a0b:4140:8bbf::2
```

Публичный IPv6 VPS:

```text
2a0b:4140:8bbf::2/48
```

Внешние порты:

- QUIC/HTTP3: UDP `443`;
- TLS/HTTP2: TCP `443`.

Внутренний AmneziaWG:

```text
интерфейс: awg0
порт: 51821
IPv4: 10.77.0.1/24
IPv6: fd00:77::1/64
MTU: 1280
```

Службы:

```bash
systemctl status awg-quick@awg0 quic-relay tls-relay
```

Все три службы после последних изменений были `active`.

Серверные исходники на VPS:

```text
/opt/kawoll
```

Транспортные исполняемые файлы:

```text
/usr/local/bin/quic-relay-server
/usr/local/bin/tls-relay-server
```

Параметры личных профилей, включая HTTP-путь, публичный ключ сервера и `HeaderProtectionKey`, уже отправлялись пользователю в issue #24–#26 и в последнем ответе для Linux. Не дублировать их публично без необходимости.

## 4. Пользователи

На сервере сейчас семь peer:

| Устройство | IPv4 | IPv6 |
|---|---|---|
| Первый Android | `10.77.0.2/32` | `fd00:77::10:77:0:2/128` |
| Второй Android | `10.77.0.3/32` | `fd00:77::10:77:0:3/128` |
| Третий Android | `10.77.0.4/32` | `fd00:77::10:77:0:4/128` |
| Четвёртый Android | `10.77.0.5/32` | `fd00:77::10:77:0:5/128` |
| Пятый пользователь | `10.77.0.6/32` | `fd00:77::10:77:0:6/128` |
| Linux Mint ПК | `10.77.0.7/32` | `fd00:77::10:77:0:7/128` |
| `user7` | `10.77.0.8/32` | `fd00:77::10:77:0:8/128` |

Публичные ключи находятся в issue #24, #25, #26 и в сообщении пользователя для Linux. Закрытые ключи никогда не должны покидать устройства.

### Важно для управления сервером

Изначально peer добавлялись напрямую через `awg set` и вручную сохранялись в:

```text
/etc/amnezia/amneziawg/awg0.conf
```

20.11.2026 состояние `vpn-admin` синхронизировано с рабочим конфигом:

- создан `/etc/amnezia/protocol-vpn/server.env` с фактическими параметрами (`awg0`, порт `51821`, `10.77.0.1/24`, `fd00:77::1/64`, MTU `1280`, WAN `enp0s3`, `AWG_MAX_PEERS=11`);
- `vpn-admin import` построил `peers.json` из `awg0.conf`: изначально шесть peer, IPv4 и IPv6, имена `peer-2`, `peer-3`, `user3`, `user4`, `user5`, `user6-linux`; позже добавлен `user7` (`10.77.0.8`);
- `vpn-admin check` проходит без расхождений, то есть генератор воспроизводит рабочий конфиг.

Генератор исправлен: `S3 = 0`, `S4 = 0`, `ContentPaddingAddition = 0`, `RandomTrailers = off`, IPv6-адреса peer сохраняются, `HeaderProtectionKey` серверу не добавляется (в рабочем конфиге его нет).

`vpn-admin apply` теперь отказывается перезаписывать конфиг, если сгенерированный файл отличается от текущего, и показывает отличия. Осознанное изменение требует `--force`. Резервная копия рабочего конфига лежит в `/root/awg0.conf.bak-*`; `apply` после синхронизации не запускался, потому что расхождений нет.

## 5. Транспорт

Код находится в:

```text
quic-transport/
```

Схема:

```text
Приложение
  → AmneziaWG
  → локальный UDP 127.0.0.1:51820
  → QUIC или TLS relay
  → VPS :443
  → локальный AmneziaWG 127.0.0.1:51821
  → NAT и интернет
```

Сервер ограничивает одновременные сессии. Текущий лимит — **11** (запас на переподключения при шести устройствах) в:

- `quic-transport/cmd/quic-relay-server/main.go`;
- `quic-transport/cmd/tls-relay-server/main.go`.

После изменения этих файлов на VPS выполнялись сборка и перезапуск:

```bash
/usr/local/go/bin/go -C /opt/kawoll/quic-transport test ./...
/usr/local/go/bin/go -C /opt/kawoll/quic-transport build -trimpath \
  -o /usr/local/bin/quic-relay-server ./cmd/quic-relay-server
/usr/local/go/bin/go -C /opt/kawoll/quic-transport build -trimpath \
  -o /usr/local/bin/tls-relay-server ./cmd/tls-relay-server
systemctl restart quic-relay tls-relay
```

Перезапуск кратковременно разрывает пользовательские подключения.

20.11.2026 лимит 11 выкачен на VPS: оба бинарника пересобраны, службы перезапущены, handshake'и пользователей восстановились. Резервные копии предыдущих бинарников лежат в `/usr/local/bin/*.bak-*`.

21–22.11.2026 найдена и устранена причина «QUIC не запускается»: в локальную сборку приложения попадал старый `quic-relay-client` без флага `-path`, поэтому авто-режим всегда падал в TLS. Свежие модули собираются командой из `desktop/README.md`, а CI теперь проверяет наличие `-path` у обоих транспортов.

Тогда же увеличены UDP-буферы relay до 4 MiB (`relay/udp.go`): на сервере было 1.58 млн `Udp RcvbufErrors` из-за стандартных 208 KiB на локальном сокете к AmneziaWG, что давало короткие провалы под нагрузкой. Серверные бинарники пересобраны и выкачены, службы перезапущены.

Для Linux добавлен `desktop/linux/kawoll-tunnel` — root-помощник, который проверяет конфиг по шаблону и позволяет подключаться без пароля (`./install-linux.sh --passwordless`). Правило sudo без проверки конфига давало бы полный root, потому что файл конфига принадлежит пользователю.

## 6. Android

Актуальная версия:

```text
0.7.3
versionCode 26
```

APK:

```text
https://github.com/kawoll1/kawoll-vpn/releases/download/v0.7.3/KawollVPN-0.7.3-debug.apk
```

Код:

```text
android/app/src/main/java/pro/kawoll/vpn/
```

Реализовано:

- создание и защищённое хранение ключей через Android Keystore;
- импорт/экспорт JSON-профиля формата 1;
- автоматический QUIC → TLS;
- полный туннель и выбор приложений;
- уведомление со скоростью;
- переподключение после смены сети и зависания;
- тёмный интерфейс, визуально приближенный к AmneziaVPN;
- нижняя панель конфигурации, свайпы;
- IPv4 и IPv6.

### Исправления стабильности

Версия 0.7.2:

- полное отсутствие входящих пакетов проверяется около 10 секунд;
- устойчиво низкий входящий ответ при исходящей нагрузке также проверяется около 10 секунд;
- обычный простой не вызывает переподключение.

Версия 0.7.3 исправила критическую IPv6-ошибку:

```java
address.replaceAll(".*/", "")
```

ошибочно оставляло `32` из `/32`, поэтому клиент получал `fd00:77::32`.

Исправлено на:

```java
address.split("/")[0]
```

После обновления пользователь подтвердил `test-ipv6.com`: **10/10**, внешний IPv6 VPS определялся правильно.

### Стандартная сборка Android

```bash
JAVA_HOME="$PWD/build/android-tools/jdk" \
ANDROID_HOME="$PWD/build/android-tools/sdk" \
PATH="$PWD/build/android-tools/jdk/bin:$PATH" \
android/gradlew -p android lintDebug assembleDebug
```

Проверка подписи:

```bash
PATH="$PWD/build/android-tools/jdk/bin:$PATH" \
build/android-tools/sdk/build-tools/35.0.0/apksigner verify APK
```

## 7. Windows и Linux Mint

Desktop-приложение создано в:

```text
desktop/
```

Общий Python/PySide6-код:

- `desktop/kawollvpn/ui.py` — интерфейс;
- `desktop/kawollvpn/profile.py` — профиль, X25519 и проверка ключей;
- `desktop/kawollvpn/storage.py` — хранение;
- `desktop/kawollvpn/backend.py` — relay, маршруты и запуск AmneziaWG;
- `desktop/main.py` — точка входа PyInstaller;
- `desktop/kawollvpn.spec` — сборка;
- `desktop/README.md` — инструкция.

Возможности:

- тот же JSON-профиль, что на Android;
- генерация отдельного ключа;
- автоматический QUIC → TLS;
- полный туннель или маршруты по доменам/IP/подсетям;
- IPv4/IPv6;
- экспорт JSON и обычного `.conf` AmneziaWG с предупреждением о закрытом ключе;
- Windows DPAPI;
- Linux-файл профиля с правами `0600`, каталог `0700`;
- запуск Linux-клиента из меню приложений без терминала (`.desktop`, иконка, `Terminal=false`);
- на Linux `HeaderProtectionKey` не записывается в конфиг: установленный модуль AmneziaWG отвергает его при `awg setconf` с ошибкой `Invalid argument`; серверная конфигурация его тоже не использует;
- на Linux маршрут к IP сервера (`/32`) остаётся через физический шлюз (`PreUp`/`PreDown` в конфиге). Иначе после поднятия туннеля relay-клиент уходит в собственный туннель: handshake проходит, а данные — нет.

Windows использует официальную туннельную службу AmneziaWG:

```text
amneziawg.exe /installtunnelservice
amneziawg.exe /uninstalltunnelservice
```

Приложение собирается с запросом прав администратора.

Linux использует:

```text
awg-quick через pkexec
resolvectl/systemd-resolved для DNS
```

`openresolv` специально удалён из зависимостей: на Mint его установка завершалась ошибкой.

### Раздельное туннелирование по приложениям

21.11.2026 конституция изменена: выбор приложений на Windows и Linux разрешён,
Windows приоритетен. Режим «только выбранные приложения» на Windows требует
подписанного драйвера WFP или VPN в пользовательском режиме с подписанным
перехватчиком; без этого Windows маршрутизирует по адресу, а не по процессу.
Анализ вариантов и план — в `desktop/SPLIT-TUNNEL.md`.

Сейчас в приложении есть экспорт `.conf` AmneziaWG с прямым подключением к
`vvv.kawoll.pro:51821`. Он нужен для клиентов, которые уже умеют режим «только
выбранные приложения»; QUIC/TLS-транспорт при этом не используется. Само
приложение пока не включает режим по приложениям: нужен тестовый стенд Windows и
подписанный компонент.

### Актуальные пакеты

Windows:

```text
0.8.4
https://github.com/kawoll1/kawoll-vpn/releases/download/v0.8.4/KawollVPN-0.8.4-Windows.exe
```

Linux (приложение + установка в меню):

```text
0.8.4
https://github.com/kawoll1/kawoll-vpn/releases/download/v0.8.4/KawollVPN-0.8.4-Linux.tar.gz
```

Linux-бинарник отдельно:

```text
https://github.com/kawoll1/kawoll-vpn/releases/download/v0.8.4/KawollVPN-0.8.4-Linux
```

Контрольные суммы: `SHA256SUMS` в том же релизе.

Установка Linux:

```bash
tar -xzf KawollVPN-0.8.4-Linux.tar.gz
./install-linux.sh
```

Скрипт `desktop/install-linux.sh` ставит приложение в `~/.local/bin/KawollVPN`, иконку и ярлык `.desktop` с `Terminal=false`; запуск — из меню приложений. Системно: `sudo PREFIX=/usr/local ./install-linux.sh`. Удаление: `./install-linux.sh --uninstall`.

Запуск Linux:

```bash
chmod +x KawollVPN-0.8.4-Linux
./KawollVPN-0.8.4-Linux
```

Установка зависимостей Mint:

```bash
sudo apt update
sudo apt install software-properties-common
sudo add-apt-repository ppa:amnezia/ppa
sudo apt update
sudo apt install amneziawg amneziawg-tools policykit-1
```

Сборка из исходников обычному пользователю не нужна. Для неё используется venv, не системный `pip`.

### CI

Workflow:

```text
.github/workflows/desktop.yml
```

Собирает Windows и Linux, выполняет Go-тесты, проверки профиля/маршрутов/UI и PyInstaller.

Для Linux CI потребовалось:

```bash
sudo apt-get install -y libegl1 libxkbcommon0
```

Обе CI-сборки проходили. Собранные Windows `.exe` и Linux-бинарник скачивались; Linux-пакеты реально запускались в offscreen-режиме.

**Реальное VPN-подключение desktop-клиента пока не подтверждено.** Для Linux выделен peer `10.77.0.7/32`; следующий важный шаг — получить результат подключения от пользователя.

## 8. Git и релизы

Последовательность последних коммитов:

```text
36f38ae server: sync vpn-admin with running config and guard apply
5418f11 relay: raise simultaneous session limit to 11
acbc8d2 docs: add project handoff
9d96a6a android: reduce stalled connection timeout
878c878 server: document public IPv6 connectivity
fcd1d58 server: allow five simultaneous users
fd6b04e android: derive correct client IPv6 address
701ba67 desktop: add Windows and Linux VPN client
3fb4635 ci: install Qt runtime for Linux builds
dd40bc9 desktop: use systemd-resolved on Linux
111d5b2 server: allow sixth user for Linux desktop
```

Релизы:

- `v0.7.2` — таймауты Android 10 секунд;
- `v0.7.3` — исправление IPv6 Android;
- `v0.8.0` — первые Windows/Linux-клиенты;
- `v0.8.1` — DNS через `resolvectl` на Linux;
- `v0.8.2` — установка Linux-клиента в меню приложений, запуск без терминала; проверка запуска Windows-приложения в CI;
- `v0.8.3` — исправлено Linux-подключение: `HeaderProtectionKey` не записывается, иначе `awg setconf` возвращает `Invalid argument`;
- `v0.8.4` — экспорт `.conf` AmneziaWG для клиентов с раздельным туннелированием по приложениям.

Перед завершением изменений проверять:

```bash
git diff --check
git status --short
```

Не коммитить APK, бинарники, venv, каталоги `build/` и `dist/` без необходимости. APK и desktop-пакеты публикуются как release assets.

## 9. Issue и автоматизация

Актуальные issue:

- #23 — скорость и переподключение Android;
- #24–#26 — новые пользователи;
- #27 — диагностика IPv6;
- #28 — успешный IPv6-тест 0.7.3.

Пользователь привык отправлять скриншоты и запросы в GitHub Issues и просил отвечать там.

Ранее существовал локальный cron каждые 7 минут:

```text
01M7KXHBT3K1S3VMWA5S7Q8AWM
```

Он **удалён по просьбе пользователя**. Не создавать его заново без просьбы.

Резервный workflow остаётся:

```text
.github/workflows/issue-monitor.yml
```

Для скачивания изображений из приватных issue обычный `curl` возвращал 404. Рабочий способ:

```bash
curl --fail --location \
  -H "Authorization: Bearer $(build/github-cli/bin/gh auth token)" \
  'URL_ИЗОБРАЖЕНИЯ' \
  --output build/issue-image.jpg
```

Токен не выводить и не записывать в файлы.

## 10. Что сейчас важно проверить

1. Пользователь устанавливает зависимости AmneziaWG на Linux Mint.
2. Запускает `KawollVPN-0.8.4-Linux`.
3. Вводит параметры сервера и адрес `10.77.0.7/32`.
4. Нажимает «Сохранить» и «Подключить».
5. Нужно проверить:
   - появляется ли запрос `pkexec`;
   - запускается ли `awg-quick`;
   - применяется ли DNS через `resolvectl`;
   - проходит ли handshake;
   - работают ли IPv4 и IPv6;
   - восстанавливаются ли маршруты и DNS после отключения.

Если возникает ошибка, сначала получить её точный текст, затем проверить серверные handshake/counters. Не считать desktop-подключение полностью готовым только по успешной сборке и запуску интерфейса.

Управление сервером через `vpn-admin` синхронизировано с рабочим конфигом 20.11.2026; `vpn-admin check` проходит. Перед любым `apply` всё равно сначала запускать `check` и помнить про защиту от перезаписи.
