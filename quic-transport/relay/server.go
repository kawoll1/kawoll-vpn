package relay

import (
	"context"
	"crypto/tls"
	"errors"
	"io"
	"log"
	"net"
	"sync"
	"time"

	"github.com/quic-go/quic-go"
)

const ALPN = "protocol-vpn/1"

type Server struct {
	AWGAddress  string
	MaxSessions int
}

func (server Server) ListenAndServe(ctx context.Context, address string, certificate tls.Certificate) error {
	if server.MaxSessions <= 0 {
		server.MaxSessions = 4
	}
	listener, err := quic.ListenAddr(address, &tls.Config{
		Certificates: []tls.Certificate{certificate},
		MinVersion:   tls.VersionTLS13,
		NextProtos:   []string{ALPN},
	}, &quic.Config{MaxIdleTimeout: 90 * time.Second})
	if err != nil {
		return err
	}
	defer listener.Close()
	go func() {
		<-ctx.Done()
		listener.Close()
	}()
	sessions := make(chan struct{}, server.MaxSessions)
	for {
		connection, err := listener.Accept(ctx)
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
				server.serveConnection(ctx, connection)
			}()
		default:
			connection.CloseWithError(1, "session limit reached")
		}
	}
}

func (server Server) serveConnection(ctx context.Context, connection *quic.Conn) {
	defer connection.CloseWithError(0, "session closed")
	stream, err := connection.AcceptStream(ctx)
	if err != nil {
		return
	}
	defer stream.Close()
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
			if err := WritePacket(stream, buffer[:size]); err != nil {
				log.Printf("QUIC response write failed: %v", err)
				cancel()
				return
			}
		}
	}()
	for {
		packet, err := ReadPacket(stream)
		if err != nil {
			if !errors.Is(err, io.EOF) && sessionContext.Err() == nil {
				log.Printf("QUIC session ended: %v", err)
			}
			return
		}
		if _, err := local.Write(packet); err != nil {
			log.Printf("local AWG write failed: %v", err)
			return
		}
	}
}

type LockedWriter struct {
	Mutex  sync.Mutex
	Writer io.Writer
}

func (writer *LockedWriter) Write(packet []byte) (int, error) {
	writer.Mutex.Lock()
	defer writer.Mutex.Unlock()
	return writer.Writer.Write(packet)
}
