variable "grafana_cloud_token" {
  description = "Access policy token with accesspolicies:read, write and delete, stacks:read, and stack-service-accounts:write"
  type        = string
  sensitive   = true
}

variable "grafana_stack" {
  description = "Name of the Grafana Cloud stack: the first part of <stack>.grafana.net"
  type        = string
}

variable "alert_email" {
  description = "Where alerts go. Sensitive because plans are printed in public logs."
  type        = string
  sensitive   = true
}

variable "drill" {
  description = "Probe an address that cannot answer, to prove that an outage raises an alert"
  type        = bool
  default     = false
}
