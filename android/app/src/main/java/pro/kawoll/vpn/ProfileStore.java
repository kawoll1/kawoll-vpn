package pro.kawoll.vpn;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.amnezia.awg.crypto.KeyPair;

import java.nio.ByteBuffer;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

final class ProfileStore {
    private static final String PREFERENCES = "profile";
    private static final String KEYSTORE = "AndroidKeyStore";
    private static final String KEY_ALIAS = "profile-encryption";

    private final SharedPreferences preferences;

    ProfileStore(Context context) {
        preferences = context.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE);
    }

    String getPublicKey() {
        if (!preferences.contains("private_key")) {
            KeyPair keyPair = new KeyPair();
            putEncrypted("private_key", keyPair.getPrivateKey().toBase64());
            preferences.edit().putString("public_key", keyPair.getPublicKey().toBase64()).apply();
        }
        return preferences.getString("public_key", "");
    }

    String getPrivateKey() {
        getPublicKey();
        return getEncrypted("private_key");
    }

    void saveConfiguration(String serverHost, String quicPort, String tlsPort,
                           String transportPath, String address, String serverKey, String headerKey) {
        putEncrypted("server_host", serverHost);
        putEncrypted("quic_port", quicPort);
        putEncrypted("tls_port", tlsPort);
        putEncrypted("transport_path", transportPath);
        putEncrypted("address", address);
        putEncrypted("server_key", serverKey);
        putEncrypted("header_key", headerKey);
    }

    boolean isConfigured() {
        return preferences.contains("server_host")
                && preferences.contains("address")
                && preferences.contains("server_key")
                && preferences.contains("header_key");
    }

    String getServerHost() {
        return getEncrypted("server_host");
    }

    String getBackupHost() {
        return preferences.getString("backup_host", "");
    }

    int getServerMode() {
        return preferences.getInt("server_mode", ServerFailover.AUTO);
    }

    void saveFailover(String backup, int mode) {
        preferences.edit().putString("backup_host", backup).putInt("server_mode", mode).apply();
    }

    String getQuicPort() {
        return getEncrypted("quic_port");
    }

    String getTlsPort() {
        return getEncrypted("tls_port");
    }

    String getTransportPath() {
        return getEncrypted("transport_path");
    }

    String getAddress() {
        return getEncrypted("address");
    }

    String getServerKey() {
        return getEncrypted("server_key");
    }

    String getHeaderKey() {
        return getEncrypted("header_key");
    }

    int getSplitMode() {
        return preferences.getInt("split_mode", 0);
    }

    int getDestinationMode() {
        return preferences.getInt("destination_mode", DestinationRules.OFF);
    }

    String getDestinationRules() {
        return preferences.getString("destination_rules", "");
    }

    void saveSplitSettings(int appMode, int destinationMode, String rules) {
        preferences.edit().putInt("split_mode", appMode)
                .putInt("destination_mode", destinationMode)
                .putString("destination_rules", rules).apply();
    }

    static final class SplitSettings {
        final int appMode;
        final java.util.Set<String> apps;
        final DestinationRules destinations;

        SplitSettings(int appMode, java.util.Set<String> apps, DestinationRules destinations) {
            this.appMode = appMode;
            this.apps = apps;
            this.destinations = destinations;
        }
    }

    @SuppressWarnings("unchecked")
    SplitSettings readSplitSettings() {
        java.util.Map<String, ?> snapshot = preferences.getAll();
        Integer appMode = (Integer) snapshot.get("split_mode");
        Integer destinationMode = (Integer) snapshot.get("destination_mode");
        String rules = (String) snapshot.get("destination_rules");
        java.util.Set<String> apps = (java.util.Set<String>) snapshot.get("selected_apps");
        return new SplitSettings(appMode == null ? 0 : appMode,
                apps == null ? java.util.Collections.emptySet() : new java.util.HashSet<>(apps),
                DestinationRules.parse(destinationMode == null ? DestinationRules.OFF : destinationMode,
                        rules == null ? "" : rules));
    }

    java.util.Set<String> getSelectedApps() {
        return new java.util.HashSet<>(preferences.getStringSet("selected_apps", java.util.Collections.emptySet()));
    }

    void setSelectedApps(java.util.Set<String> packages) {
        packages.remove("pro.kawoll.vpn");
        preferences.edit().putStringSet("selected_apps", new java.util.HashSet<>(packages)).apply();
    }

    org.json.JSONObject exportProfile() throws org.json.JSONException {
        org.json.JSONObject profile = new org.json.JSONObject();
        profile.put("format", 1);
        profile.put("serverHost", getServerHost());
        profile.put("quicPort", getQuicPort());
        profile.put("tlsPort", getTlsPort());
        profile.put("transportPath", getTransportPath());
        profile.put("address", getAddress());
        profile.put("serverKey", getServerKey());
        profile.put("headerKey", getHeaderKey());
        return profile;
    }

    private void putEncrypted(String name, String value) {
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, getOrCreateSecretKey());
            byte[] encrypted = cipher.doFinal(value.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            ByteBuffer combined = ByteBuffer.allocate(cipher.getIV().length + encrypted.length);
            combined.put(cipher.getIV()).put(encrypted);
            preferences.edit().putString(name, Base64.encodeToString(combined.array(), Base64.NO_WRAP)).apply();
        } catch (Exception error) {
            throw new IllegalStateException("Не удалось защитить профиль", error);
        }
    }

    private String getEncrypted(String name) {
        try {
            ByteBuffer combined = ByteBuffer.wrap(Base64.decode(preferences.getString(name, ""), Base64.NO_WRAP));
            byte[] iv = new byte[12];
            combined.get(iv);
            byte[] encrypted = new byte[combined.remaining()];
            combined.get(encrypted);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, getOrCreateSecretKey(), new GCMParameterSpec(128, iv));
            return new String(cipher.doFinal(encrypted), java.nio.charset.StandardCharsets.UTF_8);
        } catch (Exception error) {
            throw new IllegalStateException("Не удалось прочитать защищённый профиль", error);
        }
    }

    private SecretKey getOrCreateSecretKey() throws Exception {
        KeyStore keyStore = KeyStore.getInstance(KEYSTORE);
        keyStore.load(null);
        if (keyStore.containsAlias(KEY_ALIAS)) {
            return ((KeyStore.SecretKeyEntry) keyStore.getEntry(KEY_ALIAS, null)).getSecretKey();
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        generator.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return generator.generateKey();
    }
}
