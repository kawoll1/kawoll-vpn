package relay

import "testing"

func TestRelayQUICPacketSize(t *testing.T) {
	for _, client := range []bool{false, true} {
		config := relayQUICConfig(client)
		if config.InitialPacketSize != 1280 || !config.DisablePathMTUDiscovery {
			t.Errorf("client=%t: want packet size 1280 without MTU probing, got %d (probing disabled=%t)", client, config.InitialPacketSize, config.DisablePathMTUDiscovery)
		}
	}
}
