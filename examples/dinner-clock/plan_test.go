package main

import (
	"testing"
	"time"
)

// The server's own time zone must not leak into the answer: the offset of eat is what counts.
func TestOffsetOfEatIsKeptAcrossAClockChange(t *testing.T) {
	amsterdam, err := time.LoadLocation("Europe/Amsterdam")
	if err != nil {
		t.Skip("this machine has no time zone database")
	}
	local := time.Local
	time.Local = amsterdam
	defer func() { time.Local = local }()

	result, err := planFor("eat=2027-03-28T03:30:00%2B02:00&from=2027-03-28T00:30:00%2B01:00&dishes=roast:120+min",
		time.Time{})
	if err != nil {
		t.Fatal(err)
	}
	if result.LateMinutes != 0 || result.Steps[0].Start != "2027-03-28T01:30:00+02:00" {
		t.Errorf("got %+v", result)
	}
}

func TestNamesKeepWhatCooksWrite(t *testing.T) {
	for text, want := range map[string]step{
		"boil 1 h 30 min":   {"boil", 90},
		"gas mark 6 20 min": {"gas mark 6", 20},
		"boil 25 min":       {"boil", 25},
	} {
		if got, err := parseStep(plainSpaces(text)); err != nil || got != want {
			t.Errorf("%q: got %+v, %v", text, got, err)
		}
	}
}
