package relay

import (
	"context"
	"crypto/tls"
	"crypto/x509"
	"fmt"
	"net"
	"time"
)

type TLSClient struct {
	connection *tls.Conn
}

func DialTLS(ctx context.Context, address, serverName string, rootCAs *x509.CertPool) (*TLSClient, error) {
	dialer := tls.Dialer{
		NetDialer: &net.Dialer{Timeout: 15 * time.Second},
		Config: &tls.Config{
			ServerName: serverName,
			RootCAs:    rootCAs,
			MinVersion: tls.VersionTLS13,
			NextProtos: []string{ALPN},
		},
	}
	connection, err := dialer.DialContext(ctx, "tcp", address)
	if err != nil {
		return nil, fmt.Errorf("TLS dial: %w", err)
	}
	tlsConnection, ok := connection.(*tls.Conn)
	if !ok {
		connection.Close()
		return nil, fmt.Errorf("TLS dial returned an unexpected connection type")
	}
	return &TLSClient{connection: tlsConnection}, nil
}

func (client *TLSClient) Send(packet []byte) error {
	if err := client.connection.SetWriteDeadline(time.Now().Add(30 * time.Second)); err != nil {
		return err
	}
	return WritePacket(client.connection, packet)
}

func (client *TLSClient) Receive() ([]byte, error) {
	if err := client.connection.SetReadDeadline(time.Now().Add(90 * time.Second)); err != nil {
		return nil, err
	}
	return ReadPacket(client.connection)
}

func (client *TLSClient) Close() error {
	return client.connection.Close()
}
