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
		"boil 1 h 30 min":    {"boil", 90},
		"gas mark 6 20 min":  {"gas mark 6", 20},
		"boil 25 min":        {"boil", 25},
		"mash 2 heads 5 min": {"mash 2 heads", 5},
		"add 3 mint 2 min":   {"add 3 mint", 2},
		"add M&Ms 2 min":     {"add M&Ms", 2},
		"add 3 M&Ms 2 min":   {"add 3 M&Ms", 2},
		"ham and eggs 5 min": {"ham and eggs", 5},
	} {
		if got, err := parseStep(plainSpaces(text)); err != nil || got != want {
			t.Errorf("%q: got %+v, %v", text, got, err)
		}
	}
}

// A time the program does not understand must be refused. Taking it for the name of the step would leave only the
// minutes after it, and dinner would be hours late.
func TestATimeInAStepNameIsRefused(t *testing.T) {
	for _, text := range []string{
		"roast 2 hrs 15 mins", "roast 1 hrs 30 min", "roast 1 hr. 30 min", "roast 1 h and 30 min",
		"roast 1 h + 30 min", "roast 1 h & 30 min", "1 hrs 30 min", "1h and 30m", "roast 2hrs 15 min",
		"roast 2 hr's 15 min", "roast 2 hs 15 min", "roast 1.5 hours 10 min", "roast 1½ h 10 min",
		"roast 2 h then 15 min", "roast an hour and 15 min", "Two Hours 15 min", "boil 5 min rice 10 min",
		"roast 2-h 15 min", "roast 2 and a half h 15 min", "roast two h 15 min", "roast 2-min 15 min",
		"roast ninety mins then 5 min", "roast 2-m 15 min", "roast 2 m& 15 min",
	} {
		if got, err := parseStep(plainSpaces(text)); err == nil {
			t.Errorf("%q: got %+v", text, got)
		}
	}
}
