package pro.kawoll.vpn;

import java.net.IDN;
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

final class DestinationRules {
    static final int OFF = 0;
    static final int INCLUDE = 1;
    static final int EXCLUDE = 2;
    private static final int MAX_INPUT = 32768;
    private static final int MAX_RULES = 512;
    private static final int MAX_ROUTES = 1024;
    private static final List<String> DNS = Arrays.asList("1.1.1.1", "1.0.0.1");
    private final int mode;
    private final List<Prefix> literals = new ArrayList<>();
    private final Set<String> domains = new LinkedHashSet<>();

    interface Resolver {
        InetAddress[] lookup(String host) throws UnknownHostException;
    }

    private DestinationRules(int mode) {
        this.mode = mode;
    }

    static String dnsServers() {
        return String.join(", ", DNS);
    }

    static DestinationRules parse(int mode, String text) {
        DestinationRules rules = new DestinationRules(mode);
        if (mode == OFF) return rules;
        if (mode != INCLUDE && mode != EXCLUDE) {
            throw new IllegalArgumentException("Недопустимый режим маршрутов сайтов/IP");
        }
        if (text.length() > MAX_INPUT) throw limit();
        String[] lines = text.split("[,\\s]+");
        int count = 0;
        for (String token : lines) {
            if (token.isEmpty()) continue;
            if (++count > MAX_RULES) throw limit();
            try {
                if (token.indexOf(':') >= 0 || token.indexOf('/') >= 0 || token.matches("[0-9.]+")) {
                    rules.literals.add(Prefix.parse(token));
                } else {
                    String domain = IDN.toASCII(token, IDN.USE_STD3_ASCII_RULES).toLowerCase(Locale.ROOT);
                    if (domain.endsWith(".")) domain = domain.substring(0, domain.length() - 1);
                    if (domain.length() > 253 || !domain.matches("(?:[a-z0-9-]+\\.)+[a-z0-9-]*[a-z][a-z0-9-]*")) {
                        throw new IllegalArgumentException();
                    }
                    rules.domains.add(domain + "."); // Absolute DNS name, no search suffixes.
                }
            } catch (IllegalArgumentException error) {
                throw new IllegalArgumentException("Проверьте адрес, маску или домен в правиле №" + count);
            }
        }
        if (count == 0) throw new IllegalArgumentException("Добавьте хотя бы один домен, IP или подсеть");
        return rules;
    }

    boolean needsResolver() {
        return !domains.isEmpty();
    }

    // Also used when saving: syntax and literal-only constraints before any network access.
    void validate() {
        if (mode != OFF) buildRoutes(literals);
    }

    List<String> routes(Resolver resolver) {
        if (mode == OFF) return Arrays.asList("0.0.0.0/0", "::/0");
        List<Prefix> prefixes = new ArrayList<>(literals);
        int answers = 0;
        for (String domain : domains) {
            InetAddress[] addresses;
            try {
                addresses = resolver.lookup(domain);
            } catch (UnknownHostException e) {
                throw new IllegalArgumentException("Не удалось разрешить один из доменов правил");
            }
            if (addresses.length == 0) {
                throw new IllegalArgumentException("Не удалось разрешить один из доменов правил");
            }
            for (InetAddress address : addresses) {
                if (++answers > MAX_ROUTES) throw limit();
                byte[] bytes = address.getAddress();
                prefixes.add(new Prefix(bytes, bytes.length * 8));
            }
        }
        return buildRoutes(prefixes);
    }

    private List<String> buildRoutes(List<Prefix> prefixes) {
        Node v4 = new Node();
        Node v6 = new Node();
        for (Prefix prefix : prefixes) {
            (prefix.bytes.length == 4 ? v4 : v6).insert(prefix, 0);
        }
        for (String server : DNS) {
            Prefix dns = Prefix.parse(server);
            if (mode == INCLUDE) {
                v4.insert(dns, 0);
            } else if (v4.contains(dns)) {
                throw new IllegalArgumentException("Нельзя исключать адреса DNS VPN: " + dnsServers());
            }
        }
        List<String> result = new ArrayList<>();
        collect(v4, new byte[4], 0, mode == EXCLUDE, result);
        collect(v6, new byte[16], 0, mode == EXCLUDE, result);
        return result;
    }

