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
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public final class MainActivity extends Activity {
    private static final int GREEN = Color.rgb(64, 220, 130);
    private TextView status;
    private Button toggle;
    private boolean connected;

    private final BroadcastReceiver statusReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            String value = intent.getStringExtra(VpnController.EXTRA_STATUS);
            status.setText(value);
            connected = value != null && (value.startsWith("QUIC") || value.startsWith("TLS"));
            toggle.setText(connected ? "ОТКЛЮЧИТЬ" : "ПОДКЛЮЧИТЬ");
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
        content.setGravity(Gravity.CENTER_HORIZONTAL);
        content.setPadding(48, 72, 48, 48);
        content.setBackgroundColor(Color.BLACK);

        TextView title = new TextView(this);
        title.setText("kawollVPN");
        title.setTextColor(GREEN);
        title.setTextSize(32);
        title.setLetterSpacing(0.08f);
        title.setTypeface(android.graphics.Typeface.create("sans-serif-medium", android.graphics.Typeface.NORMAL));
        title.setShadowLayer(18, 0, 0, GREEN);
        content.addView(title);

        LinearLayout center = new LinearLayout(this);
        center.setGravity(Gravity.CENTER);
        center.setOrientation(LinearLayout.VERTICAL);
        content.addView(center, new LinearLayout.LayoutParams(-1, 0, 1));

        toggle = new Button(this);
        toggle.setText("ПОДКЛЮЧИТЬ");
        toggle.setTextColor(GREEN);
        toggle.setTextSize(20);
        toggle.setAllCaps(false);
        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(Color.BLACK);
        circle.setStroke(6, GREEN);
        toggle.setBackground(circle);
        toggle.setOnClickListener(view -> toggleVpn());
        int size = getResources().getDisplayMetrics().widthPixels * 65 / 100;
        center.addView(toggle, new LinearLayout.LayoutParams(size, size));

        status = new TextView(this);
        status.setText("Отключено");
        status.setTextColor(GREEN);
        status.setTextSize(18);
        status.setGravity(Gravity.CENTER);
        status.setPadding(0, 36, 0, 36);
        center.addView(status);

        TextView settingsArrow = new TextView(this);
        settingsArrow.setText("∧");
        settingsArrow.setTextColor(Color.WHITE);
        settingsArrow.setTextSize(52);
        settingsArrow.setGravity(Gravity.CENTER);
        settingsArrow.setOnClickListener(view -> openSettings());
        content.addView(settingsArrow);

        Button settings = new Button(this);
        settings.setText("ОТКРЫТЬ КОНФИГ");
        settings.setTextColor(Color.WHITE);
        settings.setTextSize(22);
        settings.setBackground(null);
        settings.setAllCaps(false);
        settings.setOnClickListener(view -> openSettings());
        content.addView(settings);
        setContentView(content);
    }

    private void openSettings() {
        startActivity(new Intent(this, SettingsActivity.class));
    }

    private void toggleVpn() {
        if (connected) {
            connected = false;
            toggle.setText("ПОДКЛЮЧИТЬ");
            status.setText("Отключено");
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
        if (requestCode == 1 && resultCode == RESULT_OK) {
            startVpn();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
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
