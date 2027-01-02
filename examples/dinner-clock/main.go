// Dinner clock says when to start each dish, so that dinner is ready on time.
package main

import (
	"embed"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"log"
	"net"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"time"
)

//go:embed web
var files embed.FS

// RFC 3339 with seconds and an offset. time.Parse alone accepts more than that.
var timePattern = regexp.MustCompile(
	`^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]([01]\d|2[0-3]):[0-5]\d)$`)

func parseTime(parameter, value string) (time.Time, error) {
	if timePattern.MatchString(value) {
		if parsed, err := time.Parse(time.RFC3339, value); err == nil {
			return parsed, nil
		}
	}
	// A "+" that was not encoded as %2B arrives as a space, and lands here.
	return time.Time{}, badInput{parameter + " must be a time such as 2027-01-01T19:00:00+01:00", 0}
}

func planFor(query string, now time.Time) (plan, error) {
	values, err := url.ParseQuery(query)
	if err != nil {
		return plan{}, badInput{"the address is not a valid query", 0}
	}
	if values.Get("eat") == "" {
		return plan{}, badInput{"say when you want to eat", 0}
	}
	eat, err := parseTime("eat", values.Get("eat"))
	if err != nil {
		return plan{}, err
	}
	// Any fraction counts, also ".000", which the parsed time no longer shows.
	if eat.Second() != 0 || timePattern.FindStringSubmatch(values.Get("eat"))[1] != "" {
		return plan{}, badInput{"eat must be a whole minute", 0}
	}
	from := now
	if values.Has("from") {
		if from, err = parseTime("from", values.Get("from")); err != nil {
			return plan{}, err
		}
	}
	dishes, err := parseDishes(values.Get("dishes"))
	if err != nil {
		return plan{}, err
	}
	return makePlan(eat, from, dishes), nil
}

func servePlan(w http.ResponseWriter, r *http.Request) {
	result, err := planFor(r.URL.RawQuery, time.Now())
	status, body := http.StatusOK, any(result)
	var bad badInput
	if errors.As(err, &bad) {
		var line *int
		if bad.line > 0 {
			line = &bad.line
		}
		status, body = http.StatusBadRequest, struct {
			Error string `json:"error"`
			Line  *int   `json:"line"`
		}{bad.message, line}
	}
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	w.WriteHeader(status)
	if err := json.NewEncoder(w).Encode(body); err != nil {
		log.Print(err)
	}
}

func handler() http.Handler {
	web, err := fs.Sub(files, "web")
	if err != nil {
		log.Fatal(err)
	}
	page := http.FileServerFS(web)
	routes := http.NewServeMux()
	routes.HandleFunc("GET /api/plan", servePlan)
	routes.HandleFunc("GET /healthz", func(http.ResponseWriter, *http.Request) {})
	routes.HandleFunc("GET /", func(w http.ResponseWriter, r *http.Request) {
		// The page shows text that other people typed into a link.
		w.Header().Set("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
		w.Header().Set("Referrer-Policy", "no-referrer")
		w.Header().Set("Cache-Control", "no-cache")
		page.ServeHTTP(w, r)
	})
	return routes
}

func main() {
	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}
	listener, err := net.Listen("tcp", ":"+port)
	if err != nil {
		log.Fatal(err)
	}
	// The tests ask for port 0 and read the one they got from this line.
	fmt.Println("listening on port", listener.Addr().(*net.TCPAddr).Port)
	server := &http.Server{Handler: handler(), ReadHeaderTimeout: 10 * time.Second}
	log.Fatal(server.Serve(listener))
}
