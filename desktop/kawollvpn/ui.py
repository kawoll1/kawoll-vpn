import sys
import threading
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from .backend import VpnBackend
from .profile import Profile
from .routes import import_amnezia_sites, parse_rules, split_mode
from .storage import ProfileStore
from . import windows_apps


class WorkerSignals(QObject):
    finished = Signal(bool, str)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("kawollVPN")
        self.resize(500, 780)
        self.store = ProfileStore()
        try:
            self.profile = self.store.load()
        except Exception as error:
            QMessageBox.critical(self, "Ошибка профиля", str(error))
            self.profile = Profile.generate()
        self.settings = self.store.load_settings()
        self.backend = VpnBackend(self.store.directory)
        self.backend.set_settings(self.settings)
        self.connected = False
        self.build_ui()
        self.load_fields()

    def build_ui(self):
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #111315; color: #f2f4f3; font-size: 14px; }
            QLineEdit, QPlainTextEdit, QComboBox { background: #1c2022; border: 1px solid #353b3e;
                border-radius: 8px; padding: 8px; selection-background-color: #277c52; }
            QPushButton { background: #252a2d; border: 0; border-radius: 10px; padding: 12px; }
            QPushButton:hover { background: #32393c; }
            QPushButton#connect { background: #2d8c5b; color: white; font-size: 18px; font-weight: 600; }
            QPushButton#connect:hover { background: #36a66b; }
            QLabel#title { font-size: 25px; font-weight: 600; }
            QLabel#status { color: #9ba7a1; padding: 8px; }
        """)
        central = QWidget()
        root = QVBoxLayout(central)
        title = QLabel("kawollVPN")
        title.setObjectName("title")
        root.addWidget(title)
        self.status = QLabel("Отключено")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.connect_button = QPushButton("Подключить")
        self.connect_button.setObjectName("connect")
        self.connect_button.clicked.connect(self.connect)
        root.addWidget(self.connect_button)
        self.disconnect_button = QPushButton("Отключить")
        self.disconnect_button.clicked.connect(self.disconnect)
        self.disconnect_button.setEnabled(False)
        root.addWidget(self.disconnect_button)

        public_row = QHBoxLayout()
        public_row.addWidget(QLabel("Ваш публичный ключ"))
        copy = QPushButton("Копировать")
        copy.clicked.connect(self.copy_public_key)
        public_row.addWidget(copy)
        root.addLayout(public_row)
        self.public_key = QLabel(self.profile.public_key())
        self.public_key.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.public_key.setWordWrap(True)
        root.addWidget(self.public_key)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QFormLayout(content)
        self.host = QLineEdit()
        self.quic_port = QLineEdit()
        self.tls_port = QLineEdit()
        self.path = QLineEdit()
        self.address = QLineEdit()
        self.server_key = QLineEdit()
        self.header_key = QLineEdit()
        for label, field in [
            ("Домен VPN-сервера", self.host), ("Порт QUIC", self.quic_port),
            ("Порт TLS", self.tls_port), ("Секретный HTTP-путь", self.path),
            ("VPN-адрес, например 10.77.0.2/32", self.address),
            ("Публичный ключ сервера", self.server_key),
            ("HeaderProtectionKey", self.header_key),
        ]:
            form.addRow(label, field)
        self.transport = QComboBox()
        self.transport.addItem("Автоматически: QUIC, затем TLS", "auto")
        self.transport.addItem("QUIC", "quic")
        self.transport.addItem("TLS", "tls")
        form.addRow("Транспорт", self.transport)
        self.split_mode = QComboBox()
        self.split_mode.setPlaceholderText("Выберите режим")
        self.split_mode.addItem("Весь трафик через VPN", "all")
        self.split_mode.addItem("Только список через VPN", "include")
        self.split_mode.addItem("Список напрямую, остальное через VPN", "bypass")
        form.addRow("Раздельное туннелирование по сайтам", self.split_mode)
        self.rules = QPlainTextEdit()
        self.rules.setPlaceholderText("Домены, IP и подсети: по строкам или через запятую")
        self.rules.setMaximumHeight(90)
        self.split_mode.currentIndexChanged.connect(self.update_rules_enabled)
        form.addRow("Список доменов и IP", self.rules)
        site_import = QHBoxLayout()
        for label, append in (("Добавить из JSON Amnezia", True), ("Заменить из JSON Amnezia", False)):
            button = QPushButton(label)
            button.clicked.connect(lambda checked=False, merge=append: self.import_site_list(merge))
            site_import.addWidget(button)
        form.addRow(site_import)
        hint = QLabel("Изменения вступают в силу при следующем подключении. "
                      "Для доменов используются IP из DNS на момент подключения.")
        hint.setWordWrap(True)
        form.addRow(hint)
        self.excluded_apps = None
        if windows_apps.lab_enabled():
            self.excluded_apps = QPlainTextEdit()
            self.excluded_apps.setPlaceholderText("Полные пути .exe, по одному на строку")
            self.excluded_apps.setMaximumHeight(90)
            form.addRow("Приложения напрямую (эксперимент)", self.excluded_apps)
            add_apps = QPushButton("Выбрать приложения .exe")
            add_apps.clicked.connect(self.choose_excluded_apps)
            form.addRow(add_apps)
        scroll.setWidget(content)
        root.addWidget(scroll)

        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        save.clicked.connect(self.save)
        import_button = QPushButton("Импорт")
        import_button.clicked.connect(self.import_profile)
        export = QPushButton("Экспорт")
        export.clicked.connect(self.export_profile)
        for button in (save, import_button, export):
            buttons.addWidget(button)
        root.addLayout(buttons)
        self.setCentralWidget(central)

    def load_fields(self):
        self.host.setText(self.profile.server_host)
        self.quic_port.setText(self.profile.quic_port)
        self.tls_port.setText(self.profile.tls_port)
        self.path.setText(self.profile.transport_path)
        self.address.setText(self.profile.address)
        self.server_key.setText(self.profile.server_key)
        self.header_key.setText(self.profile.header_key)
        index = self.transport.findData(self.settings["transport"])
        self.transport.setCurrentIndex(max(0, index))
        mode = split_mode(self.settings)
        self.split_mode.setCurrentIndex(self.split_mode.findData(mode) if isinstance(mode, str) else -1)
        rules = self.settings["rules"]
        self.rules.setPlainText(rules if isinstance(rules, str) else "")
        if self.excluded_apps is not None:
            paths = self.settings.get("excluded_apps", [])
            if isinstance(paths, list) and all(isinstance(path, str) for path in paths):
                self.excluded_apps.setPlainText("\n".join(paths))
            else:
                self.excluded_apps.setPlainText("Неверный список — укажите пути заново")
        self.update_rules_enabled()

    def choose_excluded_apps(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Приложения, которые идут напрямую", "", "Приложения (*.exe)")
        if paths and self.excluded_apps is not None:
            self.excluded_apps.appendPlainText("\n".join(paths))

    def update_rules_enabled(self):
        self.rules.setEnabled(self.split_mode.currentData() in ("include", "bypass"))

    def import_site_list(self, merge):
        name, _ = QFileDialog.getOpenFileName(self, "Список сайтов AmneziaVPN", "", "JSON (*.json)")
        if not name:
            return
        existing = self.rules.toPlainText()
        if not merge and existing.strip():
            answer = QMessageBox.question(self, "Заменить список?", "Текущий список сайтов будет заменён.")
            if answer != QMessageBox.StandardButton.Yes:
                return
        try:
            with open(name, "rb") as source:
                data = source.read(1024 * 1024 + 1)
            if len(data) > 1024 * 1024:
                raise ValueError("Файл списка сайтов слишком большой")
            rules = import_amnezia_sites(data.decode("utf-8-sig"), existing if merge else "")
        except (OSError, ValueError, RecursionError) as error:
            QMessageBox.warning(self, "Ошибка импорта списка сайтов", str(error))
            return
        self.rules.setPlainText(rules)
        self.status.setText("Список загружен. Выберите режим и сохраните настройки.")

    def save(self):
        candidate = Profile(
            private_key=self.profile.private_key,
            server_host=self.host.text().strip(), quic_port=self.quic_port.text().strip(),
            tls_port=self.tls_port.text().strip(), transport_path=self.path.text().strip(),
            address=self.address.text().strip(), server_key=self.server_key.text().strip(),
            header_key=self.header_key.text().strip(),
        )
        try:
            settings = {"transport": self.transport.currentData(), "rules": self.rules.toPlainText().strip(),
                        "split_mode": self.split_mode.currentData()}
            if self.excluded_apps is not None:
                settings["excluded_apps"] = windows_apps.normalize_apps(
                    [line for line in self.excluded_apps.toPlainText().splitlines() if line.strip()])
            elif "excluded_apps" in self.settings:
                settings["excluded_apps"] = self.settings["excluded_apps"]
            parse_rules(settings["split_mode"], settings["rules"])
            self.store.save(candidate)
            self.store.save_settings(**settings)
            self.settings = settings
            self.backend.set_settings(settings)
            self.profile = candidate
            self.status.setText("Конфигурация сохранена")
        except Exception as error:
            QMessageBox.warning(self, "Проверьте конфигурацию", str(error))
            return False
        return True

    def connect(self):
        if not self.save():
            return
        self.set_busy(True, "Подключаюсь…")
        signals = WorkerSignals()
        signals.finished.connect(self.connect_finished)
        profile = self.profile
        settings = self.settings.copy()

        def work():
            kinds = ("quic", "tls") if settings["transport"] == "auto" else (settings["transport"],)
            errors = []
            for kind in kinds:
                try:
                    self.backend.connect(profile, kind)
                    signals.finished.emit(True, f"Подключено через {kind.upper()}")
                    return
                except Exception as error:
                    errors.append(str(error))
            signals.finished.emit(False, "\n".join(errors))

        threading.Thread(target=work, daemon=True).start()

    def connect_finished(self, success, message):
        self.connected = success
        self.status.setText(message)
        self.set_busy(False)

    def disconnect(self):
        try:
            self.backend.disconnect()
            self.connected = False
            self.status.setText("Отключено")
        except Exception as error:
            self.status.setText(f"Ошибка отключения: {error}")
        self.set_busy(False)

    def set_busy(self, busy, text=None):
        self.connect_button.setEnabled(not busy and not self.connected)
        self.disconnect_button.setEnabled(not busy and self.connected)
        if text:
            self.status.setText(text)

    def copy_public_key(self):
        QApplication.clipboard().setText(self.profile.public_key())
        self.status.setText("Публичный ключ скопирован")

    def import_profile(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Импорт профиля", str(Path.home()), "Kawoll VPN (*.json)")
        if not filename:
            return
        try:
            profile = Profile.import_json(Path(filename).read_text(encoding="utf-8"), self.profile.private_key)
            self.store.save(profile)
            self.profile = profile
            self.load_fields()
            self.public_key.setText(self.profile.public_key())
            self.status.setText("Профиль импортирован")
        except Exception as error:
            QMessageBox.warning(self, "Ошибка импорта", str(error))

    def export_profile(self):
        answer = QMessageBox.warning(
            self, "Экспорт профиля", "Закрытый ключ не экспортируется. Не публикуйте параметры подключения.",
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if answer != QMessageBox.Ok:
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Экспорт профиля", str(Path.home() / "kawoll-profile.json"), "Kawoll VPN (*.json)")
        if filename:
            try:
                self.store.export(self.profile, filename)
            except (OSError, ValueError, RuntimeError) as error:
                QMessageBox.warning(self, "Ошибка экспорта", str(error))
                return
            self.status.setText("Профиль экспортирован")

    def closeEvent(self, event):
        if self.connected:
            self.backend.disconnect()
        event.accept()


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / name


def run():
    app = QApplication([arg for arg in sys.argv if arg != "--app-split-lab"])
    app.setApplicationName("kawollVPN")
    app.setDesktopFileName("kawollvpn")
    icon_path = resource_path("kawollvpn.svg")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    return app.exec()
