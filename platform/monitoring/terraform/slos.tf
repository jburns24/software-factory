# These show the remaining error budget in Grafana. The alerts are in rules.yaml, where they can be tested.
resource "grafana_slo" "availability" {
  for_each = local.apps

  name        = "${each.key} availability"
  description = "Share of outside probes in which every path of ${each.key} answered."

  query {
    type = "ratio"
    ratio {
      success_metric = "probe_all_success_sum{job=\"${each.key}\"}"
      total_metric   = "probe_all_success_count{job=\"${each.key}\"}"
    }
  }

  # The free plan keeps metrics for 14 days, so a longer window would quietly be measured over 14.
  objectives {
    value  = 0.99
    window = "14d"
  }

  destination_datasource {
    uid = "grafanacloud-prom"
  }

  label {
    key   = "app"
    value = each.key
  }

  depends_on = [grafana_synthetic_monitoring_check.app]
}
