package pro.kawoll.vpn;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.net.VpnService;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

public final class SettingsActivity extends Activity {
    private ProfileStore store;
    private TextView status;
    private EditText serverHost;
    private EditText quicPort;
    private EditText tlsPort;
    private EditText transportPath;
    private EditText address;
    private EditText serverKey;
    private EditText headerKey;
    private Spinner splitMode;
    private TextView publicKey;

    private final BroadcastReceiver statusReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            status.setText(intent.getStringExtra(VpnController.EXTRA_STATUS));
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        store = new ProfileStore(this);
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 2);
        }
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(40, 50, 40, 40);
        content.setBackgroundColor(Color.BLACK);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(Color.BLACK);
        scroll.addView(content);
        setContentView(scroll);

        TextView title = new TextView(this);
        title.setText("Kawoll VPN");
        title.setTextSize(28);
        title.setTextColor(Color.rgb(64, 220, 130));
        content.addView(title);

        status = new TextView(this);
        status.setText("Отключено");
        status.setTextSize(18);
        status.setTextColor(Color.rgb(64, 220, 130));
        status.setPadding(0, 24, 0, 24);
        content.addView(status);

        Button connect = new Button(this);
        connect.setText("Подключить");
        connect.setOnClickListener(view -> connect());
        content.addView(connect);

        Button disconnect = new Button(this);
        disconnect.setText("Отключить");
        disconnect.setOnClickListener(view -> {
            status.setText("Отключено");
            startService(new Intent(this, VpnController.class).setAction(VpnController.ACTION_DISCONNECT));
        });
        content.addView(disconnect);

        addLabel(content, "Ваш публичный ключ — отправьте администратору");
        publicKey = new TextView(this);
        publicKey.setText(store.getPublicKey());
        publicKey.setTextColor(Color.rgb(64, 220, 130));
        publicKey.setTextIsSelectable(true);
        publicKey.setPadding(0, 8, 0, 8);
        content.addView(publicKey);
        Button copy = new Button(this);
        copy.setText("Копировать публичный ключ");
        copy.setOnClickListener(view -> {
            ClipboardManager clipboard = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("Публичный ключ", publicKey.getText()));
            Toast.makeText(this, "Скопировано", Toast.LENGTH_SHORT).show();
        });
        content.addView(copy);

        serverHost = addInput(content, "Домен VPN-сервера");
        quicPort = addInput(content, "Порт QUIC");
        tlsPort = addInput(content, "Порт TLS");
        transportPath = addInput(content, "Секретный HTTP-путь");
        address = addInput(content, "VPN-адрес, например 10.77.0.2/32");
        serverKey = addInput(content, "Публичный ключ сервера AmneziaWG");
        headerKey = addInput(content, "HeaderProtectionKey");
        quicPort.setText("443");
        tlsPort.setText("443");
        if (store.isConfigured()) {
            serverHost.setText(store.getServerHost());
            quicPort.setText(store.getQuicPort());
            tlsPort.setText(store.getTlsPort());
            transportPath.setText(store.getTransportPath());
            address.setText(store.getAddress());
            serverKey.setText(store.getServerKey());
            headerKey.setText(store.getHeaderKey());
        }

        addLabel(content, "Раздельное туннелирование");
        splitMode = new Spinner(this);
        splitMode.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
                new String[]{"Весь трафик", "Только выбранные приложения", "Всё, кроме выбранных"}));
        splitMode.setSelection(store.getSplitMode());
        content.addView(splitMode);

        Button apps = new Button(this);
        apps.setText("Выбрать приложения");
        apps.setOnClickListener(view -> startActivity(new Intent(this, AppListActivity.class)));
        content.addView(apps);

        Button save = new Button(this);
        save.setText("Сохранить настройки");
        save.setOnClickListener(view -> save());
        content.addView(save);

        Button share = new Button(this);
        share.setText("Поделиться личным конфигом");
        share.setOnClickListener(view -> shareProfile());
        content.addView(share);

        Button importButton = new Button(this);
        importButton.setText("Импортировать конфиг");
        importButton.setOnClickListener(view -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("application/json"), 3));
        content.addView(importButton);
    }

    private void shareProfile() {
        if (!save()) {
            return;
        }
        try {
            File file = new File(getCacheDir(), "kawoll-personal-profile.json");
            try (FileOutputStream output = new FileOutputStream(file)) {
                output.write(store.exportProfile().toString().getBytes(StandardCharsets.UTF_8));
            }
            android.net.Uri uri = androidx.core.content.FileProvider.getUriForFile(this,
                    getPackageName() + ".profile", file);
            Intent intent = new Intent(Intent.ACTION_SEND).setType("application/json")
                    .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(intent, "Файл содержит закрытый ключ — только доверенному владельцу"));
        } catch (Exception error) {
            Toast.makeText(this, "Не удалось экспортировать профиль", Toast.LENGTH_LONG).show();
        }
    }

    private void importProfile(Intent data) {
        try (InputStream input = getContentResolver().openInputStream(data.getData())) {
            byte[] bytes = new byte[16385];
            int count = input.read(bytes);
            if (count < 0 || count > 16384 || input.read() != -1) {
                throw new IllegalArgumentException("Недопустимый размер файла");
            }
            org.json.JSONObject profile = new org.json.JSONObject(new String(bytes, 0, count, StandardCharsets.UTF_8));
            serverHost.setText(profile.getString("serverHost"));
            quicPort.setText(profile.getString("quicPort"));
            tlsPort.setText(profile.getString("tlsPort"));
            transportPath.setText(profile.getString("transportPath"));
            address.setText(profile.getString("address"));
            serverKey.setText(profile.getString("serverKey"));
            headerKey.setText(profile.getString("headerKey"));
            if (!save()) {
                return;
            }
            store.importProfile(profile);
            publicKey.setText(store.getPublicKey());
            Toast.makeText(this, "Личный профиль импортирован", Toast.LENGTH_LONG).show();
        } catch (Exception error) {
            Toast.makeText(this, "Неверный или повреждённый файл профиля", Toast.LENGTH_LONG).show();
        }
    }

    private EditText addInput(LinearLayout content, String hint) {
        addLabel(content, hint);
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setTextColor(Color.rgb(64, 220, 130));
        input.setHintTextColor(Color.rgb(64, 220, 130));
        android.graphics.drawable.GradientDrawable field = new android.graphics.drawable.GradientDrawable();
        field.setColor(Color.rgb(8, 55, 32));
        field.setCornerRadius(16);
        input.setBackground(field);
        input.setPadding(24, 12, 24, 12);
        input.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        content.addView(input);
        return input;
    }

    private void addLabel(LinearLayout content, String text) {
        TextView label = new TextView(this);
        label.setText(text);
        label.setTextColor(Color.rgb(64, 220, 130));
        label.setOnClickListener(view -> Toast.makeText(this, text, Toast.LENGTH_LONG).show());
        label.setGravity(Gravity.START);
        label.setPadding(0, 24, 0, 4);
        content.addView(label);
    }

    private boolean save() {
        String hostText = serverHost.getText().toString().trim();
        String quicText = quicPort.getText().toString().trim();
        String tlsText = tlsPort.getText().toString().trim();
        String pathText = transportPath.getText().toString().trim();
        String addressText = address.getText().toString().trim();
        String serverText = serverKey.getText().toString().trim();
        String headerText = headerKey.getText().toString().trim();
        if (!hostText.matches("[A-Za-z0-9.-]+") || !validPort(quicText) || !validPort(tlsText)
                || !pathText.matches("/[A-Za-z0-9._~/-]+")) {
            Toast.makeText(this, "Проверьте домен, порты и HTTP-путь", Toast.LENGTH_LONG).show();
            return false;
        }
        if (!addressText.matches("(?:[0-9]{1,3}\\.){3}[0-9]{1,3}/32")) {
            Toast.makeText(this, "Введите IPv4-адрес с маской /32", Toast.LENGTH_LONG).show();
            return false;
        }
        if (serverText.length() != 44 || headerText.length() != 44) {
            Toast.makeText(this, "Проверьте ключи сервера", Toast.LENGTH_LONG).show();
            return false;
        }
        store.saveConfiguration(hostText, quicText, tlsText, pathText, addressText, serverText, headerText);
        store.setSplitMode(splitMode.getSelectedItemPosition());
        Toast.makeText(this, "Настройки сохранены", Toast.LENGTH_SHORT).show();
        return true;
    }

    private boolean validPort(String value) {
        try {
            int port = Integer.parseInt(value);
            return port > 0 && port <= 65535;
        } catch (NumberFormatException error) {
            return false;
        }
    }

    private void connect() {
        if (!save()) {
            return;
        }
        Intent permission = VpnService.prepare(this);
        if (permission != null) {
            startActivityForResult(permission, 1);
        } else {
            startVpn();
        }
    }

    private void startVpn() {
        status.setText("Подключение");
        startForegroundService(new Intent(this, VpnController.class).setAction(VpnController.ACTION_CONNECT));
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == 1 && resultCode == RESULT_OK) {
            startVpn();
        } else if (requestCode == 3 && resultCode == RESULT_OK && data != null) {
            importProfile(data);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter filter = new IntentFilter(VpnController.ACTION_STATUS);
        androidx.core.content.ContextCompat.registerReceiver(this, statusReceiver, filter,
                androidx.core.content.ContextCompat.RECEIVER_NOT_EXPORTED);
    }

    @Override
    protected void onPause() {
        unregisterReceiver(statusReceiver);
        store.setSplitMode(splitMode.getSelectedItemPosition());
        super.onPause();
    }
}
