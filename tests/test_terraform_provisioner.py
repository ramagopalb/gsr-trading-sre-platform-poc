"""
tests/test_terraform_provisioner.py
Tests for terraform_provisioner module.
"""

import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from terraform_provisioner import (
    CloudResource, TerraformWorkspace, TerraformPlan,
    StateBackend, CostEstimator
)


class TestCloudResource(unittest.TestCase):
    def test_basic_creation(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        self.assertEqual(r.resource_id, "r1")
        self.assertEqual(r.provider, "AWS")

    def test_resource_type(self):
        r = CloudResource("r1", "GCP", "compute_instance", "us-central1")
        self.assertEqual(r.resource_type, "compute_instance")

    def test_region(self):
        r = CloudResource("r1", "AZURE", "vm", "eastus")
        self.assertEqual(r.region, "eastus")

    def test_default_config_empty(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        self.assertEqual(r.config, {})

    def test_update_config(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        r.update_config("instance_type", "t3.micro")
        self.assertEqual(r.config["instance_type"], "t3.micro")

    def test_update_config_overwrite(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "small"})
        r.update_config("size", "large")
        self.assertEqual(r.config["size"], "large")

    def test_to_dict_keys(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        d = r.to_dict()
        self.assertIn("resource_id", d)
        self.assertIn("provider", d)
        self.assertIn("resource_type", d)
        self.assertIn("region", d)
        self.assertIn("config", d)

    def test_to_dict_values(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1", config={"k": "v"})
        d = r.to_dict()
        self.assertEqual(d["resource_id"], "r1")
        self.assertEqual(d["config"], {"k": "v"})

    def test_config_passed_at_init(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1", config={"ami": "ami-123"})
        self.assertEqual(r.config["ami"], "ami-123")


class TestTerraformWorkspace(unittest.TestCase):
    def setUp(self):
        self.ws = TerraformWorkspace("dev-workspace", "dev")

    def test_name(self):
        self.assertEqual(self.ws.name, "dev-workspace")

    def test_environment(self):
        self.assertEqual(self.ws.environment, "dev")

    def test_add_resource(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        self.ws.add_resource(r)
        self.assertEqual(self.ws.resource_count, 1)

    def test_get_resource(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        self.ws.add_resource(r)
        self.assertIs(self.ws.get_resource("r1"), r)

    def test_get_nonexistent_resource(self):
        self.assertIsNone(self.ws.get_resource("ghost"))

    def test_remove_resource(self):
        r = CloudResource("r1", "AWS", "ec2", "us-east-1")
        self.ws.add_resource(r)
        self.ws.remove_resource("r1")
        self.assertEqual(self.ws.resource_count, 0)

    def test_remove_nonexistent_no_error(self):
        self.ws.remove_resource("ghost")
        self.assertEqual(self.ws.resource_count, 0)

    def test_list_resources_all(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "GCP", "compute", "us-central1"))
        self.assertEqual(len(self.ws.list_resources()), 2)

    def test_list_resources_by_provider(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "GCP", "compute", "us-central1"))
        aws_resources = self.ws.list_resources(provider="AWS")
        self.assertEqual(len(aws_resources), 1)
        self.assertEqual(aws_resources[0].resource_id, "r1")

    def test_resource_count_initial_zero(self):
        self.assertEqual(self.ws.resource_count, 0)

    def test_providers_used_empty(self):
        self.assertEqual(self.ws.providers_used, set())

    def test_providers_used(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "GCP", "compute", "us-central1"))
        self.ws.add_resource(CloudResource("r3", "AWS", "s3", "us-east-1"))
        self.assertEqual(self.ws.providers_used, {"AWS", "GCP"})


class TestTerraformPlan(unittest.TestCase):
    def setUp(self):
        self.ws = TerraformWorkspace("prod", "prod")
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "t2.micro"}))
        self.ws.add_resource(CloudResource("r2", "AWS", "s3", "us-east-1"))
        self.plan = TerraformPlan(self.ws)

    def test_diff_to_add(self):
        desired = [
            CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "t2.micro"}),
            CloudResource("r2", "AWS", "s3", "us-east-1"),
            CloudResource("r3", "GCP", "compute", "us-central1"),
        ]
        diff = self.plan.diff(desired)
        self.assertIn("r3", diff["to_add"])

    def test_diff_to_destroy(self):
        desired = [
            CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "t2.micro"}),
        ]
        diff = self.plan.diff(desired)
        self.assertIn("r2", diff["to_destroy"])

    def test_diff_to_change(self):
        desired = [
            CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "t3.large"}),
            CloudResource("r2", "AWS", "s3", "us-east-1"),
        ]
        diff = self.plan.diff(desired)
        self.assertIn("r1", diff["to_change"])

    def test_diff_no_changes(self):
        desired = [
            CloudResource("r1", "AWS", "ec2", "us-east-1", config={"size": "t2.micro"}),
            CloudResource("r2", "AWS", "s3", "us-east-1"),
        ]
        diff = self.plan.diff(desired)
        self.assertEqual(diff["to_add"], [])
        self.assertEqual(diff["to_destroy"], [])
        self.assertEqual(diff["to_change"], [])

    def test_apply_returns_summary(self):
        diff = {"to_add": ["r3"], "to_destroy": ["r2"], "to_change": ["r1"]}
        result = self.plan.apply(diff)
        self.assertEqual(result["added"], 1)
        self.assertEqual(result["destroyed"], 1)
        self.assertEqual(result["changed"], 1)
        self.assertTrue(result["success"])

    def test_apply_destroys_resources(self):
        diff = {"to_add": [], "to_destroy": ["r2"], "to_change": []}
        self.plan.apply(diff)
        self.assertIsNone(self.ws.get_resource("r2"))

    def test_diff_keys_present(self):
        diff = self.plan.diff([])
        self.assertIn("to_add", diff)
        self.assertIn("to_destroy", diff)
        self.assertIn("to_change", diff)


