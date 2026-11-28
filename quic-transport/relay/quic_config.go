package relay

import (
	"time"

	"github.com/quic-go/quic-go"
)

func relayQUICConfig(client bool) *quic.Config {
	// Cap both senders independently; probing larger packets caused loss on
	// paths with a smaller MTU. This is the outer QUIC UDP payload size.
	config := &quic.Config{
		MaxIdleTimeout:          90 * time.Second,
		InitialPacketSize:       1280,
		DisablePathMTUDiscovery: true,
	}
	if client {
		// Keep UDP mappings alive on mobile networks.
		config.KeepAlivePeriod = 10 * time.Second
	}
	return config
}
