# Dinner clock

Say when you want to eat and what you cook, and it says what to start at what time, so that everything is ready together.

It is the first application that the factory built by itself. It runs in the test cluster only, not in production.

## Use it

Type the time and one dish per line, then press **Plan**:

```text
potatoes: peel 10 min, boil 25 min
beans: boil 8 min
```

- A dish is `name: step, step`. A step is an optional name (without one it is `cook`) and a duration: `2 h`, `25 min` or
  `1 h 30 min`. `hr`, `hour`, `hours`, `m`, `mins`, `minute` and `minutes` work too.
  The time goes once, at the end: a step such as `roast 2 hrs 15 min` is refused rather than read as 15 minutes.
- A typed time means the first such time that is not more than 4 hours ago. So `00:20` typed in the evening is tomorrow,
  and `19:00` typed at 19:05 is five minutes ago: the plan then says how late dinner will be.
  A time that the clocks skip when they go forward means the next day that has it.
- The steps of a dish follow each other without a pause. The page does not check whether you can do two things at once.
- A plan does not move once made. If you have not started in time, **Plan from now** makes a new one.
- **Share this plan** sends a link that holds the whole plan. Nothing is stored. Whoever opens it sees the times on their own clock.

Limits: 12 dishes, 10 steps each, names of 40 characters without `:` or `,`, 720 minutes for a step, 1440 for a dish and
2000 characters in all.

## API

`GET /api/plan?eat=…&from=…&dishes=…`

| Parameter | Meaning |
| --- | --- |
| `eat` | When to eat: RFC 3339 with seconds (zero) and `Z` or an offset, such as `2027-01-01T19:00:00+01:00` |
| `from` | The earliest start, in the same form, rounded up to a whole minute. Without it, now |
| `dishes` | The dishes, one per line, as above |

Encode the parameters: a `+` that is not sent as `%2B` arrives as a space, and the request is refused.

```sh
curl --get http://localhost:8080/api/plan \
  --data-urlencode 'eat=2027-01-01T19:00:00+01:00' \
  --data-urlencode 'from=2027-01-01T17:00:00+01:00' \
  --data-urlencode 'dishes=potatoes: peel 10 min, boil 25 min'
```

```json
{"eat":"2027-01-01T19:00:00+01:00","serveAt":"2027-01-01T19:00:00+01:00","lateMinutes":0,"steps":[
  {"start":"2027-01-01T18:25:00+01:00","dish":"potatoes","step":"peel","minutes":10},
  {"start":"2027-01-01T18:35:00+01:00","dish":"potatoes","step":"boil","minutes":25}]}
```

All times come out in the offset of `eat`. `serveAt` is later than `eat` if the longest dish no longer fits, by
`lateMinutes`. A request that cannot be planned gets status 400 and `{"error": "…", "line": 3}`, where `line` is the line of
`dishes` that is wrong, or `null`.

## Run and check it

You need [Go](https://go.dev/) and [Node](https://nodejs.org/). Node is only for the tests.

```sh
go run .    # http://localhost:8080, or set PORT
./check     # every test and linter. Installs the test browser if it is missing
```

To release it to [a cluster like production](../../tests/harness/README.md), from the root of the repository:

```sh
uv run tests/harness/harness.py up examples/dinner-clock/deploy --source examples/dinner-clock
```
