package pro.kawoll.vpn;

import java.util.List;

public final class ServerFailoverTest {
    public static void main(String[] args) throws Exception {
        check(ServerFailover.attempts("vpn.example.org", "", 0).size() == 2);
        var plan = ServerFailover.attempts("vpn.example.org", "192.0.2.1", 0);
        check(plan.stream().map(a -> a.host() + ":" + a.protocol()).toList().equals(List.of(
                "vpn.example.org:QUIC", "vpn.example.org:TLS", "192.0.2.1:QUIC", "192.0.2.1:TLS")));
        check(plan.stream().allMatch(a -> a.tlsName().equals("vpn.example.org")));
        check(ServerFailover.attempts("vpn.example.org", "192.0.2.1", 1).size() == 2);
        check(ServerFailover.attempts("vpn.example.org", "192.0.2.1", 2).stream().allMatch(ServerFailover.Attempt::backup));
        for (String invalid : List.of("192.0.2.256", "192.000.2.1", "192.0.2.1:443", "backup.example.org")) {
            try { ServerFailover.attempts("vpn.example.org", invalid, 0); throw new AssertionError(invalid); }
            catch (IllegalArgumentException expected) { }
        }
        check(!ServerFailover.freshHandshake(10, 10, 9));
        check(!ServerFailover.freshHandshake(9, 10, 11));
        check(ServerFailover.freshHandshake(11, 10, 11));
    }
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
}