    private static void collect(Node node, byte[] bytes, int depth, boolean complement, List<String> out) {
        if (node == null || node.full) {
            if ((node == null) != complement) return;
            // GoBackend 2.3.7 treats even one /0 as a default-route configuration.
            // Encode a whole family as two /1 routes in split mode.
            if (depth == 0) {
                collect(node, bytes, 1, complement, out);
                bytes[0] = (byte) 128;
                collect(node, bytes, 1, complement, out);
                return;
            }
            if (out.size() >= MAX_ROUTES) throw limit();
            out.add(new Prefix(bytes, depth).toString());
            return;
        }
        collect(node.zero, bytes, depth + 1, complement, out);
        int i = depth / 8;
        int mask = 128 >> (depth % 8);
        byte old = bytes[i];
        bytes[i] |= mask;
        collect(node.one, bytes, depth + 1, complement, out);
        bytes[i] = old;
    }

    private static IllegalArgumentException limit() {
        return new IllegalArgumentException("Слишком много правил или маршрутов сайтов/IP");
    }

    private static final class Node {
        boolean full;
        Node zero;
        Node one;

        void insert(Prefix prefix, int depth) {
            if (full) return;
            if (depth == prefix.length) {
                full = true;
            } else if (prefix.bit(depth)) {
                if (one == null) one = new Node();
                one.insert(prefix, depth + 1);
            } else {
                if (zero == null) zero = new Node();
                zero.insert(prefix, depth + 1);
            }
            if (full || (zero != null && zero.full && one != null && one.full)) {
                full = true;
                zero = one = null;
            }
        }

        boolean contains(Prefix host) {
            Node node = this;
            for (int depth = 0; node != null; depth++) {
                if (node.full) return true;
                node = host.bit(depth) ? node.one : node.zero;
            }
            return false;
        }
    }

    private static final class Prefix {
        final byte[] bytes;
        final int length;

        Prefix(byte[] address, int length) {
            this.bytes = address.clone();
            this.length = length;
            for (int i = length; i < bytes.length * 8; i++) {
                bytes[i / 8] &= ~(128 >> (i % 8));
            }
        }

        boolean bit(int depth) {
            return (bytes[depth / 8] & (128 >> (depth % 8))) != 0;
        }

        static Prefix parse(String token) {
            String[] parts = token.split("/", -1);
            String address = parts[0];
            byte[] bytes;
            if (address.indexOf(':') >= 0) {
                // Numeric IPv6 only: no hostname resolution, brackets, zones or mapped IPv4.
                if (!address.matches("[0-9A-Fa-f:.]+")) throw new IllegalArgumentException();
                try {
                    bytes = InetAddress.getByName(address).getAddress();
                } catch (UnknownHostException e) {
                    throw new IllegalArgumentException();
                }
                if (bytes.length != 16) throw new IllegalArgumentException();
            } else {
                String[] octets = address.split("\\.", -1);
                if (octets.length != 4) throw new IllegalArgumentException();
                bytes = new byte[4];
                for (int i = 0; i < 4; i++) {
                    if (!octets[i].matches("0|[1-9][0-9]{0,2}")) throw new IllegalArgumentException();
                    int octet = Integer.parseInt(octets[i]);
                    if (octet > 255) throw new IllegalArgumentException();
                    bytes[i] = (byte) octet;
                }
            }
            int bits = bytes.length * 8;
            if (parts.length == 1) return new Prefix(bytes, bits);
            if (parts.length != 2 || !parts[1].matches("0|[1-9][0-9]{0,2}")) throw new IllegalArgumentException();
            int length = Integer.parseInt(parts[1]);
            if (length > bits) throw new IllegalArgumentException();
            return new Prefix(bytes, length);
        }

        @Override
        public String toString() {
            try {
                return InetAddress.getByAddress(bytes).getHostAddress() + "/" + length;
            } catch (UnknownHostException impossible) {
                throw new AssertionError(impossible);
            }
        }
    }
}
