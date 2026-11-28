package pro.kawoll.vpn;

import android.app.Activity;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.widget.CheckBox;
import android.widget.LinearLayout;
import android.widget.ScrollView;

import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class AppListActivity extends Activity {
    private final Set<String> changedSelection = new HashSet<>();
    private ProfileStore store;
    private boolean loaded;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        store = new ProfileStore(this);
        changedSelection.addAll(store.getSelectedApps());
        LinearLayout content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        content.setPadding(24, 30, 24, 30);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(content);
        setContentView(scroll);
        android.widget.Button done = new android.widget.Button(this);
        done.setText("Готово");
        done.setOnClickListener(view -> finish());
        content.addView(done);
        new Thread(() -> {
            PackageManager manager = getPackageManager();
            List<ApplicationInfo> applications = manager.getInstalledApplications(0);
            applications.sort(Comparator.comparing(item -> String.valueOf(manager.getApplicationLabel(item)).toLowerCase(java.util.Locale.getDefault())));
            runOnUiThread(() -> {
                for (ApplicationInfo application : applications) {
                    if (application.packageName.equals(getPackageName())) {
                        continue;
                    }
                    CheckBox checkBox = new CheckBox(this);
                    checkBox.setText(manager.getApplicationLabel(application));
                    checkBox.setChecked(changedSelection.contains(application.packageName));
                    checkBox.setOnCheckedChangeListener((button, checked) -> {
                        if (checked) {
                            changedSelection.add(application.packageName);
                        } else {
                            changedSelection.remove(application.packageName);
                        }
                    });
                    content.addView(checkBox);
                }
                loaded = true;
            });
        }).start();
    }

    @Override
    protected void onPause() {
        if (loaded) {
            store.setSelectedApps(changedSelection);
        }
        super.onPause();
    }
}
