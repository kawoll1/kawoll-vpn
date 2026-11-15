package main

import (
	"context"
	"crypto/tls"
	"flag"
	"log"
	"os"
	"os/signal"
	"syscall"

	"protocol.local/quic-transport/relay"
)

func main() {
	address := flag.String("listen", ":5443", "QUIC listen address")
	awgAddress := flag.String("awg", "127.0.0.1:51821", "local AmneziaWG address")
	certificateFile := flag.String("cert", "", "TLS certificate chain")
	keyFile := flag.String("key", "", "TLS private key")
	flag.Parse()
	certificate, err := tls.LoadX509KeyPair(*certificateFile, *keyFile)
	if err != nil {
		log.Fatalf("load TLS certificate: %v", err)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	server := relay.Server{AWGAddress: *awgAddress, MaxSessions: 4}
	log.Printf("QUIC relay listening on %s", *address)
	if err := server.ListenAndServe(ctx, *address, certificate); err != nil {
		log.Fatalf("QUIC relay: %v", err)
	}
}
