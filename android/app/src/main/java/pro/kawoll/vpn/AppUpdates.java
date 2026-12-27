package pro.kawoll.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.provider.Settings;
import android.widget.Toast;
import androidx.core.content.FileProvider;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.security.MessageDigest;
import java.util.Arrays;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONArray;
import org.json.JSONObject;

final class AppUpdates {
    static final int INSTALL_PERMISSION_REQUEST = 41;
    private static final String REPO = "kawoll1/kawoll-vpn";
    private static final int MAX_APK = 100 * 1024 * 1024;
    private static final int SIGNING = PackageManager.GET_SIGNING_CERTIFICATES;
    private static final long CHECK_INTERVAL = 6 * 60 * 60 * 1000L;
    private final Activity activity;
    private boolean busy;
    private File pending;

    AppUpdates(Activity activity) { this.activity = activity; }

    void check(boolean manual) {
        var prefs = activity.getSharedPreferences("app_updates", 0);
        long now = System.currentTimeMillis();
        long last = prefs.getLong("last_check", 0);
        if (busy || (!manual && last <= now && now - last < CHECK_INTERVAL)) return;
        busy = true;
        prefs.edit().putLong("last_check", now).apply();
        if (manual) toast("Проверяю обновления…");
        new Thread(() -> {
            try {
                PackageInfo current = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
                Candidate candidate = find(current.versionName);
                finish(() -> {
                    if (candidate == null) {
                        if (manual) toast("Новых версий Android нет");
                    } else {
                        new AlertDialog.Builder(activity).setTitle("KawollVPN " + candidate.version())
                                .setMessage("Доступно обновление Android. Скачать и проверить APK?")
                                .setNegativeButton("Позже", null)
                                .setPositiveButton("Скачать", (d, w) -> download(candidate)).show();
                    }
                });
            } catch (Exception e) {
                finish(() -> { if (manual) toast("Не удалось проверить обновления GitHub"); });
            }
        }, "update-check").start();
    }

    private record Candidate(String version, String url, byte[] digest, int size) {}

