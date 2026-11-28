package relay

import (
	"fmt"
	"io"
	"log"
	"net"
	"net/http"
	"strings"
	"sync/atomic"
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
		remote := request.RemoteAddr
		select {
		case sessions <- struct{}{}:
			defer func() { <-sessions }()
			log.Printf("HTTP VPN session started from %s", remote)
		default:
			// Молчаливый отказ выглядел бы как «VPN подключён, а
			// интернета нет»: без этой строки ёмкость невозможно
			// отличить от обрыва на стороне клиента.
			log.Printf("HTTP VPN session rejected (capacity %d): %s", maxSessions, remote)
			http.Error(writer, "Service unavailable", http.StatusServiceUnavailable)
			return
		}
		started := time.Now()
		var received, sent atomic.Int64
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
					// Тихий выход этой горутины оставлял сессию
					// «живой» без обратного направления: клиент видел
					// подключение, но не получал ничего.
					if requestContext.Err() == nil {
						log.Printf("HTTP VPN session from %s: awg→client stopped after %s: %v",
							remote, time.Since(started).Round(time.Millisecond), err)
					}
					return
				}
				if err := WritePacket(writer, buffer[:size]); err != nil {
					if requestContext.Err() == nil {
						log.Printf("HTTP VPN session from %s: awg→client stream broke after %s: %v",
							remote, time.Since(started).Round(time.Millisecond), err)
					}
					return
				}
				sent.Add(int64(size))
				flusher.Flush()
			}
		}()
		for {
			packet, err := ReadPacket(request.Body)
			if err != nil {
				reason := "unknown"
				switch {
				case err == io.EOF:
					reason = "closed by client"
				case requestContext.Err() != nil:
					reason = fmt.Sprintf("context done: %v", requestContext.Err())
				case strings.Contains(err.Error(), "client disconnected"):
					reason = "closed by client"
				default:
					reason = fmt.Sprintf("ended: %v", err)
				}
				// Длительность и объём нужны, чтобы отличить медленное
				// умирание (клиент молчит, но сокет жив) от обрыва по
				// среде и от исчерпания ёмкости.
				log.Printf("HTTP VPN session from %s lasted %s (in=%d B, out=%d B): %s",
					remote, time.Since(started).Round(time.Millisecond), received.Load(), sent.Load(), reason)
				return
			}
			if _, err := local.Write(packet); err != nil {
				log.Printf("local AWG write failed: %v", err)
				return
			}
			received.Add(int64(len(packet)))
		}
	})
}

func validatePath(path string) error {
	if len(path) < 2 || path[0] != '/' || strings.ContainsAny(path, "?#") {
		return fmt.Errorf("invalid HTTP path")
	}
	return nil
}
