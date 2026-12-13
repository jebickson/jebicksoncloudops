# Infrastructure layout

- [Docker](../docker-compose.yml) runs the local demo and optional dashboard services.
- [Render Blueprint](../render.yaml) deploys the API container with production configuration.
- [Vercel configuration](../frontend/vercel.json) deploys the web application from `frontend/`.
- [Kubernetes](../kubernetes/kustomization.yaml) provides deployments, internal services, probes, and optional namespace inventory RBAC.
- [Terraform](../terraform/main.tf) is an opt-in AWS ECR example. The default creates no resources.
- [Monitoring](../monitoring/) provisions Prometheus and Grafana for API telemetry.

Use immutable image references, a secret manager, and a TLS ingress or gateway in hosted Kubernetes. Restrict Prometheus and Grafana to operator networks. Configure outbound access to the identity provider, PostgreSQL and only the integrations the installation uses.
