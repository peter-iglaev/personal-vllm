"""Deploy two independently autoscaling, private vLLM endpoints."""
import json
import subprocess
from pathlib import Path
import modal

ROOT = Path(__file__).resolve().parents[1]
PROFILE_FILE = ROOT / "models/profiles.json"
if not PROFILE_FILE.exists():
    PROFILE_FILE = Path("/config/profiles.json")
PROFILES = json.loads(PROFILE_FILE.read_text())
APP = modal.App("personal-vllm")
IMAGE = (modal.Image.from_registry("nvidia/cuda:12.9.0-devel-ubuntu22.04", add_python="3.12")
         .entrypoint([]).uv_pip_install("vllm==0.33.0")
         .env({"HF_HOME": "/weights", "VLLM_CACHE_ROOT": "/compile"})
         .add_local_file(str(PROFILE_FILE), "/config/profiles.json"))
# Separate writable volumes avoid multi-writer conflicts.
def volumes(name):
    return {"/weights": modal.Volume.from_name("personal-vllm-weights-" + name, create_if_missing=True),
            "/compile": modal.Volume.from_name("personal-vllm-compile-" + name, create_if_missing=True)}

def launch(profile):
    p = PROFILES[profile]
    subprocess.Popen(["vllm", "serve", p["model"], "--served-model-name", p["alias"],
                      "--host", "0.0.0.0", "--port", "8000",
                      "--tensor-parallel-size", str(p["tp"]),
                      "--pipeline-parallel-size", str(p["pp"]),
                      "--max-model-len", str(p["context"]), "--gpu-memory-utilization", "0.88",
                      "--max-num-seqs", "4", "--enable-prefix-caching", *(["--revision", p["revision"]] if "revision" in p else []), *p["extra"]])

@APP.function(image=IMAGE, gpu=PROFILES["general"]["modal_gpu"], cpu=4, memory=16384,
              volumes=volumes("general"), min_containers=0, max_containers=1,
              scaledown_window=60, timeout=1800)
@modal.concurrent(max_inputs=4)
@modal.web_server(8000, startup_timeout=900, requires_proxy_auth=True)
def general():
    launch("general")

@APP.function(image=IMAGE, gpu=PROFILES["coding"]["modal_gpu"], cpu=4, memory=32768,
              volumes=volumes("coding"), min_containers=0, max_containers=1,
              scaledown_window=60, timeout=1800)
@modal.concurrent(max_inputs=4)
@modal.web_server(8000, startup_timeout=900, requires_proxy_auth=True)
def coding():
    launch("coding")

