# Kubernetes Homework – Explanations

## Resource Management & HPA

### CPU request vs. limit

The **request** is the amount of CPU the scheduler reserves for the container (used for placing the Pod on a node and as the base of the HPA utilization percentage). The **limit** is the maximum CPU the container may use.

### CPU over the limit

The container is **throttled** (via CFS quota); it is slowed down, not killed.

### Memory over the limit

The container is **OOMKilled** (Out Of Memory Killed) and restarted by the `kubelet` (under `restartPolicy: Always`).

### Why requests matter for HPA

HPA calculates CPU utilization using the formula:

$$
\text{CPU utilization} = \frac{\text{current CPU usage}}{\text{CPU request}}
$$

Without a CPU request defined, there is no baseline percentage to compare against the `50%` target. With a `100m` request, `50%` utilization corresponds to `50m` average usage per Pod.

### Who uses the most CPU in the high-load test?

The **Python backend Pods**, because they perform the CPU-intensive prime number calculations. The load generator and Nginx mostly wait for network I/O.

### HPA formula

The HPA calculates the target number of replicas using:

$$
\text{desiredReplicas} = \lceil \text{currentReplicas} \times \frac{\text{currentUtilization}}{\text{targetUtilization}} \rceil
$$

The result is bounded by `minReplicas: 2` and `maxReplicas: 5`. Scale-down actions are delayed by a **5-minute stabilization window** to prevent rapid replica fluctuations.

---

## Fault Tolerance & Core Resources

### Deployment

Describes the desired state of the application (container image, replica count, resource specifications) and manages ReplicaSets. It handles rolling updates and rollbacks.

### ReplicaSet

Ensures that the desired number of identical Pods are running at all times, automatically recreating deleted or failed Pods.

### Service

Provides a stable virtual IP address and DNS name in front of a dynamic set of Pods (matched via labels), load-balancing incoming traffic across all ready Pods.

### Why deleting a Pod does not break the app

The **ReplicaSet** immediately notices that the actual Pod count has dropped below the desired count and schedules a replacement Pod. Meanwhile, the **Service** routes traffic only to the remaining ready Pods.

### HPA behavior when a Python Pod is deleted

The HPA only adjusts the desired replica count of the Deployment based on CPU metrics. When a Pod is deleted, the ReplicaSet recreates it, so the count briefly drops and returns to the same value without requiring HPA intervention (not-ready Pods are ignored in HPA calculations).

---

## Helm Lifecycle

### Helm uninstall

Running `helm uninstall` removes every Kubernetes resource created by the release (Deployments, ReplicaSets, Pods, Services, HPA, and ConfigMaps). The **namespace remains**, because it was created via `--create-namespace` rather than being managed as a chart resource.




## Architecture

```text
Browser / curl
     |  NodePort 31250
     v
+----------------+   http://python-backend:8123   +------------------------+
| nginx-frontend | -----------------------------> | python-backend (2-5)   |
| 1 replica      |                                | ClusterIP svc :8123    |
| ConfigMap      |                                | -> pod :5000, HPA 50%  |
+----------------+                                +------------------------+
                                                             ^
+------------------------+  http://python-backend:8123       |
| python-load-generator  | ----------------------------------+
| 1 replica, ConfigMap   |  (same image, APP_MODE=load-generator)
+------------------------+
```
