package relay

import (
	"net/netip"
	"sync"
	"testing"
)

func TestLocalPeerConcurrentUpdates(t *testing.T) {
	var peer LocalPeer
	if peer.Load().IsValid() {
		t.Fatal("unexpected peer before first packet")
	}
	addresses := []netip.AddrPort{netip.MustParseAddrPort("127.0.0.1:1234"), netip.MustParseAddrPort("[::1]:4321")}
	var wg sync.WaitGroup
	for _, addr := range addresses {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := 0; i < 10000; i++ {
				peer.Store(addr)
				got := peer.Load()
				if got != addresses[0] && got != addresses[1] {
					t.Errorf("invalid peer: %v", got)
					return
				}
			}
		}()
	}
	wg.Wait()
	peer.Store(addresses[0])
	if peer.Load() != addresses[0] {
		t.Fatal("latest address not retained")
	}
}
