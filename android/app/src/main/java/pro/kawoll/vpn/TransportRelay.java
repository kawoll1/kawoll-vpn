package pro.kawoll.vpn;

import android.content.Context;

import java.io.File;
import java.util.concurrent.TimeUnit;

final class TransportRelay {
    enum Kind {
        QUIC("libquicrelay.so"),
        TLS("libtlsrelay.so");

        final String binary;

        Kind(String binary) {
            this.binary = binary;
        }
    }

    private Process process;

    void start(Context context, Kind kind, String serverHost, String tlsName, String port, String path) throws Exception {
        close();
        File executable = new File(context.getApplicationInfo().nativeLibraryDir, kind.binary);
        if (!executable.isFile()) {
            throw new IllegalStateException("Транспортный модуль не установлен");
        }
        process = new ProcessBuilder(executable.getAbsolutePath(),
                "-server", serverHost + ":" + port,
                "-server-name", tlsName,
                "-path", path,
                "-listen", "127.0.0.1:51820")
                .redirectErrorStream(true)
                .start();
        Thread.sleep(500);
        if (!process.isAlive()) {
            java.io.ByteArrayOutputStream output = new java.io.ByteArrayOutputStream();
            byte[] buffer = new byte[4096];
            int count;
            while ((count = process.getInputStream().read(buffer)) != -1) {
                output.write(buffer, 0, count);
            }
            String details = output.toString("UTF-8").trim();
            throw new IllegalStateException(details.isEmpty() ? "Транспорт не запустился" : details);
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
