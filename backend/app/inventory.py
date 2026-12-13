import re
import ssl
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import HTTPException

from .security import redact
from .store import utcnow

KUBE_AUTH = Path("/var/run/secrets/kubernetes.io/serviceaccount")


def kubernetes_inventory(namespace):
    if not re.fullmatch(r"[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?", namespace):
        raise HTTPException(409, "A valid Kubernetes namespace must be configured")
    resources = {
        "Pod": f"/api/v1/namespaces/{namespace}/pods",
        "Service": f"/api/v1/namespaces/{namespace}/services",
        "Deployment": f"/apis/apps/v1/namespaces/{namespace}/deployments",
    }
    result = []
    try:
        token = (KUBE_AUTH / "token").read_text().strip()
        tls = ssl.create_default_context(cafile=str(KUBE_AUTH / "ca.crt"))
        with httpx.Client(
            base_url="https://kubernetes.default.svc",
            verify=tls,
            timeout=5,
            trust_env=False,
            headers={"Authorization": "Bearer " + token},
        ) as client:
            for kind, path in resources.items():
                response = client.get(path, params={"limit": 100})
                response.raise_for_status()
                for item in response.json()["items"]:
                    state = item.get("status", {})
                    spec = item.get("spec", {})
                    meta = item["metadata"]
                    replicas = "—"
                    status = state.get("phase", "Active")
                    if kind == "Deployment":
                        desired = spec.get("replicas", 1)
                        ready = state.get("readyReplicas", 0)
                        replicas = f"{ready} / {desired}"
                        status = "Healthy" if ready == desired else "Pending"
                    result.append(
                        {
                            "id": meta["uid"],
                            "name": meta["name"],
                            "created_at": meta.get("creationTimestamp"),
                            "data": {
                                "kind": kind,
                                "namespace": namespace,
                                "status": status,
                                "replicas": replicas,
                            },
                        }
                    )
    except (OSError, httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(502, "The authorized cluster inventory is unavailable") from None
    return result


def agent_request(config, path, method="GET"):
    try:
        response = httpx.request(
            method,
            config.container_agent_url + path,
            timeout=13,
            trust_env=False,
            headers={"Authorization": "Bearer " + config.container_agent_token},
        )
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "The authorized container agent is unavailable") from None


def agent_inventory(config):
    result = []
    for row in agent_request(config, "/containers"):
        name = row.get("name", "")
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", name):
            result.append(
                {
                    "id": str(uuid5(NAMESPACE_URL, "jebi-container:" + name)),
                    "name": name,
                    "created_at": utcnow(),
                    "data": {
                        "image": redact(row["image"]),
                        "status": row["status"],
                        "cpu": row.get("cpu", "—"),
                        "memory": row.get("memory", "—"),
                    },
                }
            )
    return result
