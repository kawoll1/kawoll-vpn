package relay

import (
	"encoding/binary"
	"fmt"
	"io"
)

const MaxPacketSize = 65535

func ReadPacket(reader io.Reader) ([]byte, error) {
	var sizeBuffer [2]byte
	if _, err := io.ReadFull(reader, sizeBuffer[:]); err != nil {
		return nil, err
	}
	size := binary.BigEndian.Uint16(sizeBuffer[:])
	if size == 0 {
		return nil, fmt.Errorf("empty VPN packet")
	}
	packet := make([]byte, size)
	if _, err := io.ReadFull(reader, packet); err != nil {
		return nil, fmt.Errorf("read VPN packet: %w", err)
	}
	return packet, nil
}

func WritePacket(writer io.Writer, packet []byte) error {
	if len(packet) == 0 || len(packet) > MaxPacketSize {
		return fmt.Errorf("invalid VPN packet size %d", len(packet))
	}
	var sizeBuffer [2]byte
	binary.BigEndian.PutUint16(sizeBuffer[:], uint16(len(packet)))
	if _, err := writer.Write(sizeBuffer[:]); err != nil {
		return err
	}
	_, err := writer.Write(packet)
	return err
}
