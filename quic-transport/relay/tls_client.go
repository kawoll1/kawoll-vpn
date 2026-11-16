package relay

import (
	"context"
	"crypto/tls"
	"crypto/x509"

	"golang.org/x/net/http2"
)

type TLSClient struct {
	stream *HTTPStream
}

func DialTLS(ctx context.Context, address, serverName, path string, rootCAs *x509.CertPool) (*TLSClient, error) {
	if err := validatePath(path); err != nil {
		return nil, err
	}
	transport := &http2.Transport{
		TLSClientConfig: &tls.Config{
			ServerName: serverName,
			RootCAs:    trustedRootCAs(rootCAs),
			MinVersion: tls.VersionTLS13,
			NextProtos: []string{"h2"},
		},
	}
	stream, err := OpenHTTPStream(ctx, address, path, transport, func() error {
		transport.CloseIdleConnections()
		return nil
	})
	if err != nil {
		return nil, err
	}
	return &TLSClient{stream: stream}, nil
}

func (client *TLSClient) Send(packet []byte) error {
	return client.stream.Send(packet)
}

func (client *TLSClient) Receive() ([]byte, error) {
	return client.stream.Receive()
}

func (client *TLSClient) Close() error {
	return client.stream.Close()
}
