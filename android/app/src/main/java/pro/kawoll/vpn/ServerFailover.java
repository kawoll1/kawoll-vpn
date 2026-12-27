package pro.kawoll.vpn;

import java.util.ArrayList;
import java.util.List;

final class ServerFailover {
    static final int AUTO = 0, PRIMARY = 1, BACKUP = 2;
    enum Protocol { QUIC, TLS }
    record Attempt(String host, String tlsName, Protocol protocol, boolean backup) {}

    static List<Attempt> attempts(String primary, String backup, int mode) {
        if (mode < AUTO || mode > BACKUP) throw new IllegalArgumentException("Неизвестный режим сервера");
        if (!backup.isEmpty() && !validIpv4(backup)) {
            throw new IllegalArgumentException("Введите IPv4-адрес запасного сервера без порта");
        }
        if (mode == BACKUP && backup.isEmpty()) throw new IllegalArgumentException("Укажите запасной сервер");
        List<Attempt> plan = new ArrayList<>();
        if (mode != BACKUP) for (Protocol p : Protocol.values()) plan.add(new Attempt(primary, primary, p, false));
        if (mode != PRIMARY && !backup.isEmpty() && !primary.equals(backup)) {
            for (Protocol p : Protocol.values()) plan.add(new Attempt(backup, primary, p, true));
        } else if (mode == BACKUP) {
            throw new IllegalArgumentException("Адреса основного и запасного серверов совпадают");
        }
        return plan;
    }

    private static boolean validIpv4(String host) {
        String[] parts = host.split("\\.", -1);
        if (parts.length != 4) return false;
        for (String part : parts) {
            if (!part.matches("0|[1-9][0-9]{0,2}") || Integer.parseInt(part) > 255) return false;
        }
        return true;
    }

    static boolean freshHandshake(long epoch, long previous, long started) {
        return epoch > previous && epoch >= started;
    }
}
