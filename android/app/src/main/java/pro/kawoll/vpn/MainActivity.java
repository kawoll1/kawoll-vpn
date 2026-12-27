package pro.kawoll.vpn;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.VpnService;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private static final int GREEN = Color.rgb(64, 220, 130);
    private static final int BACKGROUND = Color.rgb(14, 14, 17);
    private static final int PANEL = Color.rgb(29, 30, 35);
    private static final int PALE_GRAY = Color.rgb(215, 216, 217);
    private static final int MUTED_GRAY = Color.rgb(148, 152, 160);
    private TextView status;
    private TextView serverDescription;
    private TextView splitSummary;
    private Button toggle;
    private GradientDrawable toggleBackground;
    private boolean connected;
    private AppUpdates updates;

    private final BroadcastReceiver statusReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            String value = intent.getStringExtra(VpnController.EXTRA_STATUS);
            status.setText(value);
            connected = value != null && (value.startsWith("QUIC") || value.startsWith("TLS"));
            updateToggle();
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (Build.VERSION.SDK_INT >= 33) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 2);
        }
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(dp(24), dp(20), dp(24), 0);
        content.setBackgroundColor(BACKGROUND);

        TextView title = new TextView(this);
        title.setText("kawollVPN");
        title.setTextColor(Color.WHITE);
        title.setTextSize(24);
        title.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.BOLD));
        content.addView(title);

        updates = new AppUpdates(this);
        Button updateButton = new Button(this);
        updateButton.setAllCaps(false);
        updateButton.setText("Проверить обновления");
        updateButton.setOnClickListener(view -> updates.check(true));
        content.addView(updateButton);

        LinearLayout center = new LinearLayout(this);
        center.setGravity(Gravity.CENTER);
        center.setOrientation(LinearLayout.VERTICAL);
        content.addView(center, new LinearLayout.LayoutParams(-1, 0, 1));

        toggle = new Button(this);
        toggle.setTextSize(20);
        toggle.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.BOLD));
        toggle.setAllCaps(false);
        toggleBackground = new GradientDrawable();
        toggleBackground.setShape(GradientDrawable.OVAL);
        toggleBackground.setColor(BACKGROUND);
        toggle.setBackground(toggleBackground);
        toggle.setOnClickListener(view -> toggleVpn());
        center.addView(toggle, new LinearLayout.LayoutParams(dp(190), dp(190)));
        updateToggle();

        status = new TextView(this);
        status.setText("Соединение отключено");
        status.setTextColor(MUTED_GRAY);
        status.setTextSize(15);
        status.setGravity(Gravity.CENTER);
        status.setPadding(dp(16), dp(24), dp(16), dp(16));
        center.addView(status);

        splitSummary = new TextView(this);
        splitSummary.setTextColor(MUTED_GRAY);
        splitSummary.setTextSize(14);
        splitSummary.setGravity(Gravity.CENTER);
        splitSummary.setPadding(dp(16), dp(12), dp(16), dp(20));
        splitSummary.setOnClickListener(view -> openSettings());
        content.addView(splitSummary);

        LinearLayout serverPanel = new LinearLayout(this);
        serverPanel.setOrientation(LinearLayout.VERTICAL);
        serverPanel.setGravity(Gravity.CENTER_HORIZONTAL);
        serverPanel.setPadding(dp(20), dp(10), dp(20), dp(22));
        GradientDrawable panelBackground = new GradientDrawable();
        panelBackground.setColor(PANEL);
        panelBackground.setCornerRadii(new float[]{dp(24), dp(24), dp(24), dp(24), 0, 0, 0, 0});
        serverPanel.setBackground(panelBackground);
        serverPanel.setOnClickListener(view -> openSettings());
        content.addView(serverPanel, new LinearLayout.LayoutParams(-1, -2));

        View handle = new View(this);
        handle.setBackgroundColor(Color.rgb(104, 106, 112));
        serverPanel.addView(handle, new LinearLayout.LayoutParams(dp(36), dp(4)));

        TextView serverName = new TextView(this);
        serverName.setText("Личный сервер");
        serverName.setTextColor(PALE_GRAY);
        serverName.setTextSize(20);
        serverName.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.BOLD));
        serverName.setGravity(Gravity.CENTER);
        serverName.setPadding(0, dp(14), 0, dp(6));
        serverPanel.addView(serverName);

        serverDescription = new TextView(this);
        serverDescription.setTextColor(MUTED_GRAY);
        serverDescription.setTextSize(14);
        serverDescription.setGravity(Gravity.CENTER);
        serverDescription.setOnClickListener(view -> openSettings());
        serverPanel.addView(serverDescription);

        setContentView(content);
        updates.check(false);
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private void updateToggle() {
        toggle.setText(connected ? "Отключить" : "Подключить");
        toggle.setTextColor(connected ? GREEN : PALE_GRAY);
        toggleBackground.setStroke(dp(2), connected ? GREEN : PALE_GRAY);
    }

    private void openSettings() {
        startActivity(new Intent(this, SettingsActivity.class));
    }

    private void toggleVpn() {
        if (connected) {
            connected = false;
            updateToggle();
            status.setText("Соединение отключено");
            startService(new Intent(this, VpnController.class).setAction(VpnController.ACTION_DISCONNECT));
            return;
        }
        if (!new ProfileStore(this).isConfigured()) {
            openSettings();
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
        if (requestCode == AppUpdates.INSTALL_PERMISSION_REQUEST) updates.permissionResult();
        if (requestCode == 1 && resultCode == RESULT_OK) {
            startVpn();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        ProfileStore store = new ProfileStore(this);
        serverDescription.setText(store.isConfigured() ? store.getServerHost() + "  ∧" : "Добавить сервер  ∧");
        String[] modes = {"Раздельное туннелирование отключено", "Только выбранные приложения  ⌄", "Кроме выбранных приложений  ⌄"};
        splitSummary.setText(modes[store.getSplitMode()]);
        androidx.core.content.ContextCompat.registerReceiver(this, statusReceiver,
                new IntentFilter(VpnController.ACTION_STATUS),
                androidx.core.content.ContextCompat.RECEIVER_NOT_EXPORTED);
    }

    private float gestureStartY;

    @Override
    public boolean dispatchTouchEvent(android.view.MotionEvent event) {
        if (event.getAction() == android.view.MotionEvent.ACTION_DOWN) {
            gestureStartY = event.getRawY();
        } else if (event.getAction() == android.view.MotionEvent.ACTION_UP
                && gestureStartY - event.getRawY() > 120) {
            openSettings();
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
