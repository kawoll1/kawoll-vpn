package relay

import (
	"context"
	"fmt"
	"net"
)

// ResolveOnce resolves the host part of address once and returns host:port
// with the host replaced by an IP literal. The relay client must not depend on
// system DNS after the tunnel is up: once awg-quick installs its default route
// and resolvectl points DNS into the tunnel, a re-dial by name would deadlock,
// because the relay is the only path to that DNS server. Resolve before the
// tunnel comes up and reuse the result for every reconnect.
func ResolveOnce(address string) (string, error) {
	host, port, err := net.SplitHostPort(address)
	if err != nil {
		return "", err
	}
	if ip := net.ParseIP(host); ip != nil {
		return address, nil
	}
	ips, err := net.DefaultResolver.LookupNetIP(context.Background(), "ip", host)
	if err != nil {
		return "", fmt.Errorf("resolve %s: %w", host, err)
	}
	for _, ip := range ips {
		if ip.Is4() || ip.Is6() {
			return net.JoinHostPort(ip.String(), port), nil
		}
	}
	return "", fmt.Errorf("resolve %s: no usable address", host)
}
