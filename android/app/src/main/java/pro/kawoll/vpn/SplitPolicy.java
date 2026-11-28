package pro.kawoll.vpn;

import java.util.Set;
import java.util.TreeSet;

final class SplitPolicy {
    private SplitPolicy() {}

    record Compiled(String applications, String allowedIps) {}

    static Compiled compile(int mode, Set<String> selected, String vpnPackage,
                            DestinationRules destinations, DestinationRules.Resolver resolver) {
        return new Compiled(applications(mode, selected, vpnPackage),
                String.join(", ", destinations.routes(resolver)));
    }

    static String applications(int mode, Set<String> selected, String vpnPackage) {
        if (mode < 0 || mode > 2) throw new IllegalArgumentException("Недопустимый режим приложений");
        Set<String> packages = new TreeSet<>();
        if (mode != 0) packages.addAll(selected);
        packages.remove(vpnPackage);
        if (mode == 1 && packages.isEmpty()) {
            throw new IllegalArgumentException("Выберите приложения для VPN");
        }
        // The transport relay runs under the same UID as the VPN app.
        if (mode != 1) packages.add(vpnPackage);
        for (String name : packages) {
            if (!name.matches("[A-Za-z][A-Za-z0-9_]*(?:\\.[A-Za-z][A-Za-z0-9_]*)*")) {
                throw new IllegalArgumentException("Недопустимое имя пакета в списке приложений");
            }
        }
        return (mode == 1 ? "IncludedApplications = " : "ExcludedApplications = ")
                + String.join(", ", packages) + "\n";
    }
}
