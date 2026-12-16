package main

import (
	"context"
	"crypto/x509"
	"flag"
	"log"
	"net"
	"os"
	"os/signal"
	"syscall"
	"time"

	"protocol.local/quic-transport/relay"
)

// Сколько держим паузу перед первым повтором. Ошибки диала и слишком
// короткие сессии растят её до reconnectLimit, чтобы не крутить горячий
// цикл, когда сервер недоступен.
const (
	reconnectStart = time.Second
	reconnectLimit = 15 * time.Second
	// Сессия, жившая меньше этого времени, считается неудачной: пауза
	// удваивается вместо сброса.
	healthySession = 10 * time.Second
)

func main() {
	server := flag.String("server", "", "QUIC server address")
	serverName := flag.String("server-name", "", "TLS server name")
	listen := flag.String("listen", "127.0.0.1:51820", "local UDP listen address")
	caFile := flag.String("ca", "", "additional trusted CA certificate")
	path := flag.String("path", "/", "HTTP/3 stream path")
	flag.Parse()
	dialAddr, err := relay.ResolveOnce(*server)
	if err != nil {
		log.Fatal(err)
	}
	var rootCAs *x509.CertPool
	if *caFile != "" {
		contents, err := os.ReadFile(*caFile)
		if err != nil {
			log.Fatal(err)
		}
		rootCAs = x509.NewCertPool()
		if !rootCAs.AppendCertsFromPEM(contents) {
			log.Fatal("no CA certificates found")
		}
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	localAddress, err := net.ResolveUDPAddr("udp", *listen)
	if err != nil {
		log.Fatal(err)
	}
	local, err := net.ListenUDP("udp", localAddress)
	if err != nil {
		log.Fatal(err)
	}
	defer local.Close()
	relay.TuneUDP(local)
	go func() {
		<-ctx.Done()
		local.Close()
	}()
	// Локальный сокет живёт дольше одной транспортной сессии: пока идёт
	// переподключение, awg сохраняет прежний endpoint и handshake не
	// начинается заново.
	var localPeer relay.LocalPeer
	backoff := reconnectStart
	firstDial := true
	for {
		client, err := relay.Dial(ctx, dialAddr, *serverName, *path, rootCAs)
		if err != nil {
			// Первый диал — это старт: его ошибка должна дойти до
			// приложения как причина, по которой подключение не удалось.
			if firstDial {
				log.Fatal(err)
			}
			if ctx.Err() != nil {
				return
			}
			log.Printf("reconnect failed: %v", err)
			if backoff < reconnectLimit {
				backoff *= 2
			}
			if !sleep(ctx, backoff) {
				return
			}
			continue
		}
		firstDial = false
		log.Printf("local VPN endpoint: %s", local.LocalAddr())
		began := time.Now()
		err = runSession(client, local, &localPeer)
		client.Close()
		if ctx.Err() != nil {
			return
		}
		if time.Since(began) < healthySession {
			if backoff < reconnectLimit {
				backoff *= 2
			}
		} else {
			backoff = reconnectStart
		}
		log.Printf("transport session ended after %s: %v", time.Since(began).Round(time.Millisecond), err)
		if !sleep(ctx, backoff) {
			return
		}
	}
}

// sleep ждёт backoff и возвращает false, если соединение попросили
// разорвать до истечения паузы.
func sleep(ctx context.Context, backoff time.Duration) bool {
	select {
	case <-ctx.Done():
		return false
	case <-time.After(backoff):
		return true
	}
}

// runSession крутит обмен между локальным UDP-сокетом awg и транспортным
// потоком, пока одна из сторон не отвалится. Возвращает причину.
func runSession(client *relay.Client, local *net.UDPConn, localPeer *relay.LocalPeer) error {
	receiveError := make(chan error, 1)
	go func() {
		for {
			packet, err := client.Receive()
			if err != nil {
				receiveError <- err
				return
			}
			if peer := localPeer.Load(); peer.IsValid() {
				local.WriteToUDPAddrPort(packet, peer)
			}
		}
	}()
	buffer := make([]byte, relay.MaxPacketSize)
	for {
		select {
		case err := <-receiveError:
			return err
		default:
		}
		// Таймаут чтения нужен, чтобы заметить оборвавшийся приём, даже
		// если от удалённой стороны пакеты не идут вовсе.
		if err := local.SetReadDeadline(time.Now().Add(time.Second)); err != nil {
			return err
		}
		size, peer, err := local.ReadFromUDPAddrPort(buffer)
		if err != nil {
			if networkError, ok := err.(net.Error); ok && networkError.Timeout() {
				continue
			}
			return err
		}
		select {
		case err := <-receiveError:
			return err
		default:
		}
		localPeer.Store(peer)
		if err := client.Send(buffer[:size]); err != nil {
			return err
		}
	}
}
