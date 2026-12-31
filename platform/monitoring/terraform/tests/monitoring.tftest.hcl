# Runs without an account: every answer from Grafana is made up.
mock_provider "grafana" {
  alias = "cloud"
}

mock_provider "grafana" {
  mock_data "grafana_synthetic_monitoring_probes" {
    defaults = {
      probes = { Ohio = 1, Oregon = 2 }
    }
  }
}

variables {
  grafana_cloud_token = "made-up"
  grafana_stack       = "example"
  alert_email         = "owner@example.com"
}

run "every_app_is_probed" {
  assert {
    condition     = toset(keys(grafana_synthetic_monitoring_check.app)) == toset(["christmas-party-game", "five31", "monthly-budget", "recipes"])
    error_message = "Each app with a monitoring.yaml needs a check. Update this list when you add one."
  }

  assert {
    condition     = toset(keys(grafana_slo.availability)) == toset(keys(local.apps))
    error_message = "Each probed app needs an objective."
  }

  assert {
    condition = alltrue([
      for check in grafana_synthetic_monitoring_check.app : alltrue([
        for entry in one(check.settings).multihttp[*].entries[0] : one(entry.assertions).value == "200"
      ])
    ])
    error_message = "Every path must be checked for status 200. MultiHTTP accepts any status otherwise."
  }

  assert {
    condition     = length(grafana_synthetic_monitoring_check.drill) == 0
    error_message = "The drill must be off unless asked for."
  }
}

run "every_rule_reaches_grafana" {
  assert {
    condition     = sum([for group in grafana_rule_group.this : length(group.rule)]) == 15
    error_message = "A rule in rules.yaml was lost on the way."
  }
}

run "the_dashboard_reaches_grafana" {
  assert {
    condition     = length(jsondecode(grafana_dashboard.this["production"].config_json).panels) > 5
    error_message = "The dashboard lost its panels on the way."
  }
}

run "a_drill_adds_a_target_that_cannot_answer" {
  variables {
    drill = true
  }

  assert {
    condition     = one(grafana_synthetic_monitoring_check.drill).job == "alert-drill"
    error_message = "The drill needs its own check."
  }
}
