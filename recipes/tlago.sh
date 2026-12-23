cd "$SRC"
CGO_ENABLED=0 go build -trimpath -o "$PKG/bin/tlago" ./cmd/tlago
# The Go runtime and the modules are linked in: ship their licenses.
mkdir -p "$PKG/licenses/go"
cp "$(go env GOROOT)/LICENSE" "$PKG/licenses/go/"
go list -deps -f '{{with .Module}}{{if not .Main}}{{.Path}} {{.Dir}}{{end}}{{end}}' ./cmd/tlago | sort -u |
  while read -r path dir; do
    mkdir -p "$PKG/licenses/go/$path"
    find "$dir" -maxdepth 1 \( -iname 'LICENSE*' -o -iname 'COPYING*' -o -iname 'NOTICE*' \) -exec cp {} "$PKG/licenses/go/$path/" \;
  done
