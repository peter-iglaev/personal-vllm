import subprocess
from pathlib import Path

import pytest
import yaml


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(("profile", "gpu_count", "cache_flag"), [
    ("single", 1, "--enable-prefix-caching"),
    ("cache-off", 1, "--no-enable-prefix-caching"),
    ("tp2", 2, "--enable-prefix-caching"),
])
def test_private_lab(profile, gpu_count, cache_flag):
    rendered = subprocess.check_output(
        ["kubectl", "kustomize", str(ROOT / "lab" / profile)], text=True
    )
    objects = {obj["kind"]: obj for obj in yaml.safe_load_all(rendered)}
    deployment = objects["Deployment"]
    template = deployment["spec"]["template"]
    service = objects["Service"]
    policy = objects["NetworkPolicy"]
    assert all(obj["metadata"]["namespace"] == "inference" for obj in objects.values())
    assert service["spec"]["type"] == "ClusterIP"
    assert service["spec"]["selector"] == template["metadata"]["labels"]
    assert policy["spec"]["podSelector"]["matchLabels"] == template["metadata"]["labels"]
    engine, = template["spec"]["containers"]
    env = {e["name"]: e for e in engine["env"]}
    assert env["TP_SIZE"]["value"] == str(engine["resources"]["limits"]["nvidia.com/gpu"]) == str(gpu_count)
    assert env["CACHE_FLAG"]["value"] == cache_flag
    assert "$(CACHE_FLAG)" in engine["args"]
    assert "--tensor-parallel-size=$(TP_SIZE)" in engine["args"]
    assert env["HF_HUB_OFFLINE"]["value"] == "1"
    assert "secretKeyRef" in env["VLLM_API_KEY"]["valueFrom"]
    weights = next(m for m in engine["volumeMounts"] if m["name"] == "weights")
    assert weights["readOnly"] and engine["args"][0] == weights["mountPath"]
