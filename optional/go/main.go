// Command wifiscope-go-fetch performs one administrator-directed, read-only HTTP GET.
// It is a generic API transport helper, not a vendor router adapter.
package main

import (
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"
)

type result struct {
	Endpoint string          `json:"endpoint"`
	Status   int             `json:"status"`
	Source   string          `json:"source"`
	Payload  json.RawMessage `json:"payload,omitempty"`
	Error    string          `json:"error,omitempty"`
}

func main() {
	endpoint := flag.String("url", "", "explicit read-only API endpoint URL")
	tokenEnv := flag.String("token-env", "WIFISCOPE_ROUTER_TOKEN", "environment variable holding a bearer token (optional)")
	flag.Parse()
	out := result{Source: "go_http_api_fetch"}
	parsed, err := url.Parse(*endpoint)
	if err != nil || parsed == nil || parsed.Host == "" || (parsed.Scheme != "http" && parsed.Scheme != "https") || parsed.User != nil {
		out.Error = "provide an http(s) URL without embedded credentials"
		write(out, 2)
	}
	out.Endpoint = parsed.Scheme + "://" + parsed.Host + parsed.EscapedPath()
	client := &http.Client{
		Timeout: 5 * time.Second,
		CheckRedirect: func(req *http.Request, via []*http.Request) error {
			return errors.New("redirects are disabled")
		},
	}
	req, err := http.NewRequest(http.MethodGet, *endpoint, nil)
	if err != nil {
		out.Error = "invalid request URL"
		write(out, 2)
	}
	if name := strings.TrimSpace(*tokenEnv); name != "" {
		if token := os.Getenv(name); token != "" {
			req.Header.Set("Authorization", "Bearer "+token)
		}
	}
	resp, err := client.Do(req)
	if err != nil {
		out.Error = "request failed or timed out"
		write(out, 1)
	}
	defer resp.Body.Close()
	out.Status = resp.StatusCode
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		out.Error = fmt.Sprintf("API returned HTTP %d", resp.StatusCode)
		write(out, 1)
	}
	body, err := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
	if err != nil || !json.Valid(body) {
		out.Error = "response was not valid JSON (maximum 1 MiB)"
		write(out, 1)
	}
	out.Payload = json.RawMessage(body)
	write(out, 0)
}

func write(value result, exitCode int) {
	enc := json.NewEncoder(os.Stdout)
	enc.SetEscapeHTML(true)
	_ = enc.Encode(value)
	os.Exit(exitCode)
}
