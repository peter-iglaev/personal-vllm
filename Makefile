.PHONY: session validate modal deploy gpu-plugin monitor smoke stop
validate:
	python3 -m compileall -q controller modal_backend
	python3 scripts/validate.py
	for file in scripts/*.sh benchmarks/*.sh; do bash -n "$$file"; done
session:
	bash scripts/session.sh
modal:
	modal deploy modal_backend/serve.py
deploy:
	bash scripts/deploy.sh
gpu-plugin:
	bash scripts/gpu-plugin.sh
monitor:
	bash scripts/monitoring.sh
smoke:
	bash benchmarks/smoke.sh general
stop:
	bash scripts/emergency-stop.sh

