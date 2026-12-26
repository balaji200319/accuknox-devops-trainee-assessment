# AccuKnox DevOps Trainee Practical Assessment

Complete, production-oriented implementation of both problem statements for the **AccuKnox DevOps Trainee Practical Assessment**:

1. **Problem Statement 1 — Wisecow Application:** Dockerization, Kubernetes deployment manifests, TLS configuration (cert-manager / manual secret), and automated GitHub Actions CI/CD pipeline targeting GHCR and optional Kubernetes CD.
2. **Problem Statement 2 — Linux Automation Scripts:** System Health Monitoring (`system_health_monitor.py`) and Application Health Checker (`application_health_checker.py`) with logging, configurable thresholds/intervals, exception handling, and unit tests.

---

## Table of Contents

1. [Assessment Objectives](#1-assessment-objectives)
2. [Project Architecture](#2-project-architecture)
3. [Technologies Used](#3-technologies-used)
4. [Project Directory Structure](#4-project-directory-structure)
5. [Wisecow Application Setup](#5-wisecow-application-setup)
6. [Docker Build and Execution](#6-docker-build-and-execution)
7. [Kubernetes Deployment](#7-kubernetes-deployment)
8. [Kubernetes Service Access](#8-kubernetes-service-access)
9. [TLS Configuration (HTTPS)](#9-tls-configuration-https)
10. [GitHub Actions CI/CD Pipeline](#10-github-actions-cicd-pipeline)
11. [GHCR & GitHub Secrets Configuration](#11-ghcr--github-secrets-configuration)
12. [Problem Statement 2: System Health Monitoring](#12-problem-statement-2-system-health-monitoring)
13. [Problem Statement 2: Application Health Checker](#13-problem-statement-2-application-health-checker)
14. [Testing Results](#14-testing-results)
15. [Troubleshooting](#15-troubleshooting)
16. [Conclusion](#16-conclusion)

---

## 1. Assessment Objectives

| Area | Objective | Status |
|---|---|---|
| **Wisecow Analysis** | Inspect original [nyrahul/wisecow](https://github.com/nyrahul/wisecow) app and preserve functionality | Completed |
| **Dockerization** | Lightweight, non-root `Dockerfile`, `.dockerignore`, healthcheck, clean signal handling | Implemented (see [Testing Results](#14-testing-results)) |
| **Kubernetes** | Namespace, ConfigMap, Deployment, Service, Ingress, security context, probes, resources | Implemented & YAML/semantically validated |
| **CI Pipeline** | GitHub Actions workflow validating code/manifests, building, smoke-testing, pushing to GHCR | Implemented & YAML validated |
| **CD Challenge Goal** | Automated `kubectl` rollout using `KUBECONFIG` secret (safely skipped when unset) | Implemented |
| **TLS Challenge Goal** | HTTPS Ingress with redirect, `cert-manager` Let's Encrypt `ClusterIssuer`, safe secret template | Implemented & documented |
| **System Health Script** | Monitor CPU, memory, disk (80% threshold), processes; alert & log | Implemented & tested |
| **App Health Checker** | HTTP status, response time, timeout, retries, UP/DOWN detection & logging | Implemented & tested |

---

## 2. Project Architecture

```mermaid
flowchart TB
    subgraph Source["Source & Automation"]
        Repo["GitHub Repository (main)"]
        CI["GitHub Actions: validate -> build-and-push -> deploy-kubernetes"]
        GHCR["GitHub Container Registry (ghcr.io)"]
    end

    subgraph Cluster["Kubernetes Cluster (namespace: wisecow)"]
        Ing["NGINX Ingress (HTTPS :443, SSL redirect)"]
        CMIssuer["cert-manager ClusterIssuer / TLS Secret"]
        Svc["Service: wisecow-service (ClusterIP :80 -> :4499)"]
        Dep["Deployment: wisecow-deployment (2 replicas, non-root UID 10001)"]
        Cfg["ConfigMap: wisecow-config"]
    end

    subgraph Ops["Problem Statement 2: Linux Monitoring"]
        SysMon["system_health_monitor.py"]
        AppChk["application_health_checker.py"]
        Logs["logs/*.log"]
    end

    Repo --> CI
    CI --> GHCR
    CI -. "optional when KUBECONFIG secret set" .-> Cluster
    GHCR --> Dep
    CMIssuer -. "TLS cert" .-> Ing
    Ing --> Svc --> Dep
    Cfg --> Dep
    SysMon --> Logs
    AppChk --> Logs
    AppChk -. "HTTP/HTTPS check" .-> Ing
```

---

## 3. Technologies Used

- **Application:** Bash, `fortune-mod`, `cowsay`, `netcat-openbsd`
- **Containerization:** Docker (`debian:bookworm-slim`), `tini`
- **Orchestration:** Kubernetes (`apps/v1`, `v1`, `networking.k8s.io/v1`), NGINX Ingress Controller, `cert-manager`
- **CI/CD & Registry:** GitHub Actions, GitHub Container Registry (GHCR), `kubeconform`
- **Automation & Testing:** Python 3.11, `psutil`, `requests`, `PyYAML`, `pytest`

---

## 4. Project Directory Structure

```text
.
├── .github/
│   └── workflows/
│       └── ci-cd.yaml                 # GitHub Actions CI/CD workflow
├── docs/
│   └── DEPLOYMENT.md                  # End-to-end deployment guide
├── kubernetes/
│   ├── cluster-issuer.yaml            # Optional cert-manager Let's Encrypt issuer
│   ├── configmap.yaml                 # Non-sensitive runtime configuration
│   ├── deployment.yaml                # Hardened Wisecow Deployment (2 replicas)
│   ├── ingress.yaml                   # NGINX Ingress with TLS & HTTPS redirect
│   ├── namespace.yaml                 # Dedicated 'wisecow' namespace
│   ├── service.yaml                   # ClusterIP Service (:80 -> :4499)
│   └── tls-secret.yaml.example        # Placeholder TLS secret template (no real keys)
├── scripts/
│   ├── application_health_checker.py  # HTTP/HTTPS uptime & latency checker
│   └── system_health_monitor.py       # CPU, memory, disk & process monitor
├── tests/
│   └── test_health_checker.py         # Unit tests for both monitoring scripts
├── .dockerignore
├── .gitattributes                     # Enforces LF line endings for shell/YAML/Python
├── .gitignore                         # Blocks secrets, keys, kubeconfigs, logs
├── Dockerfile                         # Lightweight non-root production Dockerfile
├── LICENSE                            # Upstream Wisecow license
├── README.md
├── requirements.txt
└── wisecow.sh                         # Original unmodified Wisecow server (LF normalized)
```

---

## 5. Wisecow Application Setup

The upstream application (`https://github.com/nyrahul/wisecow`) consists of `wisecow.sh`:

- Listens on TCP port `4499` (`SRVPORT=4499`).
- Uses a named pipe (`response` FIFO) in the working directory and `nc -lN` (`netcat-openbsd`) to handle incoming connections.
- Generates a random quote with `fortune` and formats it using `cowsay` inside `<pre>...</pre>` tags with an `HTTP/1.1 200` response.

**Key engineering considerations handled in the Dockerfile:**

1. `fortune` and `cowsay` reside in `/usr/games` on Debian, so `ENV PATH="/usr/games:${PATH}"` is explicitly configured.
2. `netcat-openbsd` is installed because `nc -lN` is not supported in BusyBox/traditional netcat variants.
3. LF line endings are enforced via `.gitattributes` and sanitized in the `Dockerfile` (`sed -i 's/\r$//'`).
4. Runs as non-root user `wisecow` (`UID/GID 10001`), owning `/app` so the `response` FIFO can be created safely.
5. Uses `tini` as PID 1 for proper `SIGTERM`/`SIGINT` handling.

---

## 6. Docker Build and Execution

### Install Docker
Install [Docker Engine](https://docs.docker.com/engine/install/) (Linux) or [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows/macOS).

### Build the Image

```bash
docker build -t wisecow:local .
```

### Run the Container

```bash
docker run -d --name wisecow-app -p 4499:4499 wisecow:local
```

### Verify Startup and Non-Root Execution

```bash
docker ps --filter name=wisecow-app
docker exec wisecow-app id
docker logs wisecow-app
curl -i http://localhost:4499
```

### Stop and Clean Up

```bash
docker rm -f wisecow-app
```

---

## 7. Kubernetes Deployment

For the complete step-by-step guide, see [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

```bash
# 1. Update OWNER in kubernetes/deployment.yaml and domain in kubernetes/ingress.yaml
#    (CD automatically overrides the image tag during GitHub Actions deploys.)

# 2. Apply manifests
kubectl apply -f kubernetes/namespace.yaml
kubectl apply -f kubernetes/configmap.yaml
kubectl apply -f kubernetes/deployment.yaml
kubectl apply -f kubernetes/service.yaml
kubectl apply -f kubernetes/ingress.yaml

# 3. Verify rollout
kubectl rollout status deployment/wisecow-deployment -n wisecow --timeout=180s
kubectl get pods,svc,ingress -n wisecow
```

**Security & Reliability Highlights in `kubernetes/deployment.yaml`:**
- Non-root execution (`runAsNonRoot: true`, `runAsUser: 10001`, `runAsGroup: 10001`, `fsGroup: 10001`)
- `allowPrivilegeEscalation: false`, all Linux capabilities dropped (`drop: ["ALL"]`), `seccompProfile: RuntimeDefault`
- `automountServiceAccountToken: false`
- CPU/memory requests (`50m`/`64Mi`) and limits (`200m`/`128Mi`)
- `startupProbe`, `readinessProbe`, and `livenessProbe` using `tcpSocket` on port `http` (4499)
- Zero-downtime `RollingUpdate` (`maxUnavailable: 0`, `maxSurge: 1`)

---

## 8. Kubernetes Service Access

### Quick Local Access (Port Forwarding)

```bash
kubectl port-forward service/wisecow-service 4499:80 -n wisecow
curl -i http://localhost:4499
```

### External Access (NGINX Ingress)

```bash
kubectl get ingress wisecow-ingress -n wisecow
curl -i https://wisecow.example.com
```

---

## 9. TLS Configuration (HTTPS)

`kubernetes/ingress.yaml` enables HTTPS using `wisecow-tls-secret` and forces HTTP→HTTPS redirects (`ssl-redirect` and `force-ssl-redirect`). **No private keys or real certificates are committed to this repository.**

- **Production (automated):** Install `cert-manager`, replace `your-email@example.com` in `kubernetes/cluster-issuer.yaml`, apply it, and point your domain DNS to the Ingress Controller IP.
- **Manual certificate:**
  ```bash
  kubectl create secret tls wisecow-tls-secret \
    --cert=/path/to/tls.crt \
    --key=/path/to/tls.key \
    --namespace=wisecow
  ```
- **Local self-signed testing:** See Option C in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and the placeholder reference in [kubernetes/tls-secret.yaml.example](kubernetes/tls-secret.yaml.example).

---

## 10. GitHub Actions CI/CD Pipeline

Workflow file: [.github/workflows/ci-cd.yaml](.github/workflows/ci-cd.yaml)

Triggers on `push` to `main`, `pull_request` to `main`, and `workflow_dispatch`.

| Job | Description |
|---|---|
| `validate` | Runs `bash -n wisecow.sh`, Python compilation check, `pytest`, PyYAML validation, and `kubeconform` schema checks. |
| `build-and-push` | Builds Docker image with Buildx, runs a container smoke test (checks non-root UID and HTTP 200 `<pre>` output), and on non-PR events pushes tags `<commit-sha>` and `latest` to GHCR. |
| `deploy-kubernetes` | Runs on `main` pushes when the `KUBECONFIG` secret is configured: applies manifests, updates the deployment image to the built SHA tag, waits for rollout completion, reports outcome, and deletes the temporary kubeconfig. Safely skips when `KUBECONFIG` is unset. |

---

## 11. GHCR & GitHub Secrets Configuration

### GHCR Image Naming
The workflow dynamically lowercases `${{ github.repository }}` and publishes:
- `ghcr.io/<owner>/<repo>:<full-commit-sha>`
- `ghcr.io/<owner>/<repo>:latest`

Authentication uses the built-in `${{ secrets.GITHUB_TOKEN }}` with `packages: write` scoped only to the `build-and-push` job.

### GitHub Secrets
Navigate to **Repository → Settings → Secrets and variables → Actions**:

| Secret Name | Value | Required |
|---|---|---|
| `GITHUB_TOKEN` | Provided automatically by GitHub Actions | Automatic |
| `KUBECONFIG` | Base64-encoded kubeconfig (or raw YAML) for automated deployment | Optional |

---

## 12. Problem Statement 2: System Health Monitoring

Script: [scripts/system_health_monitor.py](scripts/system_health_monitor.py)

Monitors CPU usage, memory usage, disk space usage (default `/` on Linux, system drive on Windows), and running processes. Default warning threshold is **80%** for CPU, memory, and disk. Alerts are printed to stdout and written to `logs/system_health.log`.

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Usage

```bash
# Single check with default 80% thresholds
python scripts/system_health_monitor.py

# Custom thresholds and log path
python scripts/system_health_monitor.py --cpu-threshold 75 --memory-threshold 85 --disk-threshold 80 --log-file logs/system_health.log

# Continuous monitoring (every 60s, 5 iterations; --count 0 runs indefinitely)
python scripts/system_health_monitor.py --interval 60 --count 5
```

### Expected Output

Healthy system:
```text
SYSTEM HEALTH REPORT
-------------------------
CPU Usage: 45.0% - NORMAL
Memory Usage: 60.0% - NORMAL
Disk Usage: 75.0% - NORMAL
Running Processes: 120

Overall Status: HEALTHY
```

Threshold exceeded (exit code `1`, alert logged as `WARNING`):
```text
SYSTEM HEALTH REPORT
-------------------------
CPU Usage: 13.4% - NORMAL
Memory Usage: 90.3% - WARNING
Disk Usage: 56.0% - NORMAL
Running Processes: 3

Overall Status: WARNING

WARNING: Memory Usage is 90.3%, exceeding threshold of 80.0%
```

---

## 13. Problem Statement 2: Application Health Checker

Script: [scripts/application_health_checker.py](scripts/application_health_checker.py)

Sends HTTP/HTTPS requests, checks status codes (200–399 considered `UP`), measures response time, handles timeouts/connection/SSL errors, logs results to `logs/application_health.log`, and supports repeated polling.

### Usage

```bash
# Basic check
python scripts/application_health_checker.py https://example.com

# Custom timeout, repeated checks every 10s (3 times)
python scripts/application_health_checker.py https://example.com --timeout 5 --interval 10 --count 3

# Expect a specific HTTP status code
python scripts/application_health_checker.py https://example.com --expected-status 200
```

### Expected Output

Available endpoint (exit code `0`):
```text
APPLICATION HEALTH REPORT
-------------------------
Application URL: https://example.com
HTTP Status Code: 200
Response Time: 0.16 seconds
Application Status: UP
```

Unavailable endpoint (exit code `1`):
```text
APPLICATION HEALTH REPORT
-------------------------
Application URL: http://127.0.0.1:59999
HTTP Status Code: N/A
Response Time: 2.02 seconds
Application Status: DOWN
Reason: Request timed out after 2.00 seconds
```

---

## 14. Testing Results

Actual checks executed during implementation on Windows (Python 3.11.1):

| Check | Status | Notes |
|---|---|---|
| `pytest -v tests/` | **PASSED** | 17/17 unit tests passed in 1.31s |
| `system_health_monitor.py` (default 80%) | **PASSED** | Detected live high memory (`90.3% - WARNING`), logged alert, exited `1` |
| `system_health_monitor.py` (`--*-threshold 99`) | **PASSED** | Reported `Overall Status: HEALTHY`, exited `0` |
| `application_health_checker.py https://example.com` | **PASSED** | `HTTP Status Code: 200`, `Response Time: 0.16 seconds`, `UP`, exited `0` |
| `application_health_checker.py http://127.0.0.1:59999` | **PASSED** | Handled timeout cleanly, reported `DOWN`, logged warning, exited `1` |
| `application_health_checker.py` repeated mode | **PASSED** | Executed 2 checks with `--interval 0.2 --count 2` |
| Kubernetes YAML & semantic validation | **PASSED** | All manifests, workflow YAML, TLS template, selectors, ports & refs valid |
| `wisecow.sh` syntax & LF check | **PASSED** | `bash -n wisecow.sh` exited `0`; zero CR (`\r`) bytes |
| `docker build -t wisecow:local .` | **PASSED** | Built cleanly on Docker 29.6.2 (`126MB`, zero useradd warnings) |
| Docker container startup & non-root UID | **PASSED** | `docker exec wisecow-app id` → `uid=10001(wisecow) gid=10001(wisecow)` |
| Container HTTP test (`curl` & health checker) | **PASSED** | `curl` returned `HTTP/1.1 200` + cowsay `<pre>` (`exit 0`); `application_health_checker.py http://127.0.0.1:4499` → `HTTP 200`, `0.08s`, `UP` (`exit 0`) |
| Live Kubernetes deploy / TLS issuance | **NOT RUN** | No Kubernetes cluster context configured on this workstation |

---

## 15. Troubleshooting

- **Missing Python module (`psutil` / `requests`):** Run `pip install -r requirements.txt`.
- **Docker daemon connection refused:** Start Docker Desktop (or `sudo systemctl start docker` on Linux) before running `docker build`.
- **Wisecow container exits immediately on Windows builds:** Ensure LF line endings (`wisecow.sh` uses LF via `.gitattributes` and Dockerfile strips `\r`).
- **Kubernetes Deployment `ImagePullBackOff`:** Replace `OWNER` in `kubernetes/deployment.yaml` or configure `imagePullSecrets` for private GHCR packages.
- **GitHub Actions CD job skipped:** Expected when `KUBECONFIG` secret is not yet added.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for more troubleshooting entries.

---

## 16. Conclusion

This repository delivers a complete, secure, and well-documented implementation of both AccuKnox DevOps Trainee Practical Assessment problem statements: a production-hardened containerized Wisecow deployment with Kubernetes manifests, TLS setup, and GitHub Actions CI/CD, alongside thoroughly tested Python health monitoring and application uptime scripts.
