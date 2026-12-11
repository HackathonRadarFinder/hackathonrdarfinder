
"""Security contracts for staging and production GitHub Actions deployments."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_deployment(name):
    path = ROOT / f".github/workflows/deploy-{name}.yml"
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_deployment_workflows_use_environment_scoped_secrets():
    for environment in ("staging", "prod"):
        workflow = load_deployment(environment)
        job = workflow["jobs"]["deploy"]

        assert job["env"]["INGRESS_HOST"] == "${{ vars.INGRESS_HOST }}"
        assert job["env"]["TLS_SECRET"] == "${{ vars.TLS_SECRET }}"

        kubeconfig = next(
            step for step in job["steps"]
            if step.get("name") == "Configure environment-scoped kubeconfig"
        )
        assert kubeconfig["env"]["KUBE_CONFIG_DATA"] == "${{ secrets.KUBE_CONFIG_DATA }}"

        command = kubeconfig["run"]
        assert "test -n \"$KUBE_CONFIG_DATA\"" in command
        assert "umask 077" in command
        assert "base64 --decode" in command
        assert "$RUNNER_TEMP/kubeconfig" in command

        cleanup = next(
            step for step in job["steps"]
            if step.get("name") == "Remove temporary kubeconfig"
        )
        assert cleanup["if"] == "always()"
        assert "rm -f \"$RUNNER_TEMP/kubeconfig\"" in cleanup["run"]


def test_deployment_workflows_verify_tls_secret():
    for environment in ("staging", "prod"):
        workflow = load_deployment(environment)
        job = workflow["jobs"]["deploy"]

        verification = next(
            step for step in job["steps"]
            if step.get("name") == "Verify provisioned namespace and secrets"
        )
        command = verification["run"]

        assert "hackathon-db-secret" in command
        assert "hackathon-app-secret" in command
        assert "ghcr-creds" in command
        assert '"$TLS_SECRET"' in command
        assert 'kubectl get secret' in command


def test_deployment_workflows_verify_application_over_https():
    for environment in ("staging", "prod"):
        workflow = load_deployment(environment)
        job = workflow["jobs"]["deploy"]

        readiness = next(
            step for step in job["steps"]
            if step.get("name") == (
                "Verify staging application readiness"
                if environment == "staging"
                else "Verify production application readiness"
            )
        )

        command = readiness["run"]
        assert 'test -n "$INGRESS_HOST"' in command
        assert 'Invalid INGRESS_HOST configuration' in command
        assert 'https://${INGRESS_HOST}/api/ready' in command
        assert "--fail" in command
        assert "--retry" in command
        assert 'data.get("status") != "ready"' in command

        step_names = [step.get("name") for step in job["steps"]]
        assert step_names.index("Apply workloads and wait for rollout") < step_names.index(readiness["name"])
        assert step_names.index(readiness["name"]) < step_names.index("Release summary")
