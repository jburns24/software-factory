# An objective cannot look back further than the metrics it is measured from

## What happened

The design set the objective at 99% over 28 days, the usual window, and separately noted that the free monitoring plan keeps
metrics for 14 days. Nobody put the two together. The tools would not have complained: a 28-day query over 14 days of data
returns a number, and it looks right.

## Evidence

- [Grafana Cloud's free plan](https://grafana.com/pricing/) keeps metrics for 14 days.
- [`slos.tf`](../../platform/monitoring/terraform/slos.tf) sets the window, and says why.

## What changed

The window is 14 days, which cuts the allowed downtime from 6.7 hours to 3 hours 22 minutes. When choosing a target, check the
retention of its source first.
