package relay

import (
	"net/netip"
	"sync"
)

// LocalPeer stores the latest local UDP sender without a blocking channel
// handoff between the two forwarding directions.
type LocalPeer struct {
	mu   sync.Mutex
	addr netip.AddrPort
}

func (p *LocalPeer) Store(addr netip.AddrPort) {
	p.mu.Lock()
	p.addr = addr
	p.mu.Unlock()
}

func (p *LocalPeer) Load() netip.AddrPort {
	p.mu.Lock()
	defer p.mu.Unlock()
	return p.addr
}
