package pro.kawoll.vpn;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.IBinder;

import org.amnezia.awg.backend.GoBackend;
import org.amnezia.awg.backend.Statistics;
import org.amnezia.awg.backend.Tunnel;
import org.amnezia.awg.config.Config;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class VpnController extends Service {
    static final String ACTION_CONNECT = "pro.kawoll.vpn.CONNECT";
    static final String ACTION_DISCONNECT = "pro.kawoll.vpn.DISCONNECT";
    static final String ACTION_STATUS = "pro.kawoll.vpn.STATUS";
    static final String EXTRA_STATUS = "status";

    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final AppTunnel tunnel = new AppTunnel();
    private final TransportRelay relay = new TransportRelay();
    private GoBackend backend;
    private ProfileStore store;
    private volatile boolean wanted;
    private TransportRelay.Kind activeTransport;

    @Override
    public void onCreate() {
        super.onCreate();
        store = new ProfileStore(this);
        backend = new GoBackend(this, new NoopTunnelActionHandler());
        NotificationChannel channel = new NotificationChannel("vpn", "VPN", NotificationManager.IMPORTANCE_LOW);
        getSystemService(NotificationManager.class).createNotificationChannel(channel);
        ConnectivityManager connectivity = getSystemService(ConnectivityManager.class);
        connectivity.registerDefaultNetworkCallback(new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network network) {
                if (wanted && activeTransport != null) {
                    requestConnect();
                }
            }
        });
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent != null && ACTION_DISCONNECT.equals(intent.getAction())) {
            wanted = false;
            executor.execute(this::stopConnection);
            stopSelf();
            return START_NOT_STICKY;
        }
        wanted = true;
        startForeground(1, buildNotification("Подключение"));
        requestConnect();
        return START_STICKY;
    }

    private void requestConnect() {
        executor.execute(this::connect);
    }

    private void connect() {
        stopConnection();
        if (!wanted || !store.isConfigured()) {
            publish("Сначала сохраните настройки");
            wanted = false;
            stopForeground(true);
            return;
        }
        final Config config;
        final java.util.List<ServerFailover.Attempt> attempts;
        try {
            config = buildConfig();
            attempts = ServerFailover.attempts(store.getServerHost(), store.getBackupHost(), store.getServerMode());
        } catch (Exception error) {
            wanted = false;
            publish("Настройки VPN: " + error.getMessage());
            stopForeground(true);
            return;
        }
        String error = "Нет соединения";
        for (ServerFailover.Attempt attempt : attempts) {
            TransportRelay.Kind kind = TransportRelay.Kind.valueOf(attempt.protocol().name());
            if (!wanted) {
                return;
            }
            String target = attempt.backup() ? "запасной" : "основной";
            publish("Подключение: " + target + " · " + kind.name());
            try {
                String port = kind == TransportRelay.Kind.QUIC ? store.getQuicPort() : store.getTlsPort();
                boolean tunnelUp = backend.getState(tunnel) == Tunnel.State.UP;
                long previous = tunnelUp ? latestHandshake() : 0;
                // The backend may report handshake time with one-second precision.
                long started = (System.currentTimeMillis() / 1000) * 1000;
                relay.start(this, kind, attempt.host(), attempt.tlsName(), port, store.getTransportPath());
                if (backend.getState(tunnel) != Tunnel.State.UP) {
                    backend.setState(tunnel, Tunnel.State.UP, config);
                }
                if (awaitHandshake(previous, started)) {
                    activeTransport = kind;
                    publish("Подключено: " + target + " · " + kind.name());
                    monitorSpeed(kind, target);
                    return;
                }
                error = "Сервер не отвечает";
            } catch (Exception exception) {
                error = exception.getClass().getSimpleName()
                        + (exception.getMessage() == null ? "" : ": " + exception.getMessage());
            }
            try {
                relay.close();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                break;
            }
        }
        stopConnection();
        wanted = false;
        publish(error);
        stopForeground(true);
    }

    private long latestHandshake() throws Exception {
        Statistics stats = backend.getStatistics(tunnel);
        long latest = 0;
        for (org.amnezia.awg.crypto.Key peer : stats.peers()) {
            Statistics.PeerStats sample = stats.peer(peer);
            if (sample != null) latest = Math.max(latest, sample.latestHandshakeEpochMillis());
        }
        return latest;
    }

    private boolean awaitHandshake(long previous, long started) throws Exception {
        for (int attempt = 0; attempt < 20 && wanted; attempt++) {
            Thread.sleep(500);
            if (!relay.isRunning()) {
                return false;
            }
            if (ServerFailover.freshHandshake(latestHandshake(), previous, started)) return true;
        }
        return false;
    }

    private void monitorSpeed(TransportRelay.Kind kind, String target) {
        Thread monitor = new Thread(() -> {
            long previousRx = 0;
            long previousTx = 0;
            long previousTime = System.nanoTime();
            long lastReceived = previousTime;
            long lowResponseSince = 0;
            while (wanted && activeTransport == kind && relay.isRunning()) {
                try {
                    Thread.sleep(1000);
                    Statistics statistics = backend.getStatistics(tunnel);
                    long now = System.nanoTime();
                    long rx = statistics.totalRx();
                    long tx = statistics.totalTx();
                    double seconds = (now - previousTime) / 1_000_000_000.0;
                    double rxSpeed = (rx - previousRx) / seconds;
                    double txSpeed = (tx - previousTx) / seconds;
                    if (rx > previousRx) {
                        lastReceived = now;
                    }
                    if (txSpeed > 1024 && rxSpeed < 1024) {
                        if (lowResponseSince == 0) {
                            lowResponseSince = now;
                        }
                    } else {
                        lowResponseSince = 0;
                    }
                    if (now - lastReceived > 10_000_000_000L
                            || lowResponseSince > 0 && now - lowResponseSince > 10_000_000_000L) {
                        publish("Соединение зависло, переподключаюсь");
                        executor.execute(VpnController.this::connect);
                        return;
                    }
                    String status = target + " · " + kind + "  ↓ " + formatSpeed(rxSpeed)
                            + "  ↑ " + formatSpeed(txSpeed);
                    publish(status);
                    previousRx = rx;
                    previousTx = tx;
                    previousTime = now;
                } catch (InterruptedException error) {
                    Thread.currentThread().interrupt();
                    return;
                } catch (Exception ignored) {
                    return;
                }
            }
        }, "vpn-speed");
        monitor.start();
    }

    private String formatSpeed(double bytesPerSecond) {
        if (bytesPerSecond >= 1024 * 1024) {
            return String.format(java.util.Locale.ROOT, "%.1f МБ/с", bytesPerSecond / (1024 * 1024));
        }
        if (bytesPerSecond >= 1024) {
            return String.format(java.util.Locale.ROOT, "%.1f КБ/с", bytesPerSecond / 1024);
        }
        return Math.max(0, Math.round(bytesPerSecond)) + " Б/с";
    }

    private Config buildConfig() throws Exception {
        String privateKey = store.getPrivateKey();
        String address = store.getAddress();
        String ipv6 = "fd00:77::" + address.split("/")[0].replace('.', ':') + "/128";
        ProfileStore.SplitSettings split = store.readSplitSettings();
        ConnectivityManager connectivity = getSystemService(ConnectivityManager.class);
        Network network = split.destinations.needsResolver() ? connectivity.getActiveNetwork() : null;
        if (split.destinations.needsResolver() && network == null) {
            throw new IllegalStateException("Нет сети для определения адресов сайтов");
        }
        SplitPolicy.Compiled policy = SplitPolicy.compile(split.appMode, split.apps, getPackageName(),
                split.destinations, network == null ? null : network::getAllByName);
        String text = "[Interface]\n"
                + "PrivateKey = " + privateKey + "\n"
                + "Address = " + address + ", " + ipv6 + "\n"
                + "DNS = " + DestinationRules.dnsServers() + "\n"
                + "MTU = 1280\n"
                + "Jc = 4\nJmin = 8\nJmax = 80\n"
                + "S1 = 32\nS2 = 32\nS3 = 0\nS4 = 0\n"
                + "H1 = 1\nH2 = 2\nH3 = 3\nH4 = 4\n"
                + policy.applications()
                + "\n[Peer]\n"
                + "PublicKey = " + store.getServerKey() + "\n"
                + "Endpoint = 127.0.0.1:51820\n"
                + "AllowedIPs = " + policy.allowedIps() + "\n"
                + "PersistentKeepalive = 5\n";
        try {
            return Config.parse(new ByteArrayInputStream(text.getBytes(StandardCharsets.UTF_8)));
        } catch (org.amnezia.awg.config.BadConfigException error) {
            throw new IllegalArgumentException("Параметр конфигурации: " + error.getLocation(), error);
        }
    }

    private void stopConnection() {
        activeTransport = null;
        try {
            backend.setState(tunnel, Tunnel.State.DOWN, null);
        } catch (Exception ignored) {
        }
        try {
            relay.close();
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
        }
    }

    private Notification buildNotification(String text) {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pending = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE);
        return new Notification.Builder(this, "vpn")
                .setContentTitle("Kawoll VPN")
                .setContentText(text)
                .setSmallIcon(R.drawable.ic_launcher)
                .setContentIntent(pending)
                .setOngoing(true)
                .build();
    }

    private void publish(String status) {
        Intent statusIntent = new Intent(ACTION_STATUS);
        statusIntent.setPackage(getPackageName());
        statusIntent.putExtra(EXTRA_STATUS, status);
        sendBroadcast(statusIntent);
        getSystemService(NotificationManager.class).notify(1, buildNotification(status));
    }

    @Override
    public void onDestroy() {
        wanted = false;
        stopConnection();
        executor.shutdownNow();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
