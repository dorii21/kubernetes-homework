# Two-Tier Web Application Helm Chart (`hpccfiHW`)

This Helm chart deploys a two-tier web application (Nginx frontend + Python Flask backend), a Horizontal Pod Autoscaler (HPA), and a configurable Python load generator into a Kubernetes cluster (tested on Docker Desktop Kubernetes in the `hpccfi` namespace).

## Deployed Resources

* **Nginx Frontend:** `Deployment` (1 replica), `NodePort` `Service` (port `31250`), and `ConfigMap` (`default.conf` + `index.html`)
* **Python Backend:** `Deployment` (2–5 replicas), `ClusterIP` `Service` (port `8123`), and `HorizontalPodAutoscaler` (target 50% CPU utilization)
* **Load Generator:** `Deployment` (1 replica) and `ConfigMap` controlling request concurrency, duration, and interval

## Prerequisites

* Kubernetes cluster with `metrics-server` enabled (e.g., Docker Desktop Kubernetes)
* Helm v3 installed

## Usage

### Install or Upgrade

From the repository root, run the deployment script:

```bash
./deploy.sh
