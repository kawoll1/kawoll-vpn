package relay

import "net"

// UDPSocketBuffer — желаемый размер буфера UDP-сокета.
//
// Ядро по умолчанию даёт 208 KiB. На нагруженном канале этого не хватает:
// пакеты отбрасываются до того, как приложение успевает их прочитать, и
// соединение «проваливается». 4 MiB покрывают всплески на время планировщика.
const UDPSocketBuffer = 4 << 20

// TuneUDP увеличивает приёмный и передающий буферы сокета.
// Ошибки игнорируются: ядро могло ограничить размер через rmem_max/wmem_max.
func TuneUDP(conn *net.UDPConn) {
	if conn == nil {
		return
	}
	_ = conn.SetReadBuffer(UDPSocketBuffer)
	_ = conn.SetWriteBuffer(UDPSocketBuffer)
}
