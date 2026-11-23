package relay

import (
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"strings"
	"time"
)

func (server Server) HTTPHandler() http.Handler {
	maxSessions := server.MaxSessions
	if maxSessions <= 0 {
		maxSessions = 4
	}
	path := server.Path
	if path == "" {
		path = "/"
	}
	sessions := make(chan struct{}, maxSessions)
	return http.HandlerFunc(func(writer http.ResponseWriter, request *http.Request) {
		if request.Method != http.MethodPost || request.URL.Path != path || request.Header.Get("Content-Type") != "application/octet-stream" {
			writer.Header().Set("Content-Type", "text/html; charset=utf-8")
			writer.Write([]byte("<!doctype html><html lang=\"en\"><meta name=\"viewport\" content=\"width=device-width\"><title>Kawoll</title><body><main><h1>Kawoll</h1><p>Personal web service.</p></main></body></html>"))
			return
		}
		select {
		case sessions <- struct{}{}:
			defer func() { <-sessions }()
			log.Printf("HTTP VPN session started from %s", request.RemoteAddr)
		default:
			http.Error(writer, "Service unavailable", http.StatusServiceUnavailable)
			return
		}
		local, err := net.Dial("udp", server.AWGAddress)
		if err != nil {
			http.Error(writer, "Service unavailable", http.StatusServiceUnavailable)
			return
		}
		defer local.Close()
		if udp, ok := local.(*net.UDPConn); ok {
			TuneUDP(udp)
		}
		writer.Header().Set("Content-Type", "application/octet-stream")
		writer.WriteHeader(http.StatusOK)
		flusher, ok := writer.(http.Flusher)
		if !ok {
			return
		}
		flusher.Flush()
		requestContext := request.Context()
		go func() {
			buffer := make([]byte, MaxPacketSize)
			for {
				if err := local.SetReadDeadline(time.Now().Add(time.Second)); err != nil {
					return
				}
				size, err := local.Read(buffer)
				if err != nil {
					if timeout, ok := err.(net.Error); ok && timeout.Timeout() && requestContext.Err() == nil {
						continue
					}
					return
				}
				if err := WritePacket(writer, buffer[:size]); err != nil {
					return
				}
				flusher.Flush()
			}
		}()
		for {
			packet, err := ReadPacket(request.Body)
			if err != nil {
				switch {
				case err == io.EOF:
					log.Printf("HTTP VPN session closed by client")
				case requestContext.Err() != nil:
					log.Printf("HTTP VPN session context done: %v", requestContext.Err())
				case strings.Contains(err.Error(), "client disconnected"):
					log.Printf("HTTP VPN session closed by client")
				default:
					log.Printf("HTTP VPN session ended: %v", err)
				}
				return
			}
			if _, err := local.Write(packet); err != nil {
				log.Printf("local AWG write failed: %v", err)
				return
			}
		}
	})
}

func validatePath(path string) error {
	if len(path) < 2 || path[0] != '/' || strings.ContainsAny(path, "?#") {
		return fmt.Errorf("invalid HTTP path")
	}
	return nil
}
