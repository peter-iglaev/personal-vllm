import json
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]

def test_model_profile_consistency():
    profiles = json.loads((ROOT / "models/profiles.json").read_text())
    gateway = yaml.safe_load((ROOT / "gateway/config.yaml").read_text())
    assert len(profiles) >= 4
    assert {r["model_name"] for r in gateway["model_list"]} == set(profiles)
    for name, p in profiles.items():
        assert p["context"] > 0
        if name.endswith("-vast"):
            deployment, service = list(yaml.safe_load_all((ROOT / "k8s" / (name + ".yaml")).read_text()))
            assert deployment["spec"]["replicas"] == 0
            assert service["spec"]["selector"] == deployment["spec"]["selector"]["matchLabels"]
            container = deployment["spec"]["template"]["spec"]["containers"][0]
            assert container["resources"]["limits"]["nvidia.com/gpu"] == p["tp"] * p["pp"]
            assert p["alias"] in container["args"]
            assert p["model"] in container["args"]

def test_all_gateway_backends_are_internal():
    routes = yaml.safe_load((ROOT / "gateway/config.yaml").read_text())["model_list"]
    assert all(r["litellm_params"]["api_base"].startswith("http://bridge:8080/") for r in routes)
