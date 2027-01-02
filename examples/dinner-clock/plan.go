// The planning: reading the dishes, and placing their steps on one timeline.
package main

import (
	"errors"
	"fmt"
	"regexp"
	"slices"
	"strconv"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

const (
	maxText        = 2000
	maxDishes      = 12
	maxSteps       = 10
	maxName        = 40
	maxStepMinutes = 720
	maxDishMinutes = 1440
	timeLayout     = "2006-01-02T15:04:05-07:00"
)

type step struct {
	name    string
	minutes int
}

type dish struct {
	name    string
	steps   []step
	minutes int
}

// A badInput says what is wrong with a request. line is the line of the dishes text, or 0.
type badInput struct {
	message string
	line    int
}

func (b badInput) Error() string { return b.message }

// An optional name, then "N h", "N min" or "N h M min". The name is as short as possible, so that
// "boil 1 h 30 min" is not read as a step "boil 1 h" of 30 minutes.
var stepPattern = regexp.MustCompile(`(?i)^(?:(.*?) +)??` +
	`(?:(\d+) *(?:hours?|hr|h)(?: *(\d+) *(?:minutes?|mins?|m))?|(\d+) *(?:minutes?|mins?|m))$`)

// A unit of time anywhere in a name, or a number before "m": a time that stepPattern did not understand. The units are
// looked for as words of their own, whatever comes before them, because "2-h" and "2 and a half h" hide a time too.
var timeInName = regexp.MustCompile(`(?i)(?:^|\P{L})(?:hours?|hrs?|hs|h|minutes?|mins?)(?:$|\P{L})|` +
	`\p{N}\P{L}*m(?:$|[^\p{L}&]|&(?:$|\P{L}))`) // not the M of "3 M&Ms"

// Phones type more kinds of space than the ASCII ones that the pattern knows.
func plainSpaces(text string) string {
	return strings.Map(func(r rune) rune {
		if unicode.IsSpace(r) && r != '\n' {
			return ' '
		}
		return r
	}, text)
}

func checkName(name, kind string) error {
	switch {
	case name == "":
		return fmt.Errorf("a %s has no name", kind)
	case utf8.RuneCountInString(name) > maxName:
		return fmt.Errorf("a %s name is longer than %d characters", kind, maxName)
	case strings.ContainsAny(name, ":,"):
		return fmt.Errorf("a %s name must not contain ':' or ','", kind)
	}
	return nil
}

func parseStep(text string) (step, error) {
	text = strings.TrimSpace(text)
	if text == "" {
		return step{}, errors.New("there is an empty step")
	}
	match := stepPattern.FindStringSubmatch(text)
	if match == nil {
		return step{}, fmt.Errorf("%q needs a duration such as 10 min or 1 h 30 min", text)
	}
	name := strings.TrimSpace(match[1])
	if match[1] == "" {
		name = "cook"
	}
	// Taking such a time for the name would plan only the minutes after it, and dinner would be hours late.
	if timeInName.MatchString(name) {
		return step{}, fmt.Errorf("%q: write the time once, at the end, such as 10 min or 1 h 30 min", text)
	}
	if err := checkName(name, "step"); err != nil {
		return step{}, err
	}
	minutes := 0
	for _, part := range []struct {
		digits string
		worth  int
	}{{match[2], 60}, {match[3], 1}, {match[4], 1}} {
		if part.digits == "" {
			continue
		}
		number, err := strconv.Atoi(part.digits)
		if err != nil || number > maxStepMinutes {
			return step{}, fmt.Errorf("a step takes at most %d minutes", maxStepMinutes)
		}
		minutes += number * part.worth
	}
	if minutes < 1 || minutes > maxStepMinutes {
		return step{}, fmt.Errorf("a step takes 1 to %d minutes", maxStepMinutes)
	}
	return step{name, minutes}, nil
}

func parseDish(line string) (dish, error) {
	name, rest, found := strings.Cut(line, ":")
	if !found {
		return dish{}, errors.New("write each dish as name: step 10 min, step 5 min")
	}
	d := dish{name: strings.TrimSpace(name)}
	if err := checkName(d.name, "dish"); err != nil {
		return dish{}, err
	}
	parts := strings.Split(rest, ",")
	if len(parts) > maxSteps {
		return dish{}, fmt.Errorf("a dish has at most %d steps", maxSteps)
	}
	for _, part := range parts {
		s, err := parseStep(part)
		if err != nil {
			return dish{}, err
		}
		d.steps = append(d.steps, s)
		d.minutes += s.minutes
	}
	if d.minutes > maxDishMinutes {
		return dish{}, fmt.Errorf("a dish takes at most %d minutes in all", maxDishMinutes)
	}
	return d, nil
}

func parseDishes(text string) ([]dish, error) {
	if utf8.RuneCountInString(text) > maxText {
		return nil, badInput{fmt.Sprintf("the dishes are longer than %d characters", maxText), 0}
	}
	var dishes []dish
	for index, line := range strings.Split(plainSpaces(text), "\n") {
		if strings.TrimSpace(line) == "" {
			continue
		}
		if len(dishes) == maxDishes {
			return nil, badInput{fmt.Sprintf("there are more than %d dishes", maxDishes), index + 1}
		}
		d, err := parseDish(line)
		if err != nil {
			return nil, badInput{fmt.Sprintf("line %d: %s", index+1, err), index + 1}
		}
		dishes = append(dishes, d)
	}
	if len(dishes) == 0 {
		return nil, badInput{"type at least one dish", 0}
	}
	return dishes, nil
}

type plannedStep struct {
	Start   string `json:"start"`
	Dish    string `json:"dish"`
	Step    string `json:"step"`
	Minutes int    `json:"minutes"`
	at      time.Time
}

type plan struct {
	Eat         string        `json:"eat"`
	ServeAt     string        `json:"serveAt"`
	LateMinutes int64         `json:"lateMinutes"`
	Steps       []plannedStep `json:"steps"`
}

// makePlan lets every dish end when dinner is served: at eat, or as soon after it as the longest dish allows.
// Nothing starts before from. All times come out in the offset of eat.
func makePlan(eat, from time.Time, dishes []dish) plan {
	_, offset := eat.Zone()
	zone := time.FixedZone("", offset)

	earliest := from.Truncate(time.Minute)
	if earliest.Before(from) {
		earliest = earliest.Add(time.Minute)
	}
	longest := slices.MaxFunc(dishes, func(a, b dish) int { return a.minutes - b.minutes }).minutes
	serve := eat
	if ready := earliest.Add(time.Duration(longest) * time.Minute); ready.After(eat) {
		serve = ready
	}

	var steps []plannedStep
	for _, d := range dishes {
		at := serve.Add(-time.Duration(d.minutes) * time.Minute)
		for _, s := range d.steps {
			steps = append(steps, plannedStep{at.In(zone).Format(timeLayout), d.name, s.name, s.minutes, at})
			at = at.Add(time.Duration(s.minutes) * time.Minute)
		}
	}
	// Stable, so that steps that start together keep the order of the dishes and of their steps.
	slices.SortStableFunc(steps, func(a, b plannedStep) int { return a.at.Compare(b.at) })

	return plan{
		Eat:         eat.In(zone).Format(timeLayout),
		ServeAt:     serve.In(zone).Format(timeLayout),
		LateMinutes: (serve.Unix() - eat.Unix()) / 60,
		Steps:       steps,
	}
}
