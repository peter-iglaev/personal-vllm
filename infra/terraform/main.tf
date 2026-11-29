# Optional new CPU VPS; not needed if the existing VPS is suitable.
terraform {
  required_version = ">= 1.6"
  required_providers {
    hcloud = {
      source  = "hetznercloud/hcloud"
      version = "~> 1.49"
    }
  }
}

provider "hcloud" {}

variable "ssh_key_id" {
  description = "Existing Hetzner Cloud SSH key name or ID."
  type        = string
}

variable "server_type" {
  description = "Verify current availability and price before apply."
  type        = string
  default     = "cx33"
}

variable "location" {
  type    = string
  default = "nbg1"
}

variable "admin_cidr" {
  description = "Your trusted public IPv4 CIDR for initial SSH access."
  type        = string
  validation {
    condition     = can(cidrnetmask(var.admin_cidr)) && var.admin_cidr != "0.0.0.0/0"
    error_message = "Supply a restricted IPv4 CIDR."
  }
}

resource "hcloud_firewall" "control" {
  name = "personal-vllm-control"
  rule {
    direction  = "in"
    protocol   = "tcp"
    port       = "22"
    source_ips = [var.admin_cidr]
  }
}

resource "hcloud_server" "control" {
  name         = "personal-vllm-control"
  image        = "ubuntu-24.04"
  server_type  = var.server_type
  location     = var.location
  ssh_keys     = [var.ssh_key_id]
  firewall_ids = [hcloud_firewall.control.id]
  labels       = { project = "personal-vllm" }
}

output "ipv4" {
  value = hcloud_server.control.ipv4_address
}
