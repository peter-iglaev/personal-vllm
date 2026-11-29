# Optional CPU VPS provisioning

Skip this module when an existing dedicated VPS is available. No GPU rental
or external inference service is provisioned. Authenticate using HCLOUD_TOKEN
from your shell; never commit it. Choose actual available server type, location,
SSH key ID and restricted admin CIDR.

    cd infra/terraform
    terraform init
    terraform fmt -check
    terraform validate
    terraform plan -var='ssh_key_id=YOUR_KEY' -var='admin_cidr=YOUR_IP/32' -out=plan.tfplan

Inspect pricing and the plan. Run terraform apply plan.tfplan only with explicit
owner approval. Connect with SSH and follow scripts/bootstrap-master.sh. The
firewall exposes SSH only from the specified network; K3s uses the tailnet.
Protect state and plan files. Do not destroy a VPS with persistent chat data.
