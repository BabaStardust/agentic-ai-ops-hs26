---
id: cloud-run-vs-gke
title: "Cloud Run vs. GKE"
tags: [deployment, exam]
source: "Agentic_AI_Operations_Drehbuch.pdf"
links:
  - observability
---

# Cloud Run vs. GKE

| | Cloud Run | GKE |
|---|---|---|
| Operations | serverless, fully managed | managed Kubernetes, configure clusters/nodes/workloads |
| Know-how | no Kubernetes knowledge | Kubernetes knowledge needed |
| Scaling | per request, scale to zero | HPA/VPA, cluster autoscaler, fine-grained |
| Flexibility | limited | full control (network, storage, GPUs, sidecars) |
| State | stateless | complex stateful workloads |
| Cost | pay per use | pay for cluster resources |
| Typical use | APIs, agent backends, irregular load | large microservice platforms, stateful services |
Exam MC: GKE advantages = stateful workloads + flexibility/control (not "no configuration", not "no Kubernetes knowledge").
