# Wisecow Deployment Guide

This guide walks through deploying the **Wisecow** application from local Docker execution to a production-style Kubernetes cluster with TLS termination and automated GitHub Actions CI/CD.

## Table of Contents

1. [Deployment Architecture](#1-deployment-architecture)
2. [Prerequisites](#2-prerequisites)
3. [Step 1: Local Docker Build and Verification](#3-step-1-local-docker-build-and-verification)
4. [Step 2: Container Registry Setup (GHCR)](#4-step-2-container-registry-setup-ghcr)
5. [Step 3: Kubernetes Cluster Deployment](#5-step-3-kubernetes-cluster-deployment)
6. [Step 4: Service Verification and Access](#6-step-4-service-verification-and-access)
7. [Step 5: TLS Configuration (HTTPS)](#7-step-5-tls-configuration-https)
8. [Step 6: GitHub Actions CI/CD and Secrets](#8-step-6-github-actions-cicd-and-secrets)
9. [Step 7: Post-Deployment Health Checks](#9-step-7-post-deployment-health-checks)
10. [Rollback and Cleanup](#10-rollback-and-cleanup)
11. [Troubleshooting](#11-troubleshooting)

---

## 1. Deployment Architecture

```mermaid
flowchart LR
    Dev["Developer Push to main"] --> GHA["GitHub Actions CI/CD"]
    GHA --> Val["Validate: bash -n, pytest, YAML, kubeconform"]
    Val --> Build["Docker Build & Smoke Test"]
    Build --> GHCR["GHCR (SHA + latest tags)"]
    GHCR --> CD["Optional CD Job (if KUBECONFIG set)"]
    CD --> K8s["Kubernetes Cluster (ns: wisecow)"]

    User["Client Browser / curl"] --> Ingress["NGINX Ingress Controller (HTTPS :443)"]
    CertMgr["cert-manager / Let's Encrypt"] -. "issues & renews" .-> TLSSecret["Secret: wisecow-tls-secret"]
    TLSSecret --> Ingress
    Ingress --> Svc["Service: wisecow-service (:80 -> :4499)"]
    Svc --> Pod1["Pod: wisecow (:4499)"]
    Svc --> Pod2["Pod: wisecow (:4499)"]
    CM["ConfigMap: wisecow-config"] --> Pod1
    CM --> Pod2
```

---

## 2. Prerequisites

- **Docker Engine** or **Docker Desktop** (for local container builds/tests)
- **kubectl** configured against a target Kubernetes cluster (local: `kind`, `minikube`, Docker Desktop K8s; or cloud: EKS, GKE, AKS)
- **NGINX Ingress Controller** installed in the cluster (required for `kubernetes/ingress.yaml`)
- **cert-manager** (optional, required only for automated Let's Encrypt certificates)
- **Python 3.10+** with dependencies from `requirements.txt` (for health monitoring scripts)
- **GitHub Repository** with GitHub Actions enabled

---

## 3. Step 1: Local Docker Build and Verification

Build the production image locally:

```bash
docker build -t wisecow:local .
```

Run the container in detached mode:

```bash
docker run -d --name wisecow-app -p 4499:4499 wisecow:local
```

Verify the container is running as a non-root user (`10001`), inspect logs, and test the HTTP endpoint:

```bash
docker ps --filter name=wisecow-app
docker exec wisecow-app id
docker logs wisecow-app
curl -i http://localhost:4499
```

> **Note on Wisecow HTTP framing:** The upstream `wisecow.sh` sends `HTTP/1.1 200` followed by blank lines without a `Content-Length` header and closes the connection via `nc -lN`. If strict clients complain, use `curl --http0.9 -s http://localhost:4499` or inspect via `printf 'GET / HTTP/1.1\r\nHost: localhost\r\n\r\n' | nc 127.0.0.1 4499`.

Stop and remove the test container when finished:

```bash
docker rm -f wisecow-app
```

---

## 4. Step 2: Container Registry Setup (GHCR)

The GitHub Actions workflow pushes container images dynamically to GitHub Container Registry:

```text
ghcr.io/<lowercase-github-owner>/<repository-name>:<commit-sha>
ghcr.io/<lowercase-github-owner>/<repository-name>:latest
```

To push manually from your workstation (optional):

```bash
# Authenticate using a Personal Access Token with write:packages scope
echo "$GITHUB_TOKEN" | docker login ghcr.io -u <YOUR_GITHUB_USERNAME> --password-stdin

docker build -t ghcr.io/<lowercase-owner>/accuknox-devops-trainee-assessment:latest .
docker push ghcr.io/<lowercase-owner>/accuknox-devops-trainee-assessment:latest
```

If your GHCR package is **private**, create an `imagePullSecret` in the `wisecow` namespace and uncomment `imagePullSecrets` in `kubernetes/deployment.yaml`:

```bash
kubectl create namespace wisecow --dry-run=client -o yaml | kubectl apply -f -

kubectl create secret docker-registry ghcr-pull-secret \
  --docker-server=ghcr.io \
  --docker-username=<YOUR_GITHUB_USERNAME> \
  --docker-password=<PAT_WITH_READ_PACKAGES> \
  --namespace=wisecow
```

If the repository and package are **public**, no `imagePullSecret` is required.

---

## 5. Step 3: Kubernetes Cluster Deployment

### 5.1 Update image and domain placeholders

Before applying manifests manually:

1. In `kubernetes/deployment.yaml`, replace `OWNER` with your lowercase GitHub username (or let the CD workflow update it automatically via `kubectl set image`).
2. In `kubernetes/ingress.yaml`, replace `wisecow.example.com` with your real domain (or `wisecow.local` for local `/etc/hosts` testing).

### 5.2 Apply manifests in order

```bash
kubectl apply -f kubernetes/namespace.yaml
kubectl apply -f kubernetes/configmap.yaml
kubectl apply -f kubernetes/deployment.yaml
kubectl apply -f kubernetes/service.yaml
kubectl apply -f kubernetes/ingress.yaml
```

### 5.3 Wait for rollout completion

```bash
kubectl rollout status deployment/wisecow-deployment -n wisecow --timeout=180s
kubectl get all,ingress -n wisecow
```

---

## 6. Step 4: Service Verification and Access

### Option A: Port-forwarding (quickest local verification)

```bash
kubectl port-forward service/wisecow-service 4499:80 -n wisecow
```

Open `http://localhost:4499` in your browser or run:

```bash
curl -i http://localhost:4499
```

### Option B: Via NGINX Ingress Controller

1. Ensure the Ingress Controller is installed:

   ```bash
   kubectl get pods -n ingress-nginx
   ```

2. Get the Ingress address:

   ```bash
   kubectl get ingress wisecow-ingress -n wisecow
   ```

3. Map the hostname in DNS (production) or `/etc/hosts` (local):

   ```text
   <INGRESS_IP>   wisecow.example.com
   ```

4. Access the application over HTTPS:

   ```bash
   curl -i https://wisecow.example.com
   ```

---

## 7. Step 5: TLS Configuration (HTTPS)

`kubernetes/ingress.yaml` enforces HTTPS redirection (`ssl-redirect` and `force-ssl-redirect`) and references the TLS Secret `wisecow-tls-secret`. Never commit private keys or real certificates to Git.

### Option A: Automated Let's Encrypt TLS via cert-manager (Production)

1. Install `cert-manager` (example for current stable release):

   ```bash
   kubectl apply -f https://github.com/cert-manager/cert-manager/releases/latest/download/cert-manager.yaml
   kubectl rollout status deployment/cert-manager -n cert-manager --timeout=180s
   kubectl rollout status deployment/cert-manager-webhook -n cert-manager --timeout=180s
   ```

2. Edit `kubernetes/cluster-issuer.yaml` and replace `your-email@example.com` with your email address, then apply it:

   ```bash
   kubectl apply -f kubernetes/cluster-issuer.yaml
   ```

3. Ensure your domain DNS `A`/`CNAME` record resolves publicly to the Ingress Controller external IP on ports 80 and 443.

4. Apply `kubernetes/ingress.yaml` and monitor certificate issuance:

   ```bash
   kubectl get certificate,certificaterequest,order,challenge -n wisecow
   kubectl describe certificate wisecow-tls-secret -n wisecow
   ```

### Option B: Manual TLS Secret from Your Own Certificate

If you already have a certificate (`tls.crt`) and private key (`tls.key`):

```bash
kubectl create secret tls wisecow-tls-secret \
  --cert=/path/to/tls.crt \
  --key=/path/to/tls.key \
  --namespace=wisecow
```

> If using a manual secret, comment out the `cert-manager.io/cluster-issuer` annotation in `kubernetes/ingress.yaml` so cert-manager does not attempt to overwrite it.

### Option C: Self-Signed Certificate (Local Testing Only)

```bash
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /tmp/wisecow-tls.key \
  -out /tmp/wisecow-tls.crt \
  -subj "/CN=wisecow.local/O=Wisecow" \
  -addext "subjectAltName=DNS:wisecow.local"

kubectl create secret tls wisecow-tls-secret \
  --cert=/tmp/wisecow-tls.crt \
  --key=/tmp/wisecow-tls.key \
  --namespace=wisecow

rm -f /tmp/wisecow-tls.key /tmp/wisecow-tls.crt
```

Verify TLS handshake and HTTP-to-HTTPS redirect:

```bash
# Confirm HTTP redirects to HTTPS (308 Permanent Redirect)
curl -I http://wisecow.local

# Confirm HTTPS works (-k only needed for self-signed certs)
curl -vk https://wisecow.local
```

See `kubernetes/tls-secret.yaml.example` for the reference manifest structure (placeholders only).

---

## 8. Step 6: GitHub Actions CI/CD and Secrets

Workflow file: `.github/workflows/ci-cd.yaml`

### Pipeline Stages

1. **validate** — Checks `wisecow.sh` syntax (`bash -n`), compiles Python scripts, runs `pytest`, validates Kubernetes YAML structure with PyYAML, and validates schemas with `kubeconform`.
2. **build-and-push** — Builds the Docker image, runs a live smoke test asserting non-root execution (`UID != 0`) and HTTP response containing `<pre>`, and on pushes to `main` pushes images tagged with the commit SHA and `latest` to GHCR.
3. **deploy-kubernetes** — Runs only on pushes to `main` (or manual dispatch). Checks if the `KUBECONFIG` secret exists:
   - If present: writes kubeconfig safely to `$RUNNER_TEMP/kubeconfig` (`chmod 600`), applies manifests, updates the deployment image to the newly built SHA tag, waits for rollout completion, prints status summary, and removes the temporary kubeconfig file.
   - If absent: skips deployment cleanly without failing the build and posts a clear notice in the GitHub Actions job summary.

### Required Repository Settings & Secrets

| Setting / Secret | Purpose | Required? |
|---|---|---|
| `GITHUB_TOKEN` | Auto-provided by GitHub Actions for GHCR push (`packages: write`) | Automatic |
| `KUBECONFIG` | Base64-encoded (or raw YAML) kubeconfig for target cluster CD | Optional (enables CD) |

To encode your kubeconfig for the `KUBECONFIG` secret:

- **Linux/macOS:** `base64 -w 0 ~/.kube/config`
- **PowerShell:** `[Convert]::ToBase64String([IO.File]::ReadAllBytes("$HOME\.kube\config"))`

Add it in GitHub under **Settings → Secrets and variables → Actions → New repository secret**.

> **Security Note:** Never commit kubeconfig files, private keys, or Personal Access Tokens. All sensitive patterns are excluded in `.gitignore`.

---

## 9. Step 7: Post-Deployment Health Checks

Run the monitoring scripts against the host and deployed endpoint:

```bash
pip install -r requirements.txt

# Check local host CPU, memory, disk, and process count
python scripts/system_health_monitor.py

# Check live Wisecow endpoint (use --insecure only for self-signed local certs)
python scripts/application_health_checker.py https://wisecow.example.com --timeout 10
```

---

## 10. Rollback and Cleanup

Rollback to a previous Deployment revision:

```bash
kubectl rollout history deployment/wisecow-deployment -n wisecow
kubectl rollout undo deployment/wisecow-deployment -n wisecow
```

Remove all Wisecow resources from the cluster:

```bash
kubectl delete namespace wisecow
```

---

## 11. Troubleshooting

| Symptom | Likely Cause | Resolution |
|---|---|---|
| `exec /app/wisecow.sh: no such file or directory` | CRLF line endings | Ensure `.gitattributes` enforces LF; Dockerfile also runs `sed -i 's/\r$//'`. |
| `fortune: command not found` or `cowsay: command not found` | `/usr/games` missing from `PATH` | Verified fixed via `ENV PATH="/usr/games:${PATH}"` in Dockerfile. |
| `ImagePullBackOff` in Kubernetes | Wrong image owner or private GHCR package | Update image owner in `deployment.yaml` or add `ghcr-pull-secret`. |
| `CrashLoopBackOff` with permission error on `response` | Read-only `/app` or wrong UID | Keep `readOnlyRootFilesystem: false` and `runAsUser: 10001`. |
| Ingress returns `404` or `503` | Ingress controller missing or Host mismatch | Verify `ingress-nginx` pods and match `Host` header / DNS entry. |
| cert-manager challenge stuck `Pending` | DNS not pointing to cluster or port 80 blocked | Verify public DNS resolution and firewall rules for ACME HTTP-01 challenge. |
| CD job skipped in GitHub Actions | `KUBECONFIG` secret not configured | Expected behavior until a cluster `KUBECONFIG` secret is added. |
