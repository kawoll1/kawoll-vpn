package pro.kawoll.vpn;

public final class UpdatePolicyTest {
    public static void main(String[] args) {
        check(UpdatePolicy.newer("v0.7.10", "0.7.9"));
        check(!UpdatePolicy.newer("v0.7.5", "0.7.6"));
        check(!UpdatePolicy.newer("v0.7.6", "0.7.6"));
        check(!UpdatePolicy.newer("v0.8.5.3", "0.7.6"));
        check(!UpdatePolicy.newer("v0.7.7-rc1", "0.7.6"));
        check(UpdatePolicy.matchesAsset("v0.7.10", "KawollVPN-0.7.10-debug.apk"));
        check(!UpdatePolicy.matchesAsset("v0.7.10", "KawollVPN-0.7.11-debug.apk"));
    }
    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
}
