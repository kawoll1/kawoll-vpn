package pro.kawoll.vpn;

import java.net.InetAddress;
import java.util.List;
import java.util.Set;

public final class DestinationRulesTest {
    public static void main(String[] args) throws Exception {
        var rules = DestinationRules.parse(DestinationRules.INCLUDE, "192.0.2.65/26\n2001:db8::7");
        var routes = rules.routes(host -> { throw new AssertionError("IP literal triggered DNS"); });
        check(contains(routes, "192.0.2.127"), "IPv4 CIDR was not normalized");
        check(!contains(routes, "192.0.2.128"), "include expanded beyond CIDR");
        check(contains(routes, "2001:db8::7") && !contains(routes, "2001:db8::8"), "IPv6 host route");
        check(contains(routes, "1.1.1.1") && contains(routes, "1.0.0.1"), "VPN DNS routes missing");
        rejects(() -> DestinationRules.parse(DestinationRules.INCLUDE, " \n\t"));
        for (int appMode = 0; appMode <= 2; appMode++) {
            for (int siteMode = 0; siteMode <= 2; siteMode++) {
                var policy = SplitPolicy.compile(appMode, Set.of("org.example.app"), "org.example.vpn",
                        DestinationRules.parse(siteMode, "2001:db8::7"), null);
                check(policy.applications().contains("org.example.app") == (appMode != 0), "stale app selection or missing selection");
                check(policy.applications().startsWith(appMode == 1 ? "IncludedApplications" : "ExcludedApplications"), "app mode");
                check(policy.applications().contains("org.example.vpn") == (appMode != 1), "relay owner must stay outside VPN");
                routes = List.of(policy.allowedIps().split(", "));
                check(contains(routes, "2001:db8::7") == (siteMode != 2), "site mode composition");
            }
        }
        rejects(() -> SplitPolicy.applications(1, Set.of(), "org.example.vpn"));
        rejects(() -> SplitPolicy.applications(1, Set.of("org.example.vpn"), "org.example.vpn"));
        rejects(() -> SplitPolicy.applications(2, Set.of("bad\nAllowedIPs"), "org.example.vpn"));
        System.out.println("PASS include mode, DNS and app/site composition");
    }

    static boolean contains(List<String> routes, String literal) throws Exception {
        byte[] address = InetAddress.getByName(literal).getAddress();
        for (String route : routes) {
            String[] parts = route.split("/");
            byte[] network = InetAddress.getByName(parts[0]).getAddress();
            if (address.length != network.length) continue;
            int prefix = Integer.parseInt(parts[1]);
            boolean match = true;
            for (int bit = 0; bit < prefix; bit++) {
                if (((address[bit / 8] ^ network[bit / 8]) & (128 >> (bit % 8))) != 0) {
                    match = false;
                    break;
                }
            }
            if (match) return true;
        }
        return false;
    }

    static void check(boolean condition, String message) {
        if (!condition) throw new AssertionError(message);
    }

    static void rejects(Checked action) throws Exception {
        try {
            action.run();
        } catch (IllegalArgumentException expected) {
            return;
        }
        throw new AssertionError("Invalid settings were accepted");
    }

    interface Checked { void run() throws Exception; }
}
