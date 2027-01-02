// The sample application. Its FAULT is built in, so that a bad release is a different image, as in real life.
package main

import (
	"fmt"
	"net/http"
	"os"
	"sync/atomic"
)

var version, fault = "dev", ""

func main() {
	var requests atomic.Int64
	http.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) {
		if fault == "never-ready" {
			http.Error(w, "never ready", http.StatusServiceUnavailable)
			return
		}
		fmt.Fprintln(w, "ok")
	})
	http.HandleFunc("/", func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("X-Version", version)
		// "errors" fails at once. "degrades" passes the first release check and fails the next, as a leak does.
		if fault == "errors" || fault == "degrades" && requests.Add(1) > 200 {
			http.Error(w, "broken", http.StatusInternalServerError)
			return
		}
		fmt.Fprintf(w, "%s %s\n", os.Getenv("GREETING"), version)
	})
	http.HandleFunc("/upstream", func(w http.ResponseWriter, _ *http.Request) {
		answer, err := http.Get(os.Getenv("UPSTREAM"))
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadGateway)
			return
		}
		answer.Body.Close()
		fmt.Fprintln(w, "reached")
	})
	if err := http.ListenAndServe(":8080", nil); err != nil {
		panic(err)
	}
}
