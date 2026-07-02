output "bastion_ip" {
  description = "Public IP of the bastion — the only public entry point."
  value       = openstack_networking_floatingip_v2.bastion_fip.address
}

output "bastion_ssh" {
  description = "SSH to the bastion. User depends on image: 'debian' or 'ubuntu'."
  value       = "ssh debian@${openstack_networking_floatingip_v2.bastion_fip.address}"
}

output "worker_private_ips" {
  description = "Workers have no public IP. Reach them THROUGH the bastion."
  value       = openstack_compute_instance_v2.worker[*].access_ip_v4
}

output "worker_ssh_examples" {
  description = "Jump through the bastion to reach each worker."
  value = [
    for ip in openstack_compute_instance_v2.worker[*].access_ip_v4 :
    "ssh -J debian@${openstack_networking_floatingip_v2.bastion_fip.address} debian@${ip}"
  ]
}
