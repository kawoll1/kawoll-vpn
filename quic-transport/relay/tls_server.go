package relay

import (
	"context"
	"crypto/tls"
	"errors"
	"io"
	"log"
	"net"
	"time"
)

func (server Server) ListenAndServeTLS(ctx context.Context, address string, certificate tls.Certificate) error {
	if server.MaxSessions <= 0 {
		server.MaxSessions = 4
	}
	listenConfig := net.ListenConfig{KeepAlive: 30 * time.Second}
	tcpListener, err := listenConfig.Listen(ctx, "tcp", address)
	if err != nil {
		return err
	}
	listener := tls.NewListener(tcpListener, &tls.Config{
		Certificates: []tls.Certificate{certificate},
		MinVersion:   tls.VersionTLS13,
		NextProtos:   []string{ALPN},
	})
	defer listener.Close()
	go func() {
		<-ctx.Done()
		listener.Close()
	}()
	sessions := make(chan struct{}, server.MaxSessions)
	for {
		connection, err := listener.Accept()
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return err
		}
		select {
		case sessions <- struct{}{}:
			go func() {
				defer func() { <-sessions }()
				defer connection.Close()
				tlsConnection := connection.(*tls.Conn)
				handshakeContext, cancel := context.WithTimeout(ctx, 10*time.Second)
				err := tlsConnection.HandshakeContext(handshakeContext)
				cancel()
				if err != nil {
					return
				}
				server.serveTLSConnection(ctx, tlsConnection)
			}()
		default:
			connection.Close()
		}
	}
}

func (server Server) serveTLSConnection(ctx context.Context, connection *tls.Conn) {
	local, err := net.Dial("udp", server.AWGAddress)
	if err != nil {
		log.Printf("local AmneziaWG connection failed: %v", err)
		return
	}
	defer local.Close()
	sessionContext, cancel := context.WithCancel(ctx)
	defer cancel()
	go func() {
		buffer := make([]byte, MaxPacketSize)
		for {
			if err := local.SetReadDeadline(time.Now().Add(time.Second)); err != nil {
				cancel()
				return
			}
			size, err := local.Read(buffer)
			if err != nil {
				if timeout, ok := err.(net.Error); ok && timeout.Timeout() {
					select {
					case <-sessionContext.Done():
						return
					default:
						continue
					}
				}
				cancel()
				return
			}
			if err := connection.SetWriteDeadline(time.Now().Add(30 * time.Second)); err != nil {
				cancel()
				return
			}
			if err := WritePacket(connection, buffer[:size]); err != nil {
				if sessionContext.Err() == nil {
					log.Printf("TLS response write failed: %v", err)
				}
				cancel()
				return
			}
		}
	}()
	for {
		if err := connection.SetReadDeadline(time.Now().Add(90 * time.Second)); err != nil {
			return
		}
		packet, err := ReadPacket(connection)
		if err != nil {
			if !errors.Is(err, io.EOF) && sessionContext.Err() == nil {
				log.Printf("TLS session ended: %v", err)
			}
			return
		}
		if _, err := local.Write(packet); err != nil {
			log.Printf("local AWG write failed: %v", err)
			return
		}
	}
}
