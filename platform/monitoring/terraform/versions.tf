terraform {
  required_version = "~> 1.17"

  required_providers {
    grafana = {
      source  = "grafana/grafana"
      version = "4.57.0"
    }
  }

  # HCP Terraform only stores the state. Runs happen in .github/workflows/monitoring.yml, which also creates the
  # workspace in local execution mode. The organization comes from TF_CLOUD_ORGANIZATION.
  cloud {
    workspaces {
      name = "software-factory-monitoring"
    }
  }
}
