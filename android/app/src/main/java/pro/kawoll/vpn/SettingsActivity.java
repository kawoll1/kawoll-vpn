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
    private EditText backupHost;
    private Spinner serverMode;
    private EditText quicPort;
    private EditText tlsPort;
    private EditText transportPath;
    private EditText address;
    private EditText serverKey;
    private EditText headerKey;
    private Spinner splitMode;
    private Spinner destinationMode;
    private EditText destinationRules;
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
        getWindow().setLayout(ViewGroup.LayoutParams.MATCH_PARENT,
                getResources().getDisplayMetrics().heightPixels * 92 / 100);
        getWindow().setGravity(Gravity.BOTTOM);
        setFinishOnTouchOutside(true);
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

        TextView backArrow = new TextView(this);
        backArrow.setText("∨");
        backArrow.setTextColor(Color.rgb(64, 220, 130));
        backArrow.setTextSize(52);
        backArrow.setGravity(Gravity.CENTER);
        backArrow.setOnClickListener(view -> finish());
        content.addView(backArrow);

        Button back = new Button(this);
        back.setText("Вернуться к подключению");
        back.setTextColor(Color.rgb(64, 220, 130));
        back.setAllCaps(false);
        back.setOnClickListener(view -> finish());
        content.addView(back);

        TextView title = new TextView(this);
        title.setText("НАСТРОЙКИ КОНФИГА");
        title.setTextSize(28);
        title.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        title.setLetterSpacing(0.08f);
        title.setTextColor(Color.rgb(64, 220, 130));
        title.setShadowLayer(16, 0, 0, Color.rgb(0, 180, 100));
        content.addView(title);

        status = new TextView(this);
        status.setText("Отключено");
        status.setTextSize(18);
        status.setTextColor(Color.rgb(64, 220, 130));
        status.setPadding(0, 24, 0, 24);
        content.addView(status);

        status.setText("Управление подключением — на главном экране");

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
        backupHost = addInput(content, "IPv4 запасного сервера (необязательно)");
        backupHost.setText(store.getBackupHost());
        serverMode = new Spinner(this);
        serverMode.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
                new String[]{"Авто", "Только основной", "Только запасной"}));
        serverMode.setSelection(store.getServerMode());
        content.addView(serverMode);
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

        LinearLayout splitRow = new LinearLayout(this);
        splitRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView splitLabel = new TextView(this);
        splitLabel.setText("Приложения через VPN");
        splitLabel.setTextColor(Color.rgb(64, 220, 130));
        splitLabel.setTextSize(14);
        splitRow.addView(splitLabel, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        splitMode = new Spinner(this);
        splitMode.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
                new String[]{"Все приложения", "Только выбранные", "Кроме выбранных"}));
        splitMode.setSelection(store.getSplitMode());
        android.graphics.drawable.GradientDrawable splitBackground = new android.graphics.drawable.GradientDrawable();
        splitBackground.setColor(Color.WHITE);
        splitBackground.setCornerRadius(28);
        splitBackground.setStroke(3, Color.rgb(64, 220, 130));
        splitMode.setBackground(splitBackground);
        splitRow.addView(splitMode, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        content.addView(splitRow);

        Button apps = new Button(this);
        apps.setText("Выбрать приложения");
        apps.setTextSize(12);
        apps.setMinHeight(0);
        apps.setMinimumHeight(0);
        apps.setOnClickListener(view -> startActivity(new Intent(this, AppListActivity.class)));
        content.addView(apps);

        addLabel(content, "Сайты и IP через VPN");
        destinationMode = new Spinner(this);
        destinationMode.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item,
                new String[]{"Все адреса", "Только адреса из списка", "Все, кроме адресов из списка"}));
        destinationMode.setSelection(store.getDestinationMode());
        content.addView(destinationMode);

        destinationRules = new EditText(this);
        destinationRules.setInputType(android.text.InputType.TYPE_CLASS_TEXT
                | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE
                | android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        destinationRules.setImeOptions(android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        destinationRules.setGravity(Gravity.TOP | Gravity.START);
        destinationRules.setMinLines(3);
        destinationRules.setHint("example.org\n192.0.2.0/24\n2001:db8::/32");
        destinationRules.setText(store.getDestinationRules());
        content.addView(destinationRules);
        addLabel(content, "По одному домену, IP или CIDR на строку. Домены разрешаются при подключении "
                + "через DNS текущей сети. Применяются полученные IP, не имена и не поддомены. "
                + "Оба фильтра действуют одновременно; системный DNS приложений в VPN остаётся в VPN.");

        Button save = new Button(this);
        save.setText("Сохранить настройки");
        save.setOnClickListener(view -> save());
        content.addView(save);

        Button apply = new Button(this);
        apply.setText("Сохранить и подключить VPN");
        apply.setOnClickListener(view -> connect());
        content.addView(apply);

        Button share = new Button(this);
        share.setText("Поделиться профилем без закрытого ключа");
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
            File exportDirectory = new File(getCacheDir(), "profile-exports");
            if (!exportDirectory.isDirectory() && !exportDirectory.mkdirs()) {
                throw new java.io.IOException("Не удалось создать каталог экспорта");
            }
            File file = new File(exportDirectory, "kawoll-profile.json");
            try (FileOutputStream output = new FileOutputStream(file)) {
                output.write(store.exportProfile().toString().getBytes(StandardCharsets.UTF_8));
            }
            android.net.Uri uri = androidx.core.content.FileProvider.getUriForFile(this,
                    getPackageName() + ".profile", file);
            Intent intent = new Intent(Intent.ACTION_SEND).setType("application/json")
                    .putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(intent, "Без закрытого ключа — не публикуйте параметры подключения"));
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
            if (profile.optInt("format") != 1) {
                throw new IllegalArgumentException("Неподдерживаемый формат профиля");
            }
            String importedHost = profile.getString("serverHost");
            String importedQuicPort = profile.getString("quicPort");
            String importedTlsPort = profile.getString("tlsPort");
            String importedPath = profile.getString("transportPath");
            String importedAddress = profile.getString("address");
            String importedServerKey = profile.getString("serverKey");
            String importedHeaderKey = profile.getString("headerKey");
            serverHost.setText(importedHost);
            backupHost.setText("");
            serverMode.setSelection(ServerFailover.AUTO);
            quicPort.setText(importedQuicPort);
            tlsPort.setText(importedTlsPort);
            transportPath.setText(importedPath);
            address.setText(importedAddress);
            serverKey.setText(importedServerKey);
            headerKey.setText(importedHeaderKey);
            if (!save()) {
                return;
            }
            Toast.makeText(this, "Профиль импортирован, ключ устройства не изменён", Toast.LENGTH_LONG).show();
        } catch (Exception error) {
            Toast.makeText(this, "Неверный или повреждённый файл профиля", Toast.LENGTH_LONG).show();
        }
    }

    private EditText addInput(LinearLayout content, String hint) {
        LinearLayout row = new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(0, 8, 0, 8);
        TextView label = new TextView(this);
        label.setText(hint);
        label.setTextSize(14);
        label.setTextColor(Color.rgb(64, 220, 130));
        label.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        label.setShadowLayer(8, 0, 0, Color.rgb(0, 140, 75));
        row.addView(label, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button info = new Button(this);
        info.setText("i");
        info.setTextColor(Color.rgb(64, 220, 130));
        info.setAllCaps(false);
        info.setTextSize(20);
        android.graphics.drawable.GradientDrawable infoCircle = new android.graphics.drawable.GradientDrawable();
        infoCircle.setShape(android.graphics.drawable.GradientDrawable.OVAL);
        infoCircle.setStroke(3, Color.rgb(64, 220, 130));
        info.setBackground(infoCircle);
        info.setMinWidth(0);
        info.setMinimumWidth(0);
        info.setPadding(0, 0, 0, 0);
        info.setOnClickListener(view -> new android.app.AlertDialog.Builder(this)
                .setTitle(hint).setMessage(fieldDescription(hint))
                .setPositiveButton("Понятно", null).show());
        LinearLayout.LayoutParams infoParams = new LinearLayout.LayoutParams(72, 72);
        infoParams.setMargins(8, 0, 12, 0);
        row.addView(info, infoParams);
        EditText input = new EditText(this);
        input.setSingleLine(true);
        input.setTextColor(Color.BLACK);
        input.setHintTextColor(Color.DKGRAY);
        android.graphics.drawable.GradientDrawable field = new android.graphics.drawable.GradientDrawable();
        field.setColor(Color.WHITE);
        field.setCornerRadius(28);
        field.setStroke(3, Color.rgb(64, 220, 130));
        input.setBackground(field);
        input.setPadding(24, 12, 24, 12);
        row.addView(input, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        content.addView(row);
        return input;
    }

    private String fieldDescription(String hint) {
        if (hint.contains("Домен")) return "Адрес вашего VPN-сервера. Менять не нужно при обычном использовании.";
        if (hint.contains("QUIC")) return "Порт основного быстрого транспорта HTTP/3.";
        if (hint.contains("TLS")) return "Порт резервного транспорта HTTP/2.";
        if (hint.contains("HTTP")) return "Секретный адрес потока, общий для пользователей этого сервера.";
        if (hint.contains("VPN-адрес")) return "Личный адрес устройства внутри VPN. У каждого пользователя он свой.";
        if (hint.contains("сервер")) return "Публичный ключ AmneziaWG сервера. Это не ваш закрытый ключ.";
        return "Общий ключ защиты заголовков транспорта. Не публикуйте его открыто.";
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
        int appMode = splitMode.getSelectedItemPosition();
        int siteMode = destinationMode.getSelectedItemPosition();
        String rules = destinationRules.getText().toString();
        try {
            ServerFailover.attempts(hostText, backupHost.getText().toString().trim(),
                    serverMode.getSelectedItemPosition());
            SplitPolicy.applications(appMode, store.getSelectedApps(), getPackageName());
            DestinationRules.parse(siteMode, rules).validate();
        } catch (IllegalArgumentException error) {
            Toast.makeText(this, error.getMessage(), Toast.LENGTH_LONG).show();
            return false;
        }
        store.saveConfiguration(hostText, quicText, tlsText, pathText, addressText, serverText, headerText);
        store.saveFailover(backupHost.getText().toString().trim(), serverMode.getSelectedItemPosition());
        store.saveSplitSettings(appMode, siteMode, rules);
        Toast.makeText(this, "Сохранено. Для применения правил переподключите VPN", Toast.LENGTH_SHORT).show();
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
    public void finish() {
        super.finish();
        overridePendingTransition(0, R.anim.slide_out_down);
    }

    private float gestureStartY;

    @Override
    public boolean dispatchTouchEvent(android.view.MotionEvent event) {
        if (event.getAction() == android.view.MotionEvent.ACTION_DOWN) {
            gestureStartY = event.getRawY();
        } else if (event.getAction() == android.view.MotionEvent.ACTION_UP
                && event.getRawY() - gestureStartY > 120) {
            finish();
            return true;
        }
        return super.dispatchTouchEvent(event);
    }

    @Override
    protected void onPause() {
        unregisterReceiver(statusReceiver);
        super.onPause();
    }
}
