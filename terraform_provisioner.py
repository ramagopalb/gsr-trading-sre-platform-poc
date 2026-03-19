"""
terraform_provisioner.py
Terraform multi-cloud provisioner simulation for Upsun SRE POC.
"""


class CloudResource:
    AWS = "AWS"
    GCP = "GCP"
    AZURE = "AZURE"

    def __init__(self, resource_id, provider, resource_type, region, config=None):
        self.resource_id = resource_id
        self.provider = provider
        self.resource_type = resource_type
        self.region = region
        self.config = config if config is not None else {}

    def update_config(self, key, value):
        self.config[key] = value

    def to_dict(self):
        return {
            "resource_id": self.resource_id,
            "provider": self.provider,
            "resource_type": self.resource_type,
            "region": self.region,
            "config": self.config,
        }


class TerraformWorkspace:
    def __init__(self, name, environment):
        self.name = name
        self.environment = environment
        self._resources = {}  # resource_id -> CloudResource

    def add_resource(self, resource):
        self._resources[resource.resource_id] = resource

    def remove_resource(self, resource_id):
        self._resources.pop(resource_id, None)

    def get_resource(self, resource_id):
        return self._resources.get(resource_id)

    def list_resources(self, provider=None):
        resources = list(self._resources.values())
        if provider:
            resources = [r for r in resources if r.provider == provider]
        return resources

    @property
    def resource_count(self):
        return len(self._resources)

    @property
    def providers_used(self):
        return {r.provider for r in self._resources.values()}


class TerraformPlan:
    def __init__(self, workspace):
        self.workspace = workspace

    def diff(self, desired):
        """
        Compare desired list of CloudResources against current workspace state.
        Returns dict with: to_add, to_destroy, to_change (lists of resource_ids).
        """
        current_ids = {r.resource_id for r in self.workspace.list_resources()}
        desired_map = {r.resource_id: r for r in desired}
        desired_ids = set(desired_map.keys())

        to_add = list(desired_ids - current_ids)
        to_destroy = list(current_ids - desired_ids)

        # to_change: in both but config differs
        to_change = []
        for rid in current_ids & desired_ids:
            current = self.workspace.get_resource(rid)
            if current.config != desired_map[rid].config:
                to_change.append(rid)

        return {
            "to_add": to_add,
            "to_destroy": to_destroy,
            "to_change": to_change,
        }

    def apply(self, diff_result):
        """Apply a diff result to the workspace. Returns summary dict."""
        added = len(diff_result.get("to_add", []))
        destroyed = len(diff_result.get("to_destroy", []))
        changed = len(diff_result.get("to_change", []))

        for rid in diff_result.get("to_destroy", []):
            self.workspace.remove_resource(rid)

        return {
            "added": added,
            "destroyed": destroyed,
            "changed": changed,
            "success": True,
        }


class StateBackend:
    S3 = "S3"
    GCS = "GCS"
    AZUREBLOB = "AZUREBLOB"
    LOCAL = "LOCAL"

    def __init__(self, name, backend_type):
        self.name = name
        self.backend_type = backend_type
        self._store = {}   # workspace_name -> state dict
        self._locks = set()

    def save_state(self, workspace_name, state):
        self._store[workspace_name] = state

    def load_state(self, workspace_name):
        return self._store.get(workspace_name)

    def list_workspaces(self):
        return list(self._store.keys())

    def lock(self, workspace_name):
        """Returns False if already locked, True if lock acquired."""
        if workspace_name in self._locks:
            return False
        self._locks.add(workspace_name)
        return True

    def unlock(self, workspace_name):
        self._locks.discard(workspace_name)


class CostEstimator:
    def __init__(self, name):
        self.name = name
        self._pricing = {}  # resource_type -> hourly_cost
        self._last_resource_count = 0

    def add_pricing(self, resource_type, hourly_cost):
        self._pricing[resource_type] = hourly_cost

    def estimate(self, workspace):
        """
        Estimate costs for all resources in workspace.
        Returns: total_hourly, total_monthly, by_resource_type.
        """
        resources = workspace.list_resources()
        self._last_resource_count = len(resources)

        by_type = {}
        total_hourly = 0.0

        for r in resources:
            cost = self._pricing.get(r.resource_type, 0.0)
            by_type[r.resource_type] = by_type.get(r.resource_type, 0.0) + cost
            total_hourly += cost

        total_monthly = total_hourly * 24 * 30

        return {
            "total_hourly": total_hourly,
            "total_monthly": total_monthly,
            "by_resource_type": by_type,
        }

    @property
    def resource_count_in_estimate(self):
        return self._last_resource_count
