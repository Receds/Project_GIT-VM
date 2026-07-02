# ============================================================
#  Infomaniak Public Cloud — isolated group with bastion
#  - workers have NO public IP (zero public surface)
#  - one bastion per group, SSH locked to your admin IP
#  - private networks per group don't route to each other
# ============================================================

# --- One SSH key for the group ---
resource "openstack_compute_keypair_v2" "this" {
  name       = "${var.group_name}-key"
  public_key = var.ssh_public_key
}

# --- External (public) network lookup ---
data "openstack_networking_network_v2" "external" {
  name = var.external_network_name
}

# --- Per-group PRIVATE network + subnet (the isolation boundary) ---
resource "openstack_networking_network_v2" "net" {
  name = "${var.group_name}-net"
}

resource "openstack_networking_subnet_v2" "subnet" {
  name            = "${var.group_name}-subnet"
  network_id      = openstack_networking_network_v2.net.id
  cidr            = var.subnet_cidr
  ip_version      = 4
  dns_nameservers = ["1.1.1.1", "8.8.8.8"]
}

# --- Router: only this group's subnet reaches the internet through it ---
resource "openstack_networking_router_v2" "router" {
  name                = "${var.group_name}-router"
  external_network_id = data.openstack_networking_network_v2.external.id
}

resource "openstack_networking_router_interface_v2" "router_iface" {
  router_id = openstack_networking_router_v2.router.id
  subnet_id = openstack_networking_subnet_v2.subnet.id
}

# ============================================================
#  Security groups
# ============================================================

# --- Bastion SG: the ONLY public entry point, locked to your admin IP ---
resource "openstack_networking_secgroup_v2" "bastion" {
  name        = "${var.group_name}-bastion-sg"
  description = "Public SSH entry point for ${var.group_name}, admin IP only"
}

resource "openstack_networking_secgroup_rule_v2" "bastion_ssh" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_ip_prefix  = var.admin_cidr            # e.g. 1.2.3.4/32 — NOT 0.0.0.0/0
  security_group_id = openstack_networking_secgroup_v2.bastion.id
}

# --- Worker SG: no public path. SSH only from the bastion; free traffic within the group ---
resource "openstack_networking_secgroup_v2" "worker" {
  name        = "${var.group_name}-worker-sg"
  description = "Private workers for ${var.group_name}"
}

# SSH into workers is allowed ONLY from machines in the bastion SG
resource "openstack_networking_secgroup_rule_v2" "worker_ssh_from_bastion" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_group_id   = openstack_networking_secgroup_v2.bastion.id
  security_group_id = openstack_networking_secgroup_v2.worker.id
}

# Workers can talk freely to each other within the same group (any port)
resource "openstack_networking_secgroup_rule_v2" "worker_intra" {
  direction         = "ingress"
  ethertype         = "IPv4"
  remote_group_id   = openstack_networking_secgroup_v2.worker.id
  security_group_id = openstack_networking_secgroup_v2.worker.id
}

# Ping from the bastion (handy for debugging)
resource "openstack_networking_secgroup_rule_v2" "worker_icmp_from_bastion" {
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "icmp"
  remote_group_id   = openstack_networking_secgroup_v2.bastion.id
  security_group_id = openstack_networking_secgroup_v2.worker.id
}

# ============================================================
#  Instances
# ============================================================

# --- Bastion: the only VM with a floating IP ---
resource "openstack_compute_instance_v2" "bastion" {
  name            = "${var.group_name}-bastion"
  image_id        = var.image_id
  flavor_name     = var.flavor_name
  key_pair        = openstack_compute_keypair_v2.this.name
  security_groups = [openstack_networking_secgroup_v2.bastion.name]

  network { uuid = openstack_networking_network_v2.net.id }

  metadata = {
    role       = "bastion"
    group      = var.group_name
    request_id = var.request_id
    end_date   = var.end_date
  }
}

resource "openstack_networking_floatingip_v2" "bastion_fip" {
  pool = var.external_network_name
}

resource "openstack_compute_floatingip_associate_v2" "bastion_fip_assoc" {
  floating_ip = openstack_networking_floatingip_v2.bastion_fip.address
  instance_id = openstack_compute_instance_v2.bastion.id
}

# --- Workers: private only, NO floating IP ---
resource "openstack_compute_instance_v2" "worker" {
  count           = var.worker_count
  name            = "${var.group_name}-worker-${count.index + 1}"
  image_id        = var.image_id
  flavor_name     = var.flavor_name
  key_pair        = openstack_compute_keypair_v2.this.name
  security_groups = [openstack_networking_secgroup_v2.worker.name]

  network { uuid = openstack_networking_network_v2.net.id }

  metadata = {
    role       = "worker"
    group      = var.group_name
    request_id = var.request_id
    end_date   = var.end_date
  }
}
