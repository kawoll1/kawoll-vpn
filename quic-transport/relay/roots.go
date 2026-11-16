package relay

import (
	"crypto/x509"
	_ "embed"
)

//go:embed isrg-root-x1.pem
var isrgRootX1 []byte

//go:embed isrg-root-x2.pem
var isrgRootX2 []byte

func trustedRootCAs(configured *x509.CertPool) *x509.CertPool {
	if configured != nil {
		return configured
	}
	roots, err := x509.SystemCertPool()
	if err == nil && len(roots.Subjects()) > 0 {
		return roots
	}
	roots = x509.NewCertPool()
	if !roots.AppendCertsFromPEM(isrgRootX1) || !roots.AppendCertsFromPEM(isrgRootX2) {
		panic("invalid embedded ISRG roots")
	}
	return roots
}
