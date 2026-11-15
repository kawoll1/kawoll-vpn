package pro.kawoll.vpn;

import android.content.Context;

import java.io.File;
import java.util.concurrent.TimeUnit;

final class TransportRelay {
    enum Kind {
        QUIC("libquicrelay.so", "5443"),
        TLS("libtlsrelay.so", "9443");

        final String binary;
        final String port;

        Kind(String binary, String port) {
            this.binary = binary;
            this.port = port;
        }
    }

    private Process process;

    void start(Context context, Kind kind) throws Exception {
        close();
        File executable = new File(context.getApplicationInfo().nativeLibraryDir, kind.binary);
        if (!executable.isFile()) {
            throw new IllegalStateException("Транспортный модуль не установлен");
        }
        process = new ProcessBuilder(executable.getAbsolutePath(),
                "-server", "vpn.kawoll.pro:" + kind.port,
                "-server-name", "vpn.kawoll.pro",
                "-listen", "127.0.0.1:51820")
                .redirectErrorStream(true)
                .redirectOutput(ProcessBuilder.Redirect.to(new File("/dev/null")))
                .start();
        Thread.sleep(500);
        if (!process.isAlive()) {
            throw new IllegalStateException("Транспорт не запустился");
        }
    }

    boolean isRunning() {
        return process != null && process.isAlive();
    }

    void close() throws InterruptedException {
        if (process == null) {
            return;
        }
        process.destroy();
        if (!process.waitFor(500, TimeUnit.MILLISECONDS)) {
            process.destroyForcibly();
        }
        process = null;
    }
}
