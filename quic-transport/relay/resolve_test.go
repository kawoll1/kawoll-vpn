package relay

import (
	"strings"
	"testing"
)

func TestResolveOnceKeepsIPLiteral(t *testing.T) {
	for _, address := range []string{"1.2.3.4:443", "[::1]:443", "127.0.0.1:51820"} {
		got, err := ResolveOnce(address)
		if err != nil {
			t.Fatalf("ResolveOnce(%q): %v", address, err)
		}
		if got != address {
			t.Fatalf("ResolveOnce(%q) = %q, want unchanged", address, got)
		}
	}
}

func TestResolveOnceRejectsBadAddress(t *testing.T) {
	if _, err := ResolveOnce("no-port"); err == nil {
		t.Fatal("ResolveOnce(\"no-port\") should fail on missing port")
	}
}

func TestResolveOnceResolvesLocalhost(t *testing.T) {
	got, err := ResolveOnce("localhost:443")
	if err != nil {
		t.Skipf("DNS unavailable in test environment: %v", err)
	}
	if !strings.HasSuffix(got, ":443") {
		t.Fatalf("ResolveOnce(localhost:443) = %q, want host:443", got)
	}
	if strings.HasPrefix(got, "localhost:") {
		t.Fatalf("ResolveOnce(localhost:443) = %q, host not replaced by IP", got)
	}
}
