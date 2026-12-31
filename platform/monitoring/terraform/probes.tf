locals {
  apps_folder = "${path.module}/../../../delivery/apps"
  # An app is probed as soon as it has a monitoring.yaml.
  apps = {
    for file in fileset(local.apps_folder, "*/monitoring.yaml") :
    dirname(file) => yamldecode(file("${local.apps_folder}/${file}"))
  }

  locations = ["Ohio", "Oregon"]
  minutes   = 5

  # The free plan allows 100,000 runs a month. Grafana counts one run per location, whatever the number of paths.
  runs_per_month = length(local.apps) * length(local.locations) * 31 * 24 * 60 / local.minutes
}

data "grafana_synthetic_monitoring_probes" "public" {
  depends_on = [grafana_synthetic_monitoring_installation.this]
}

resource "grafana_synthetic_monitoring_check" "app" {
  for_each = local.apps

  job       = each.key
  target    = each.value.url
  probes    = [for name in local.locations : data.grafana_synthetic_monitoring_probes.public.probes[name]]
  frequency = local.minutes * 60 * 1000
  timeout   = 20 * 1000

  settings {
    multihttp {
      dynamic "entries" {
        for_each = each.value.paths
        content {
          request {
            method = "GET"
            url    = "${each.value.url}${entries.value}"
          }
          assertions {
            type      = "TEXT"
            subject   = "HTTP_STATUS_CODE"
            condition = "EQUALS"
            value     = "200"
          }
        }
      }
    }
  }

  lifecycle {
    precondition {
      condition     = local.runs_per_month <= 90000
      error_message = "This needs ${local.runs_per_month} probe runs a month, and the free plan ends at 100,000. Raise local.minutes."
    }
  }
}

# Exists only during a drill, and goes through the same alert rule as the apps.
resource "grafana_synthetic_monitoring_check" "drill" {
  count = var.drill ? 1 : 0

  job       = "alert-drill"
  target    = "https://alert-drill.invalid" # .invalid never resolves (RFC 2606)
  probes    = [for name in local.locations : data.grafana_synthetic_monitoring_probes.public.probes[name]]
  frequency = 60 * 1000
  timeout   = 10 * 1000

  settings {
    http {}
  }
}