class TestStateBackend(unittest.TestCase):
    def setUp(self):
        self.backend = StateBackend("tf-state", "S3")

    def test_save_and_load_state(self):
        self.backend.save_state("dev", {"resources": ["r1"]})
        state = self.backend.load_state("dev")
        self.assertEqual(state["resources"], ["r1"])

    def test_load_nonexistent_returns_none(self):
        self.assertIsNone(self.backend.load_state("ghost"))

    def test_list_workspaces(self):
        self.backend.save_state("dev", {})
        self.backend.save_state("prod", {})
        workspaces = self.backend.list_workspaces()
        self.assertIn("dev", workspaces)
        self.assertIn("prod", workspaces)

    def test_list_workspaces_empty(self):
        self.assertEqual(self.backend.list_workspaces(), [])

    def test_lock_success(self):
        result = self.backend.lock("dev")
        self.assertTrue(result)

    def test_lock_already_locked(self):
        self.backend.lock("dev")
        result = self.backend.lock("dev")
        self.assertFalse(result)

    def test_unlock_allows_relock(self):
        self.backend.lock("dev")
        self.backend.unlock("dev")
        result = self.backend.lock("dev")
        self.assertTrue(result)

    def test_unlock_nonexistent_no_error(self):
        self.backend.unlock("ghost")  # Should not raise

    def test_backend_name(self):
        self.assertEqual(self.backend.name, "tf-state")

    def test_backend_type(self):
        self.assertEqual(self.backend.backend_type, "S3")

    def test_overwrite_state(self):
        self.backend.save_state("dev", {"v": 1})
        self.backend.save_state("dev", {"v": 2})
        self.assertEqual(self.backend.load_state("dev")["v"], 2)


class TestCostEstimator(unittest.TestCase):
    def setUp(self):
        self.estimator = CostEstimator("cost-calc")
        self.estimator.add_pricing("ec2", 0.10)
        self.estimator.add_pricing("s3", 0.02)
        self.ws = TerraformWorkspace("prod", "prod")

    def test_add_pricing(self):
        self.assertEqual(self.estimator._pricing["ec2"], 0.10)

    def test_estimate_empty_workspace(self):
        result = self.estimator.estimate(self.ws)
        self.assertEqual(result["total_hourly"], 0.0)
        self.assertEqual(result["total_monthly"], 0.0)

    def test_estimate_total_hourly(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "AWS", "s3", "us-east-1"))
        result = self.estimator.estimate(self.ws)
        self.assertAlmostEqual(result["total_hourly"], 0.12)

    def test_estimate_total_monthly(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        result = self.estimator.estimate(self.ws)
        self.assertAlmostEqual(result["total_monthly"], 0.10 * 24 * 30)

    def test_estimate_by_resource_type(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "AWS", "ec2", "us-east-1"))
        result = self.estimator.estimate(self.ws)
        self.assertAlmostEqual(result["by_resource_type"]["ec2"], 0.20)

    def test_resource_count_in_estimate(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "ec2", "us-east-1"))
        self.ws.add_resource(CloudResource("r2", "AWS", "s3", "us-east-1"))
        self.estimator.estimate(self.ws)
        self.assertEqual(self.estimator.resource_count_in_estimate, 2)

    def test_unknown_resource_type_zero_cost(self):
        self.ws.add_resource(CloudResource("r1", "AWS", "lambda", "us-east-1"))
        result = self.estimator.estimate(self.ws)
        self.assertEqual(result["total_hourly"], 0.0)

    def test_estimator_name(self):
        self.assertEqual(self.estimator.name, "cost-calc")


if __name__ == "__main__":
    unittest.main()
