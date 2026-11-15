package pro.kawoll.vpn;

import org.amnezia.awg.backend.TunnelActionHandler;

import java.util.Collection;

final class NoopTunnelActionHandler implements TunnelActionHandler {
    @Override
    public void runPreUp(Collection<String> scripts) {
    }

    @Override
    public void runPostUp(Collection<String> scripts) {
    }

    @Override
    public void runPreDown(Collection<String> scripts) {
    }

    @Override
    public void runPostDown(Collection<String> scripts) {
    }
}
