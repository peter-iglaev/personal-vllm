"""Offline structural validation; not a live deployment test."""
import json
from pathlib import Path
import yaml

root = Path(__file__).resolve().parents[1]
profiles = json.loads((root / "models/profiles.json").read_text())
routes = yaml.safe_load((root / "gateway/config.yaml").read_text())["model_list"]
assert {r["model_name"] for r in routes} == set(profiles)
for p in list(root.glob("k8s/*.yaml")) + list(root.glob("monitoring/*.yaml")):
    list(yaml.safe_load_all(p.read_text().replace("${VLLM_IMAGE}", "test").replace("${LITELLM_IMAGE}", "test").replace("${WEBUI_IMAGE}", "test")))
for name, p in profiles.items():
    assert p["tp"] > 0 and p["pp"] > 0
    if name.endswith("-vast"):
        deployment = next(yaml.safe_load_all((root / "k8s" / (name + ".yaml")).read_text()))
        assert deployment["spec"]["replicas"] == 0
        container = deployment["spec"]["template"]["spec"]["containers"][0]
        assert container["resources"]["limits"]["nvidia.com/gpu"] == p["tp"] * p["pp"]
        assert p["model"] in container["args"]
        assert p["alias"] in container["args"]
print("Profile, gateway and YAML structural checks passed.")

