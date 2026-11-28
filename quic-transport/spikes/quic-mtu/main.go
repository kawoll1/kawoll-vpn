// Local-only QUIC packet-size comparison. No VPN interfaces or remote endpoints.
package main

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"io"
	"log"
	"math/big"
	"net"
	"sync/atomic"
	"time"

	"github.com/quic-go/quic-go"
)

const ceiling = 1350

func main() {
	if err := field(); err != nil {
		log.Fatal(err)
	}
}

func local() error {
	pub, key, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		log.Fatal(err)
	}
	now := time.Now()
	cert := &x509.Certificate{SerialNumber: big.NewInt(1), DNSNames: []string{"localhost"}, NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour)}
	der, err := x509.CreateCertificate(rand.Reader, cert, cert, pub, key)
	if err != nil {
		log.Fatal(err)
	}
	leaf, err := x509.ParseCertificate(der)
	if err != nil {
		log.Fatal(err)
	}
	roots := x509.NewCertPool()
	roots.AddCert(leaf)
	serverTLS := &tls.Config{Certificates: []tls.Certificate{{Certificate: [][]byte{der}, PrivateKey: key}}, NextProtos: []string{"mtu-test"}}
	clientTLS := &tls.Config{RootCAs: roots, ServerName: "localhost", NextProtos: []string{"mtu-test"}}
	for _, limited := range []bool{false, true} {
		if err := run(limited, serverTLS, clientTLS); err != nil {
			return err
		}
	}
	return nil
}

type stats struct{ max, drops atomic.Int64 }

func (s *stats) forward(src, dst *net.UDPConn, sameSocket bool) {
	buf := make([]byte, 65536)
	for {
		n, addr, err := src.ReadFromUDP(buf)
		if err != nil {
			return
		}
		if int64(n) > s.max.Load() {
			s.max.Store(int64(n))
		}
		if n > ceiling {
			s.drops.Add(1)
			continue
		}
		if sameSocket {
			// Each direction has one reader; the reply path uses the client address.
			go s.reply(dst, src, addr)
			sameSocket = false
		}
		if _, err := dst.Write(buf[:n]); err != nil {
			return
		}
	}
}

func (s *stats) reply(src, dst *net.UDPConn, addr *net.UDPAddr) {
	buf := make([]byte, 65536)
	for {
		n, err := src.Read(buf)
		if err != nil {
			return
		}
		if int64(n) > s.max.Load() {
			s.max.Store(int64(n))
		}
		if n > ceiling {
			s.drops.Add(1)
			continue
		}
		if _, err := dst.WriteToUDP(buf[:n], addr); err != nil {
			return
		}
	}
}

type zeroes struct{}

func (zeroes) Read(p []byte) (int, error) { clear(p); return len(p), nil }

func run(limited bool, serverTLS, clientTLS *tls.Config) error {
	ctx, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	config := &quic.Config{}
	if limited {
		config.InitialPacketSize = 1280
		config.DisablePathMTUDiscovery = true
	}
	listener, err := quic.ListenAddr("127.0.0.1:0", serverTLS, config.Clone())
	if err != nil {
		return err
	}
	defer listener.Close()
	front, err := net.ListenUDP("udp4", &net.UDPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		return err
	}
	defer front.Close()
	back, err := net.DialUDP("udp4", nil, listener.Addr().(*net.UDPAddr))
	if err != nil {
		return err
	}
	defer back.Close()
	var packets stats
	go packets.forward(front, back, true)
	const size = 4 << 20
	go func() {
		conn, err := listener.Accept(ctx)
		if err != nil {
			return
		}
		stream, err := conn.AcceptStream(ctx)
		if err != nil {
			return
		}
		defer stream.Close()
		if _, err := io.Copy(io.Discard, stream); err != nil {
			return
		}
		_, _ = io.CopyN(stream, zeroes{}, size)
	}()
	conn, err := quic.DialAddr(ctx, front.LocalAddr().String(), clientTLS, config.Clone())
	if err != nil {
		return err
	}
	defer conn.CloseWithError(0, "")
	stream, err := conn.OpenStreamSync(ctx)
	if err != nil {
		return err
	}
	deadline, _ := ctx.Deadline()
	if err := stream.SetDeadline(deadline); err != nil {
		return err
	}
	start := time.Now()
	if _, err := io.CopyN(stream, zeroes{}, size); err != nil {
		return err
	}
	if err := stream.Close(); err != nil {
		return err
	}
	n, err := io.Copy(io.Discard, stream)
	fmt.Printf("limited=%t udp_ceiling=%d max_udp_payload=%d dropped=%d received=%d elapsed=%s\n", limited, ceiling, packets.max.Load(), packets.drops.Load(), n, time.Since(start).Round(time.Millisecond))
	if err != nil {
		return err
	}
	if n != size {
		return fmt.Errorf("incomplete reply: %d", n)
	}
	if limited && (packets.max.Load() > 1280 || packets.drops.Load() != 0) {
		return fmt.Errorf("limited QUIC exceeded the packet cap")
	}
	return nil
}
