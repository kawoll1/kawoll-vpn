package pro.kawoll.vpn;

final class UpdatePolicy {
    private static final String CHANNEL = "0\\.7\\.(0|[1-9][0-9]{0,7})";

    private UpdatePolicy() {}

    static boolean newer(String tag, String installed) {
        if (!tag.matches("v" + CHANNEL) || !installed.matches(CHANNEL)) return false;
        return Integer.parseInt(tag.substring(5)) > Integer.parseInt(installed.substring(4));
    }

    static boolean matchesAsset(String tag, String asset) {
        return tag.matches("v" + CHANNEL) && asset.equals("KawollVPN-" + tag.substring(1) + "-debug.apk");
    }
}
