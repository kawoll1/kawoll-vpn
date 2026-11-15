package pro.kawoll.vpn;

import org.amnezia.awg.backend.Tunnel;

final class AppTunnel implements Tunnel {
    @Override
    public String getName() {
        return "kawoll";
    }

    @Override
    public void onStateChange(State newState) {
    }

    @Override
    public Boolean isIpv4ResolutionPreferred() {
        return true;
    }

    @Override
    public Boolean isMetered() {
        return false;
    }
}
