# Infrastructure as code

Existing VPS and GPU VM are deliberately not created by the repository. The
scripts are idempotent where practical and require explicit paid-resource
selection. A Vast offer search is not proof that a machine supports KVM.

Terraform provider adapters are intentionally not fabricated. Keep future
provider resources under this directory, pin provider versions, use a secure
remote state and require plan review before apply. Import existing infrastructure
rather than replacing it. Do not store cloud API keys in tfvars or state.

The first release uses real K3s manifests, Helm, Modal's declarative SDK and the
Vast CLI. No third-party model inference APIs.

