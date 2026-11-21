# kawollVPN для Windows и Linux Mint

Приложение использует тот же JSON-профиль формата 1, что и Android. Закрытый ключ создаётся на устройстве. В Windows профиль защищается DPAPI, в Linux файл доступен только текущему пользователю.

## Требования

- Windows 10/11: установленный [AmneziaWG для Windows](https://github.com/amnezia-vpn/amneziawg-windows-client/releases). Приложение запрашивает права администратора для управления туннельной службой.
- Linux Mint: пакеты `amneziawg`, `amneziawg-tools` и `policykit-1`; DNS настраивается через уже установленный `systemd-resolved` (`resolvectl`), поэтому `openresolv` не требуется.

```bash
sudo apt install policykit-1
```

Если AmneziaWG отсутствует в репозитории, установите его из официального PPA `ppa:amnezia/ppa`, затем установите `amneziawg` и `amneziawg-tools`.

## Подключение

1. Скопируйте публичный ключ из приложения и передайте администратору. Для каждого компьютера нужен отдельный peer.
2. Заполните параметры сервера или импортируйте личный JSON-профиль.
3. Оставьте список маршрутов пустым для полного туннеля либо укажите домены, IP и подсети по одному на строку.
4. Сохраните конфигурацию и нажмите «Подключить».

В автоматическом режиме приложение пробует QUIC, затем TLS. Маршруты для доменов определяются заново при каждом подключении; CDN может использовать дополнительные домены и менять адреса. DNS-серверы туннеля добавляются в маршруты и при выборочном режиме.

На Linux `HeaderProtectionKey` можно оставить заполненным, но в конфиг он не записывается: установленный модуль AmneziaWG отвергает этот параметр при `awg setconf` с ошибкой `Invalid argument`. Серверная конфигурация его также не использует.

Экспортированный JSON содержит закрытый ключ: не публикуйте его в issue и не передавайте другим людям.

## Сборка

Для обычного использования сборка не нужна: скачайте готовый файл из релиза. Эти команды предназначены только для разработки из клонированного репозитория. GitHub Actions собирает исполняемые файлы и транспортные модули для Windows и Linux. Локально требуется Go и Python 3.12:

```bash
cd desktop
python3 -m venv .venv
.venv/bin/pip install -r requirements-build.txt
mkdir -p bin
go -C ../quic-transport build -trimpath -o bin/quic-relay-client ./cmd/quic-relay-client
go -C ../quic-transport build -trimpath -o bin/tls-relay-client ./cmd/tls-relay-client
.venv/bin/pyinstaller --clean --noconfirm kawollvpn.spec
```

Результат: `dist/KawollVPN` (`KawollVPN.exe` в Windows).

## Linux: запуск как отдельное приложение

Скопируйте исполняемый файл и файлы установки из релиза (`KawollVPN-linux.tar.gz`) в один каталог, затем выполните:

```bash
tar -xzf KawollVPN-linux.tar.gz
./install-linux.sh
```

Скрипт установит приложение в `~/.local/bin/KawollVPN`, иконку и ярлык `.desktop` с `Terminal=false`. После этого kawollVPN запускается из меню приложений как обычная программа, без окна терминала. Системная установка:

```bash
sudo PREFIX=/usr/local ./install-linux.sh
```

Удаление:

```bash
./install-linux.sh --uninstall
```

Если сборка лежит в другом месте, путь к ней можно передать аргументом: `./install-linux.sh /путь/к/KawollVPN`.
