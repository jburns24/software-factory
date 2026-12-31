# One token goes in. The narrower ones that the other files need are made here.
provider "grafana" {
  alias                     = "cloud"
  cloud_access_policy_token = var.grafana_cloud_token
}

data "grafana_cloud_stack" "this" {
  provider = grafana.cloud
  slug     = var.grafana_stack
}

resource "grafana_cloud_stack_service_account" "terraform" {
  provider   = grafana.cloud
  stack_slug = data.grafana_cloud_stack.this.slug
  name       = "terraform"
  role       = "Admin"
}

resource "grafana_cloud_stack_service_account_token" "terraform" {
  provider           = grafana.cloud
  stack_slug         = data.grafana_cloud_stack.this.slug
  service_account_id = grafana_cloud_stack_service_account.terraform.id
  name               = "terraform"
}

resource "grafana_cloud_access_policy" "probes" {
  provider = grafana.cloud
  region   = data.grafana_cloud_stack.this.region_slug
  name     = "synthetic-monitoring-publisher"
  scopes   = ["stacks:read", "metrics:write", "logs:write", "traces:write"]

  realm {
    type       = "stack"
    identifier = data.grafana_cloud_stack.this.id
  }
}

resource "grafana_cloud_access_policy_token" "probes" {
  provider         = grafana.cloud
  region           = data.grafana_cloud_stack.this.region_slug
  access_policy_id = grafana_cloud_access_policy.probes.policy_id
  name             = "synthetic-monitoring-publisher"
}

resource "grafana_synthetic_monitoring_installation" "this" {
  provider              = grafana.cloud
  stack_id              = data.grafana_cloud_stack.this.id
  metrics_publisher_key = grafana_cloud_access_policy_token.probes.token
}

provider "grafana" {
  url             = data.grafana_cloud_stack.this.url
  auth            = grafana_cloud_stack_service_account_token.terraform.key
  sm_access_token = grafana_synthetic_monitoring_installation.this.sm_access_token
  sm_url          = grafana_synthetic_monitoring_installation.this.stack_sm_api_url
}
