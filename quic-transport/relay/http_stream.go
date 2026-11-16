package relay

import (
	"context"
	"fmt"
	"io"
	"net/http"
)

type HTTPStream struct {
	writer   *io.PipeWriter
	response io.ReadCloser
	cancel   context.CancelFunc
	close    func() error
}

func OpenHTTPStream(ctx context.Context, address, path string, transport http.RoundTripper, closeTransport func() error) (*HTTPStream, error) {
	requestContext, cancel := context.WithCancel(ctx)
	reader, writer := io.Pipe()
	request, err := http.NewRequestWithContext(requestContext, http.MethodPost, "https://"+address+path, reader)
	if err != nil {
		cancel()
		return nil, err
	}
	request.Header.Set("Content-Type", "application/octet-stream")
	response, err := transport.RoundTrip(request)
	if err != nil {
		writer.Close()
		cancel()
		closeTransport()
		return nil, fmt.Errorf("HTTP transport: %w", err)
	}
	if response.StatusCode != http.StatusOK {
		response.Body.Close()
		writer.Close()
		cancel()
		closeTransport()
		return nil, fmt.Errorf("HTTP transport returned %s", response.Status)
	}
	return &HTTPStream{writer: writer, response: response.Body, cancel: cancel, close: closeTransport}, nil
}

func (stream *HTTPStream) Send(packet []byte) error {
	return WritePacket(stream.writer, packet)
}

func (stream *HTTPStream) Receive() ([]byte, error) {
	return ReadPacket(stream.response)
}

func (stream *HTTPStream) Close() error {
	stream.writer.Close()
	stream.response.Close()
	stream.cancel()
	return stream.close()
}
