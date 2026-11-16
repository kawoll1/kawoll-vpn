package relay

import (
	"context"
	"crypto/tls"
	"errors"
	"net/http"
	"time"

	"github.com/quic-go/quic-go"
	"github.com/quic-go/quic-go/http3"
)

type Server struct {
	AWGAddress  string
	MaxSessions int
	Path        string
}

func (server Server) ListenAndServe(ctx context.Context, address string, certificate tls.Certificate) error {
	if err := validatePath(server.Path); err != nil && server.Path != "" {
		return err
	}
	httpServer := &http3.Server{
		Addr: address,
		TLSConfig: &tls.Config{
			Certificates: []tls.Certificate{certificate},
			MinVersion:   tls.VersionTLS13,
		},
		Handler:     server.HTTPHandler(),
		IdleTimeout: 90 * time.Second,
		QUICConfig:  &quic.Config{MaxIdleTimeout: 90 * time.Second},
	}
	go func() {
		<-ctx.Done()
		shutdownContext, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		httpServer.Shutdown(shutdownContext)
	}()
	err := httpServer.ListenAndServe()
	if errors.Is(err, http.ErrServerClosed) || ctx.Err() != nil {
		return nil
	}
	return err
}
