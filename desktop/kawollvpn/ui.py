import json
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
from .storage import ProfileStore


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
        self.rules = QPlainTextEdit()
        self.rules.setPlaceholderText("Пусто — весь трафик. Или по одному домену/IP/подсети на строку")
        self.rules.setMaximumHeight(90)
        form.addRow("Раздельное туннелирование", self.rules)
        scroll.setWidget(content)
        root.addWidget(scroll)

        buttons = QHBoxLayout()
        save = QPushButton("Сохранить")
        save.clicked.connect(self.save)
        import_button = QPushButton("Импорт")
        import_button.clicked.connect(self.import_profile)
        export = QPushButton("Экспорт")
        export.clicked.connect(self.export_profile)
        native = QPushButton("Экспорт .conf")
        native.clicked.connect(self.export_native)
        for button in (save, import_button, export, native):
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
        self.rules.setPlainText(self.settings["rules"])

    def save(self):
        candidate = Profile(
            private_key=self.profile.private_key,
            server_host=self.host.text().strip(), quic_port=self.quic_port.text().strip(),
            tls_port=self.tls_port.text().strip(), transport_path=self.path.text().strip(),
            address=self.address.text().strip(), server_key=self.server_key.text().strip(),
            header_key=self.header_key.text().strip(),
        )
        try:
            self.store.save(candidate)
            self.settings = {"transport": self.transport.currentData(), "rules": self.rules.toPlainText().strip()}
            self.store.save_settings(**self.settings)
            self.backend.set_settings(self.settings)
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
            self.profile = Profile.from_json(Path(filename).read_text(encoding="utf-8"))
            self.store.save(self.profile)
            self.load_fields()
            self.public_key.setText(self.profile.public_key())
            self.status.setText("Профиль импортирован")
        except Exception as error:
            QMessageBox.warning(self, "Ошибка импорта", str(error))

    def export_profile(self):
        answer = QMessageBox.warning(
            self, "Закрытый ключ", "Файл содержит закрытый ключ. Передавайте его только владельцу устройства.",
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if answer != QMessageBox.Ok:
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Экспорт профиля", str(Path.home() / "kawoll-profile.json"), "Kawoll VPN (*.json)")
        if filename:
            Path(filename).write_text(json.dumps(self.profile.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            self.status.setText("Профиль экспортирован")

    def export_native(self):
        if not self.save():
            return
        answer = QMessageBox.warning(
            self, "Закрытый ключ",
            "Файл .conf содержит закрытый ключ и подключается к серверу напрямую, "
            "без QUIC/TLS-транспорта. Передавайте его только владельцу устройства.",
            QMessageBox.Ok | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        if answer != QMessageBox.Ok:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self, "Экспорт конфигурации AmneziaWG",
            str(Path.home() / f"kawoll-{self.profile.address.split('/')[0].replace('.', '-')}.conf"),
            "AmneziaWG (*.conf)",
        )
        if filename:
            Path(filename).write_text(self.profile.native_config(), encoding="utf-8")
            self.status.setText("Конфигурация AmneziaWG экспортирована")

    def closeEvent(self, event):
        if self.connected:
            self.backend.disconnect()
        event.accept()


def resource_path(name):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base / name


def run():
    app = QApplication(sys.argv)
    app.setApplicationName("kawollVPN")
    app.setDesktopFileName("kawollvpn")
    icon_path = resource_path("kawollvpn.svg")
    if icon_path.is_file():
        app.setWindowIcon(QIcon(str(icon_path)))
    window = MainWindow()
    window.show()
    return app.exec()
