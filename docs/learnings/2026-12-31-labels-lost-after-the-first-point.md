# A filter can be valid, run without an error, and still lose data

## What happened

Our telemetry gateway copies the name of a node from the group it arrives in to each measurement, and then removes it from the group.
We wrote both steps in one list. The configuration passed the collector's own validation, and nothing appeared in its log.

In a test cluster, only the first measurement of each node had a name. The collector runs the whole list for one measurement before it turns to
the next, so the first one took the name away from all others. The alert for a full disk compares two of these measurements by node. For
some nodes it could have stayed quiet.

The same day, an alert for a withdrawn release asked for the state `Degraded`, the word that every tool shows. In the metric that state is
called `Abort`. The alert passed its test, because the test had the same wrong word in its made-up data.

## Evidence

[The run](https://github.com/jburns24/software-factory/actions/runs/53009666203/job/164136115643) that found the wrong word.
[The configuration](../../platform/cluster/telemetry/gateway-config.yaml), `transform/metric_labels`, which now has separate groups, and
[the test](../../tests/telemetry/test_telemetry.py) `test_every_point_keeps_its_labels`.

## What changed

- The tests judge what arrives at the other end, with the real collectors and a real Prometheus. Validation only says that a file can be read.
- Every metric that an alert or the dashboard asks for must exist there under that name, or the tests fail.
