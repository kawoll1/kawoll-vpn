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

public final class MainActivity extends Activity {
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
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(40, 50, 40, 40);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(content);
        setContentView(scroll);

        TextView title = new TextView(this);
        title.setText("Kawoll VPN");
        title.setTextSize(28);
        title.setTextColor(Color.BLACK);
        content.addView(title);

        status = new TextView(this);
        status.setText("Отключено");
        status.setTextSize(18);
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
        TextView publicKey = new TextView(this);
        publicKey.setText(store.getPublicKey());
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
    }

    private EditText addInput(LinearLayout content, String hint) {
        addLabel(content, hint);
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setLayoutParams(new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        content.addView(input);
        return input;
    }

    private void addLabel(LinearLayout content, String text) {
        TextView label = new TextView(this);
        label.setText(text);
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
