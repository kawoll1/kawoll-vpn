package main

import (
	"context"
	"crypto/x509"
	"flag"
	"log"
	"net"
	"os"
	"os/signal"
	"syscall"

	"protocol.local/quic-transport/relay"
)

func main() {
	server := flag.String("server", "", "TLS server address")
	serverName := flag.String("server-name", "", "TLS server name")
	listen := flag.String("listen", "127.0.0.1:51820", "local UDP listen address")
	caFile := flag.String("ca", "", "additional trusted CA certificate")
	path := flag.String("path", "/", "HTTP/2 stream path")
	flag.Parse()
	var rootCAs *x509.CertPool
	if *caFile != "" {
		contents, err := os.ReadFile(*caFile)
		if err != nil {
			log.Fatal(err)
		}
		rootCAs = x509.NewCertPool()
		if !rootCAs.AppendCertsFromPEM(contents) {
			log.Fatal("no CA certificates found")
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	client, err := relay.DialTLS(ctx, *server, *serverName, *path, rootCAs)
	if err != nil {
		log.Fatal(err)
	}
	defer client.Close()
	localAddress, err := net.ResolveUDPAddr("udp", *listen)
	if err != nil {
		log.Fatal(err)
	}
	local, err := net.ListenUDP("udp", localAddress)
	if err != nil {
		log.Fatal(err)
	}
	defer local.Close()
	relay.TuneUDP(local)
	go func() {
		<-ctx.Done()
		local.Close()
		client.Close()
	}()
	log.Printf("local VPN endpoint: %s", local.LocalAddr())
	peerChannel := make(chan *net.UDPAddr, 1)
	go func() {
		for {
			packet, err := client.Receive()
			if err != nil {
				if ctx.Err() == nil {
					log.Printf("receive failed: %v", err)
				}
				stop()
				return
			}
			select {
			case peer := <-peerChannel:
				peerChannel <- peer
				local.WriteToUDP(packet, peer)
			default:
			}
		}
	}()
	buffer := make([]byte, relay.MaxPacketSize)
	for {
		size, peer, err := local.ReadFromUDP(buffer)
		if err != nil {
			if ctx.Err() == nil {
				log.Fatal(err)
			}
			return
		}
		select {
		case peerChannel <- peer:
		default:
			<-peerChannel
			peerChannel <- peer
		}
		if err := client.Send(buffer[:size]); err != nil {
			log.Printf("send failed: %v", err)
			return
		}
	}
}
