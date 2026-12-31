locals {
  rule_groups = { for group in yamldecode(file("${path.module}/../rules.yaml")).groups : group.name => group.rules }
}

resource "grafana_folder" "factory" {
  title = "Software factory"
}

resource "grafana_rule_group" "this" {
  for_each = local.rule_groups

  name             = each.key
  folder_uid       = grafana_folder.factory.uid
  interval_seconds = 60

  dynamic "rule" {
    for_each = each.value
    content {
      name   = rule.value.alert
      for    = rule.value.for
      labels = rule.value.labels
      annotations = merge(rule.value.annotations, {
        runbook_url = "https://github.com/jburns24/software-factory/blob/main/${rule.value.annotations.runbook}"
      })
      condition = "B"

      # A query that finds no problem returns nothing. Missing measurements have rules of their own.
      no_data_state  = "OK"
      exec_err_state = "Error"

      data {
        ref_id         = "A"
        datasource_uid = "grafanacloud-prom"
        relative_time_range {
          from = 600
          to   = 0
        }
        model = jsonencode({
          refId   = "A"
          expr    = rule.value.expr
          instant = true
          range   = false
        })
      }

      data {
        ref_id         = "B"
        datasource_uid = "__expr__"
        relative_time_range {
          from = 0
          to   = 0
        }
        model = jsonencode({
          refId      = "B"
          type       = "threshold"
          expression = "A"
          conditions = [{ evaluator = { type = "gt", params = [0] } }]
        })
      }
    }
  }
}

# Deprecated from Grafana 14 on. Its successor, grafana_apps_notifications_receiver_v1beta1, is still a beta.
resource "grafana_contact_point" "owner" {
  name = "owner"

  email {
    addresses = [var.alert_email]
    subject   = "[{{ .Status }}] {{ .CommonAnnotations.summary }}"
  }
}

resource "grafana_notification_policy" "this" {
  contact_point   = grafana_contact_point.owner.name
  group_by        = ["alertname", "job", "workflow", "namespace", "name", "container"]
  group_wait      = "30s"
  group_interval  = "5m"
  repeat_interval = "1d"
}