    private static Candidate find(String installed) throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (InputStream in = open("https://api.github.com/repos/" + REPO + "/releases?per_page=30")) {
            copy(in, out, 1024 * 1024);
        }
        JSONArray releases = new JSONArray(out.toString("UTF-8"));
        Candidate best = null;
        for (int i = 0; i < releases.length(); i++) {
            JSONObject release = releases.getJSONObject(i);
            String tag = release.optString("tag_name");
            if (release.optBoolean("draft") || !UpdatePolicy.newer(tag, best == null ? installed : best.version())) continue;
            JSONArray assets = release.getJSONArray("assets");
            for (int j = 0; j < assets.length(); j++) {
                JSONObject asset = assets.getJSONObject(j);
                String name = asset.optString("name");
                String digest = asset.optString("digest");
                int size = asset.optInt("size");
                String url = "https://github.com/" + REPO + "/releases/download/" + tag + "/" + name;
                if (UpdatePolicy.matchesAsset(tag, name) && url.equals(asset.optString("browser_download_url"))
                        && digest.matches("sha256:[0-9a-f]{64}") && size > 0 && size <= MAX_APK) {
                    byte[] hash = new byte[32];
                    for (int k = 0; k < hash.length; k++) hash[k] = (byte) Integer.parseInt(digest.substring(7 + 2*k, 9 + 2*k), 16);
                    best = new Candidate(tag.substring(1), url, hash, size);
                    break;
                }
            }
        }
        return best;
    }

    private void download(Candidate candidate) {
        if (busy) return;
        busy = true;
        toast("Скачиваю обновление…");
        new Thread(() -> {
            File apk = null;
            try {
                File dir = new File(activity.getCacheDir(), "apk-updates");
                if (!dir.isDirectory() && !dir.mkdir()) throw new IOException();
                apk = File.createTempFile("kawoll-", ".apk", dir);
                MessageDigest sha = MessageDigest.getInstance("SHA-256");
                try (InputStream in = new java.security.DigestInputStream(open(candidate.url()), sha);
                     FileOutputStream out = new FileOutputStream(apk)) {
                    if (copy(in, out, candidate.size()) != candidate.size()) throw new IOException();
                }
                if (!MessageDigest.isEqual(sha.digest(), candidate.digest())) throw new IOException();
                PackageManager pm = activity.getPackageManager();
                int flags = Build.VERSION.SDK_INT >= 28 ? SIGNING : PackageManager.GET_SIGNATURES;
                PackageInfo installed = pm.getPackageInfo(activity.getPackageName(), flags);
                PackageInfo incoming = pm.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
                if (incoming == null || !installed.packageName.equals(incoming.packageName)
                        || !candidate.version().equals(incoming.versionName) || code(incoming) <= code(installed)) {
                    throw new IOException();
                }
                if (Build.VERSION.SDK_INT >= 28 && (installed.signingInfo == null || incoming.signingInfo == null)) {
                    throw new SecurityException();
                }
                var expected = Build.VERSION.SDK_INT >= 28 ? installed.signingInfo.getApkContentsSigners() : installed.signatures;
                var received = Build.VERSION.SDK_INT >= 28 ? incoming.signingInfo.getApkContentsSigners() : incoming.signatures;
                if (expected == null || expected.length != 1 || !Arrays.equals(expected, received)) {
                    throw new SecurityException();
                }
                File verified = apk;
                finish(() -> install(verified));
            } catch (Exception e) {
                if (apk != null) apk.delete();
                finish(() -> toast(e instanceof SecurityException
                        ? "Подпись обновления не совпадает. Приложение и профиль сохранены."
                        : "Не удалось скачать или проверить обновление"));
            }
        }, "update-download").start();
    }

    private static long code(PackageInfo p) {
        return Build.VERSION.SDK_INT >= 28 ? p.getLongVersionCode() : p.versionCode;
    }

    private void install(File apk) {
        if (!activity.getPackageManager().canRequestPackageInstalls()) {
            new AlertDialog.Builder(activity).setTitle("Разрешение Android")
                    .setMessage("Разрешите KawollVPN устанавливать обновления. Установку затем нужно подтвердить в Android.")
                    .setNegativeButton("Отмена", (d,w) -> apk.delete())
                    .setPositiveButton("Открыть настройки", (d,w) -> {
                        pending = apk;
                        activity.startActivityForResult(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:" + activity.getPackageName())), INSTALL_PERMISSION_REQUEST);
                    }).show();
            return;
        }
        Uri uri = FileProvider.getUriForFile(activity, activity.getPackageName() + ".profile", apk);
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
        } catch (android.content.ActivityNotFoundException | SecurityException e) {
            apk.delete();
            toast("Android не смог открыть установщик обновления");
        }
    }

    void permissionResult() {
        File apk = pending;
        pending = null;
        if (apk != null) {
            if (activity.getPackageManager().canRequestPackageInstalls()) install(apk);
            else apk.delete();
        }
    }

    private void finish(Runnable action) {
        activity.runOnUiThread(() -> {
            busy = false;
            if (!activity.isFinishing() && !activity.isDestroyed()) action.run();
        });
    }

    private void toast(String text) { Toast.makeText(activity, text, Toast.LENGTH_LONG).show(); }

    private static InputStream open(String address) throws IOException {
        URL url = new URL(address);
        for (int i = 0; i < 4; i++) {
            String host = url.getHost();
            if (!url.getProtocol().equals("https") || url.getUserInfo() != null
                    || !(host.equals("api.github.com") || host.equals("github.com")
                    || host.equals("release-assets.githubusercontent.com") || host.equals("objects.githubusercontent.com"))) throw new IOException();
            HttpsURLConnection connection = (HttpsURLConnection) url.openConnection();
            connection.setConnectTimeout(8000);
            connection.setReadTimeout(12000);
            connection.setInstanceFollowRedirects(false);
            try {
                int status = connection.getResponseCode();
                if (status == 200) return new java.io.FilterInputStream(connection.getInputStream()) {
                    @Override public void close() throws IOException {
                        try { super.close(); } finally { connection.disconnect(); }
                    }
                };
                String location = connection.getHeaderField("Location");
                if (status < 300 || status > 399 || location == null) throw new IOException();
                url = new URL(url, location);
            } catch (IOException e) {
                connection.disconnect();
                throw e;
            }
            connection.disconnect();
        }
        throw new IOException();
    }

    private static int copy(InputStream in, java.io.OutputStream out, int max) throws IOException {
        int total = 0;
        byte[] buf = new byte[16384];
        for (int n; (n = in.read(buf)) != -1;) {
            if (n > max - total) throw new IOException();
            total += n;
            out.write(buf, 0, n);
        }
        return total;
    }
}
