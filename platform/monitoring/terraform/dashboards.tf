# tests/telemetry runs the queries against a cluster, so that no panel stays empty because of a wrong name.
resource "grafana_dashboard" "this" {
  for_each = toset([for file in fileset("${path.module}/../dashboards", "*.yaml") : trimsuffix(file, ".yaml")])

  folder      = grafana_folder.factory.uid
  config_json = jsonencode(yamldecode(file("${path.module}/../dashboards/${each.value}.yaml")))
}
