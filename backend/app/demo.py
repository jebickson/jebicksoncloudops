from datetime import timedelta
from math import sin

from sqlalchemy import insert

from . import store as db


def add(connection, table, **values):
    row_id = values.pop("id", None) or db.new_id()
    values.setdefault("created_at", db.utcnow())
    values.setdefault("updated_at", values["created_at"])
    connection.execute(insert(table).values(id=row_id, **values))
    return row_id


def seed(connection, team_id, user_id):
    now = db.utcnow()
    items = [
        (
            "web-platform",
            "Customer-facing storefront and account experience",
            "Next.js",
            "production",
            "success",
            "a7f3c21",
        ),
        (
            "api-gateway",
            "REST API and upstream service routing",
            "FastAPI",
            "production",
            "success",
            "c3e5b82",
        ),
        (
            "worker-service",
            "Background queues and scheduled processing",
            "Node.js",
            "staging",
            "building",
            "f91d0a4",
        ),
        (
            "docs-site",
            "Internal and public developer documentation",
            "React",
            "production",
            "failed",
            "b42a8e7",
        ),
    ]
    history_days = ((1, 2, 3, 3, 5, 6), (1, 1, 3, 4, 4, 6), (1, 2, 3, 4, 6, 6), (2, 3, 3, 4, 6, 6))
    for index, (name, description, framework, environment, status, revision) in enumerate(items):
        when = now - timedelta(minutes=(index + 1) * 7)
        project_id = add(
            connection,
            db.projects,
            team_id=team_id,
            name=name,
            description=description,
            framework=framework,
            environment=environment,
            branch="main",
            build_command="",
            start_command="",
            repository_url="",
            created_at=when,
        )
        add(
            connection,
            db.deployments,
            team_id=team_id,
            project_id=project_id,
            created_at=when,
            name=name,
            environment=environment,
            status=status,
            source="demo",
            revision=revision,
            provider_id="",
            url="",
            duration_seconds=str(38 + index * 11),
        )
        for attempt, days in enumerate(history_days[index]):
            deploy_date = (now - timedelta(days=days)).replace(hour=9 + index, minute=attempt * 8)
            add(
                connection,
                db.deployments,
                team_id=team_id,
                project_id=project_id,
                created_at=deploy_date,
                name=name,
                environment=environment,
                status="failed" if (index, attempt) in {(2, 3), (3, 3)} else "success",
                source="demo",
                revision=revision,
                provider_id="",
                url="",
                duration_seconds=str(27 + days * 6),
            )
    samples = [
        ("info", "api-gateway", "HTTP GET /health completed with 200 in 23 ms"),
        ("error", "docs-site", "Build failed: dependency lockfile is out of date"),
        ("warning", "worker-service", "Queue backpressure: 12 jobs waiting"),
        ("info", "web-platform", "Build and simulated health checks completed"),
    ]
    for index, (severity, source, message) in enumerate(samples):
        add(
            connection,
            db.logs,
            team_id=team_id,
            severity=severity,
            source=source,
            message=message,
            created_at=now - timedelta(minutes=index * 4),
        )
    for message, severity in [
        ("web-platform deployed to Production", "info"),
        ("docs-site build failed in Production", "error"),
        ("worker-service queue usage reached 70%", "warning"),
    ]:
        add(
            connection,
            db.notifications,
            team_id=team_id,
            user_id=user_id,
            message=message,
            severity=severity,
            read=False,
        )
    rows = {
        "containers": [
            (
                name,
                {
                    "image": f"{name}:demo",
                    "status": "Running" if index < 3 else "Stopped",
                    "cpu": f"{12 + index * 7}%",
                    "memory": f"{128 + index * 64} MiB",
                },
            )
            for index, (name, *_) in enumerate(items)
        ],
        "clusters": [
            (
                "jebi-local",
                {
                    "kind": "Cluster",
                    "namespace": "—",
                    "status": "Healthy",
                    "replicas": "3 nodes",
                    "cpu": "28%",
                    "memory": "49%",
                },
            ),
            (
                "production",
                {"kind": "Namespace", "namespace": "production", "status": "Active", "replicas": "—"},
            ),
            (
                "web-platform",
                {"kind": "Deployment", "namespace": "production", "status": "Healthy", "replicas": "3 / 3"},
            ),
            (
                "web-platform-demo-01",
                {"kind": "Pod", "namespace": "production", "status": "Running", "replicas": "1 / 1"},
            ),
            (
                "api-gateway",
                {"kind": "Service", "namespace": "production", "status": "Active", "replicas": "ClusterIP"},
            ),
            ("staging", {"kind": "Namespace", "namespace": "staging", "status": "Active", "replicas": "—"}),
        ],
        "pipelines": [
            (
                name,
                {
                    "branch": "main",
                    "status": status,
                    "revision": revision,
                    "stages": ["Build", "Test", "Security scan", "Deploy"],
                },
            )
            for name, _, _, _, status, revision in items
        ],
        "pipeline_runs": [
            (
                name,
                {
                    "branch": "main",
                    "status": status,
                    "revision": revision,
                    "stages": ["Build", "Test", "Security scan", "Deploy"],
                },
            )
            for name, _, _, _, status, revision in items
        ],
        "cost_records": [
            (
                name,
                {"amount": amount, "currency": "USD", "source": "estimate", "month": now.strftime("%Y-%m")},
            )
            for name, amount in [("Compute", 48.5), ("Database", 25), ("Bandwidth", 12.4), ("Storage", 8.34)]
        ],
        "security_reports": [
            (
                "Dependency review",
                {
                    "severity": "Medium",
                    "status": "Review",
                    "recommendation": "Review transitive dependency updates.",
                },
            ),
            (
                "Container image scan",
                {
                    "severity": "Low",
                    "status": "Review",
                    "recommendation": "Refresh the base image on the next rebuild.",
                },
            ),
        ],
        "metrics": [
            (
                (now - timedelta(minutes=(23 - index) * 30)).strftime("%H:%M"),
                {
                    "cpu": round(35 + 12 * sin(index * 0.83) + 5 * sin(index * 2)),
                    "memory": round(48 + 13 * sin(index * 0.52)),
                    "network": round(18 + 8 * sin(index * 0.5)),
                    "disk": 62 + index // 6,
                    "requests": 240 + 10 * index,
                    "error": round(0.15 + index * 0.006, 2),
                    "latency": 72 + index * 2,
                    "uptime": 99.98,
                },
            )
            for index in range(24)
        ],
    }
    for name, data in rows.items():
        for index, (label, payload) in enumerate(data):
            add(
                connection,
                db.datasets[name],
                team_id=team_id,
                name=label,
                data=payload,
                created_at=now + timedelta(milliseconds=index),
            )
