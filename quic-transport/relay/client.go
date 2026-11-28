package relay

import (
	"context"
	"crypto/tls"
	"crypto/x509"

	"github.com/quic-go/quic-go/http3"
)

type Client struct {
	stream *HTTPStream
}

func Dial(ctx context.Context, address, serverName, path string, rootCAs *x509.CertPool) (*Client, error) {
	if err := validatePath(path); err != nil {
		return nil, err
	}
	transport := &http3.Transport{
		TLSClientConfig: &tls.Config{
			ServerName: serverName,
			RootCAs:    trustedRootCAs(rootCAs),
			MinVersion: tls.VersionTLS13,
		},
		QUICConfig: relayQUICConfig(true),
	}
	stream, err := OpenHTTPStream(ctx, address, path, transport, transport.Close)
	if err != nil {
		return nil, err
	}
	return &Client{stream: stream}, nil
}

func (client *Client) Send(packet []byte) error {
	return client.stream.Send(packet)
}

func (client *Client) Receive() ([]byte, error) {
	return client.stream.Receive()
}

func (client *Client) Close() error {
	return client.stream.Close()
}
