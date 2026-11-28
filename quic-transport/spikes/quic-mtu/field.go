package main

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"time"

	"github.com/quic-go/quic-go"
)

func field() error {
	mode := flag.String("mode", "local", "local, serve, or dial")
	addr := flag.String("addr", "127.0.0.1:0", "UDP address")
	certPath := flag.String("cert", "", "test certificate")
	keyPath := flag.String("key", "", "test private key (server only)")
	allowed := flag.String("peer", "", "allowed client IP")
	limited := flag.Bool("limited", false, "use 1280-byte packets")
	interval := flag.Duration("interval", 20*time.Second, "sample interval")
	samples := flag.Int("samples", 6, "number of samples")
	flag.Parse()
	if *mode == "local" {
		return local()
	}
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	defer cancel()
	cfg := &quic.Config{KeepAlivePeriod: 5 * time.Second}
	if *limited {
		cfg.InitialPacketSize = 1280
		cfg.DisablePathMTUDiscovery = true
	}
	tlsCfg := &tls.Config{NextProtos: []string{"mtu-test"}}
	const size = 2 << 20
	if *mode == "serve" {
		if net.ParseIP(*allowed) == nil {
			return fmt.Errorf("a single allowed peer IP is required")
		}
		pair, err := tls.LoadX509KeyPair(*certPath, *keyPath)
		if err != nil {
			return err
		}
		tlsCfg.Certificates = []tls.Certificate{pair}
		cfg.GetConfigForClient = func(info *quic.ClientInfo) (*quic.Config, error) {
			ip, _, err := net.SplitHostPort(info.RemoteAddr.String())
			if err != nil || !net.ParseIP(ip).Equal(net.ParseIP(*allowed)) {
				return nil, fmt.Errorf("unexpected client IP")
			}
			return cfg, nil
		}
		ln, err := quic.ListenAddr(*addr, tlsCfg, cfg)
		if err != nil {
			return err
		}
		defer ln.Close()
		fmt.Println(ln.Addr().(*net.UDPAddr).Port)
		conn, err := ln.Accept(ctx)
		if err != nil {
			return err
		}
		defer conn.CloseWithError(0, "")
		for i := 0; i < *samples; i++ {
			s, err := conn.AcceptStream(ctx)
			if err != nil {
				return err
			}
			if _, err := io.Copy(io.Discard, s); err != nil {
				return err
			}
			if _, err := io.CopyN(s, zeroes{}, size); err != nil {
				return err
			}
			if err := s.Close(); err != nil {
				return err
			}
			stats := conn.ConnectionStats()
			fmt.Printf("sample=%d sent=%d lost=%d cwnd=%d rtt=%s\n", i+1, stats.PacketsSent, stats.PacketsLost, stats.CongestionWindow, stats.SmoothedRTT.Round(time.Millisecond))
		}
		// Wait for the client to acknowledge receipt of the last response.
		_, err = conn.AcceptStream(ctx)
		if conn.Context().Err() != nil {
			return nil
		}
		return err
	}
	if *mode != "dial" {
		return fmt.Errorf("unexpected mode: %s", *mode)
	}
	pem, err := os.ReadFile(*certPath)
	if err != nil {
		return err
	}
	tlsCfg.RootCAs = x509.NewCertPool()
	if !tlsCfg.RootCAs.AppendCertsFromPEM(pem) {
		return fmt.Errorf("invalid test certificate")
	}
	tlsCfg.ServerName = "localhost"
	conn, err := quic.DialAddr(ctx, *addr, tlsCfg, cfg)
	if err != nil {
		return err
	}
	defer conn.CloseWithError(0, "")
	started := time.Now()
	for i := 0; i < *samples; i++ {
		sampleAt := started.Add(time.Duration(i) * *interval)
		if delay := time.Until(sampleAt); delay > 0 {
			time.Sleep(delay)
		}
		s, err := conn.OpenStreamSync(ctx)
		if err != nil {
			return err
		}
		begin := time.Now()
		if err := s.SetDeadline(begin.Add(8 * time.Second)); err != nil {
			return err
		}
		if _, err := s.Write([]byte{1}); err != nil {
			return err
		}
		if err := s.Close(); err != nil {
			return err
		}
		n, err := io.Copy(io.Discard, s)
		fmt.Printf("limited=%t age=%s bytes=%d elapsed=%s err=%v\n", *limited, begin.Sub(started).Round(time.Millisecond), n, time.Since(begin).Round(time.Millisecond), err)
		if err != nil || n != size {
			return fmt.Errorf("incomplete sample: %d bytes: %v", n, err)
		}
	}
	return nil
}
