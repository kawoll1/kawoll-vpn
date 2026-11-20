package main

import (
	"context"
	"crypto/tls"
	"flag"
	"log"
	"os"
	"os/signal"
	"strings"
	"syscall"

	"protocol.local/quic-transport/relay"
)

func main() {
	address := flag.String("listen", ":443", "TLS listen address")
	awgAddress := flag.String("awg", "127.0.0.1:51821", "local AmneziaWG address")
	certificateFile := flag.String("cert", "", "TLS certificate chain")
	keyFile := flag.String("key", "", "TLS private key")
	pathFile := flag.String("path-file", "", "file containing the secret HTTP stream path")
	flag.Parse()
	certificate, err := tls.LoadX509KeyPair(*certificateFile, *keyFile)
	if err != nil {
		log.Fatalf("load TLS certificate: %v", err)
	}
	path := "/"
	if *pathFile != "" {
		contents, err := os.ReadFile(*pathFile)
		if err != nil {
			log.Fatalf("read HTTP path: %v", err)
		}
		path = strings.TrimSpace(string(contents))
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	server := relay.Server{AWGAddress: *awgAddress, MaxSessions: 11, Path: path}
	log.Printf("TLS relay listening on %s", *address)
	if err := server.ListenAndServeTLS(ctx, *address, certificate); err != nil {
		log.Fatalf("TLS relay: %v", err)
	}
}
