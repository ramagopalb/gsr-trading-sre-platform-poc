# GSR Trading SRE Platform POC

High-availability SRE platform implementing alert management, log pipeline automation, Terraform-based infrastructure provisioning, operational runbook orchestration, and Linux performance profiling with eBPF. Built to demonstrate SRE capabilities for GSR's trading infrastructure environment.

## Modules

- **prometheus_alertmanager.py** — Metric sampling, alert rule evaluation with duration thresholds, alert routing and inhibition
- **elk_pipeline.py** — Logstash filter pipeline, Elasticsearch indexing/search, Kibana visualization, ILM policy management
- **terraform_provisioner.py** — Multi-cloud resource provisioning (AWS/GCP/Azure), workspace management, plan/apply, cost estimation
- **ansible_orchestrator.py** — Inventory management, playbook execution, task orchestration, run history
- **linux_profiler.py** — Process profiling, system metrics, eBPF tracing, kernel parameter tuning recommendations

## Running Tests

```bash
pip install -r requirements.txt
python -m pytest tests/ -v --tb=short
```
