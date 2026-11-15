package relay

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"time"

	"github.com/quic-go/quic-go"
)

type Client struct {
	connection *quic.Conn
	stream     *quic.Stream
}

func Dial(ctx context.Context, address, serverName string, rootCAs *x509.CertPool) (*Client, error) {
	connection, err := quic.DialAddr(ctx, address, &tls.Config{
		ServerName: serverName,
		RootCAs:    rootCAs,
		MinVersion: tls.VersionTLS13,
		NextProtos: []string{ALPN},
	}, &quic.Config{
		MaxIdleTimeout:  90 * time.Second,
		KeepAlivePeriod: 25 * time.Second,
	})
	if err != nil {
		return nil, fmt.Errorf("QUIC dial: %w", err)
	}
	stream, err := connection.OpenStreamSync(ctx)
	if err != nil {
		connection.CloseWithError(0, "stream failed")
		return nil, fmt.Errorf("open QUIC stream: %w", err)
	}
	return &Client{connection: connection, stream: stream}, nil
}

func (client *Client) Send(packet []byte) error {
	return WritePacket(client.stream, packet)
}

func (client *Client) Receive() ([]byte, error) {
	return ReadPacket(client.stream)
}

func (client *Client) Close() error {
	client.stream.Close()
	return client.connection.CloseWithError(0, "client closed")
}
