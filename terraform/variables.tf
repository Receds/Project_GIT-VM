# --- Identity / bookkeeping ---
variable "group_name" {
  type        = string
  description = "Group/class name, used as a prefix for all resources."
  default     = "g1"
}

variable "request_id" {
  type        = string
  description = "Portal request ID, stamped into instance metadata."
  default     = "demo-001"
}

variable "end_date" {
  type        = string
  description = "ISO 8601 expiry, stamped in metadata so the reaper can destroy expired VMs."
  default     = ""
}

# --- What to launch ---
variable "ssh_public_key" {
  type        = string
  description = "The group's PUBLIC SSH key (contents of the .pub file)."
}

variable "image_id" {
  type        = string
  description = "Image ID from Horizon > Compute > Images. Use the ID, not the name."
}

variable "flavor_name" {
  type        = string
  description = "Instance size."
  default     = "a1-ram2-disk20-perf1"
}

variable "worker_count" {
  type        = number
  description = "How many private worker VMs to create behind the bastion."
  default     = 2
}

# --- Networking ---
variable "external_network_name" {
  type        = string
  description = "Infomaniak external/public network. VERIFY in Horizon > Network > Networks."
  default     = "ext-floating1"
}

variable "subnet_cidr" {
  type        = string
  description = "Private subnet for this group. Give each group a DIFFERENT range."
  default     = "192.168.10.0/24"
}

variable "admin_cidr" {
  type        = string
  description = "Your IP, as a /32, allowed to SSH the bastion. Find it with: curl ifconfig.me"
  # No default on purpose — leaving this as 0.0.0.0/0 would re-open the leak.
}
