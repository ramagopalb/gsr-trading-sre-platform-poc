"""
tests/test_ansible_orchestrator.py
Tests for ansible_orchestrator module.
"""

import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ansible_orchestrator import (
    InventoryHost, Inventory, AnsibleTask, Playbook, PlaybookRunner, RunResult
)


class TestInventoryHost(unittest.TestCase):
    def test_basic_creation(self):
        h = InventoryHost("web-01", "192.168.1.1")
        self.assertEqual(h.hostname, "web-01")
        self.assertEqual(h.ip, "192.168.1.1")

    def test_default_groups_empty(self):
        h = InventoryHost("web-01", "192.168.1.1")
        self.assertEqual(h.groups, [])

    def test_default_variables_empty(self):
        h = InventoryHost("web-01", "192.168.1.1")
        self.assertEqual(h.variables, {})

    def test_custom_groups(self):
        h = InventoryHost("web-01", "192.168.1.1", groups=["webservers", "prod"])
        self.assertIn("webservers", h.groups)

    def test_add_variable(self):
        h = InventoryHost("web-01", "192.168.1.1")
        h.add_variable("env", "production")
        self.assertEqual(h.variables["env"], "production")

    def test_add_variable_overwrite(self):
        h = InventoryHost("web-01", "192.168.1.1", variables={"env": "dev"})
        h.add_variable("env", "prod")
        self.assertEqual(h.variables["env"], "prod")

    def test_in_group_true(self):
        h = InventoryHost("web-01", "192.168.1.1", groups=["webservers"])
        self.assertTrue(h.in_group("webservers"))

    def test_in_group_false(self):
        h = InventoryHost("web-01", "192.168.1.1", groups=["webservers"])
        self.assertFalse(h.in_group("dbservers"))

    def test_to_dict_keys(self):
        h = InventoryHost("web-01", "192.168.1.1")
        d = h.to_dict()
        self.assertIn("hostname", d)
        self.assertIn("ip", d)
        self.assertIn("groups", d)
        self.assertIn("variables", d)

    def test_to_dict_values(self):
        h = InventoryHost("web-01", "10.0.0.1", groups=["web"], variables={"k": "v"})
        d = h.to_dict()
        self.assertEqual(d["hostname"], "web-01")
        self.assertEqual(d["ip"], "10.0.0.1")
        self.assertEqual(d["groups"], ["web"])
        self.assertEqual(d["variables"], {"k": "v"})


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory("production")
        self.h1 = InventoryHost("web-01", "10.0.0.1", groups=["webservers"])
        self.h2 = InventoryHost("db-01", "10.0.0.2", groups=["dbservers"])
        self.h3 = InventoryHost("web-02", "10.0.0.3", groups=["webservers"])

    def test_name(self):
        self.assertEqual(self.inv.name, "production")

    def test_add_host(self):
        self.inv.add_host(self.h1)
        self.assertEqual(self.inv.host_count, 1)

    def test_get_host(self):
        self.inv.add_host(self.h1)
        self.assertIs(self.inv.get_host("web-01"), self.h1)

    def test_get_host_nonexistent(self):
        self.assertIsNone(self.inv.get_host("ghost"))

    def test_get_group(self):
        self.inv.add_host(self.h1)
        self.inv.add_host(self.h2)
        self.inv.add_host(self.h3)
        web_hosts = self.inv.get_group("webservers")
        self.assertEqual(len(web_hosts), 2)

    def test_get_group_empty(self):
        self.inv.add_host(self.h1)
        self.assertEqual(self.inv.get_group("nonexistent"), [])

    def test_host_count_initial_zero(self):
        self.assertEqual(self.inv.host_count, 0)

    def test_group_names(self):
        self.inv.add_host(self.h1)
        self.inv.add_host(self.h2)
        names = self.inv.group_names
        self.assertIn("webservers", names)
        self.assertIn("dbservers", names)

    def test_group_names_empty_inventory(self):
        self.assertEqual(self.inv.group_names, set())

    def test_group_names_unique(self):
        self.inv.add_host(self.h1)
        self.inv.add_host(self.h3)
        # Both in "webservers" but should appear once
        self.assertEqual(len(self.inv.group_names), 1)


class TestAnsibleTask(unittest.TestCase):
    def test_basic_creation(self):
        t = AnsibleTask("Install nginx", "apt", {"name": "nginx"})
        self.assertEqual(t.name, "Install nginx")
        self.assertEqual(t.module, "apt")

    def test_default_args_empty(self):
        t = AnsibleTask("ping", "ping")
        self.assertEqual(t.args, {})

    def test_to_dict_keys(self):
        t = AnsibleTask("Install nginx", "apt", {"name": "nginx"})
        d = t.to_dict()
        self.assertIn("name", d)
        self.assertIn("module", d)
        self.assertIn("args", d)

    def test_to_dict_values(self):
        t = AnsibleTask("Install nginx", "apt", {"name": "nginx", "state": "present"})
        d = t.to_dict()
        self.assertEqual(d["name"], "Install nginx")
        self.assertEqual(d["module"], "apt")
        self.assertEqual(d["args"]["name"], "nginx")

    def test_to_dict_empty_args(self):
        t = AnsibleTask("Ping all", "ping")
        d = t.to_dict()
        self.assertEqual(d["args"], {})


class TestPlaybook(unittest.TestCase):
    def setUp(self):
        self.pb = Playbook("deploy-web", "webservers")

    def test_name(self):
        self.assertEqual(self.pb.name, "deploy-web")

    def test_hosts_pattern(self):
        self.assertEqual(self.pb.hosts_pattern, "webservers")

    def test_add_task(self):
        t = AnsibleTask("ping", "ping")
        self.pb.add_task(t)
        self.assertEqual(self.pb.task_count, 1)

    def test_task_count_initial_zero(self):
        self.assertEqual(self.pb.task_count, 0)

    def test_add_variable(self):
        self.pb.add_variable("app_version", "1.2.3")
        self.assertEqual(self.pb._variables["app_version"], "1.2.3")

    def test_to_dict_keys(self):
        d = self.pb.to_dict()
        self.assertIn("name", d)
        self.assertIn("hosts", d)
        self.assertIn("tasks", d)
        self.assertIn("variables", d)

    def test_to_dict_hosts(self):
        d = self.pb.to_dict()
        self.assertEqual(d["hosts"], "webservers")

    def test_to_dict_tasks_list(self):
        self.pb.add_task(AnsibleTask("ping", "ping"))
        d = self.pb.to_dict()
        self.assertEqual(len(d["tasks"]), 1)
        self.assertIsInstance(d["tasks"][0], dict)

    def test_to_dict_variables(self):
        self.pb.add_variable("k", "v")
        d = self.pb.to_dict()
        self.assertEqual(d["variables"]["k"], "v")

    def test_multiple_tasks(self):
        for i in range(3):
            self.pb.add_task(AnsibleTask(f"task{i}", "ping"))
        self.assertEqual(self.pb.task_count, 3)


class TestPlaybookRunner(unittest.TestCase):
    def setUp(self):
        self.inv = Inventory("prod")
        self.inv.add_host(InventoryHost("web-01", "10.0.0.1", groups=["webservers"]))
        self.inv.add_host(InventoryHost("web-02", "10.0.0.2", groups=["webservers"]))
        self.inv.add_host(InventoryHost("db-01", "10.0.0.3", groups=["dbservers"]))
        self.runner = PlaybookRunner(self.inv)

    def test_run_returns_result(self):
        pb = Playbook("deploy", "webservers")
        result = self.runner.run(pb)
        self.assertIsNotNone(result)

    def test_run_history_appended(self):
        pb = Playbook("deploy", "webservers")
        self.runner.run(pb)
        self.assertEqual(len(self.runner.run_history), 1)

    def test_run_with_target_hosts(self):
        pb = Playbook("deploy", "all")
        result = self.runner.run(pb, target_hosts=["web-01"])
        self.assertEqual(result.host_count, 1)

    def test_run_all_hosts_in_group(self):
        pb = Playbook("deploy", "webservers")
        result = self.runner.run(pb)
        self.assertEqual(result.host_count, 2)

    def test_run_success(self):
        pb = Playbook("deploy", "webservers")
        result = self.runner.run(pb)
        self.assertTrue(result.success)

    def test_run_task_results(self):
        pb = Playbook("deploy", "webservers")
        pb.add_task(AnsibleTask("ping", "ping"))
        pb.add_task(AnsibleTask("install", "apt"))
        result = self.runner.run(pb)
        self.assertEqual(result.task_count, 2)

    def test_run_history_multiple(self):
        pb = Playbook("deploy", "webservers")
        self.runner.run(pb)
        self.runner.run(pb)
        self.assertEqual(len(self.runner.run_history), 2)


class TestRunResult(unittest.TestCase):
    def test_host_count(self):
        result = RunResult("deploy", ["h1", "h2", "h3"], True, [])
        self.assertEqual(result.host_count, 3)

    def test_task_count(self):
        task_results = [
            {"name": "t1", "success": True},
            {"name": "t2", "success": True},
        ]
        result = RunResult("deploy", ["h1"], True, task_results)
        self.assertEqual(result.task_count, 2)

    def test_failed_tasks_empty_when_all_succeed(self):
        task_results = [
            {"name": "t1", "success": True},
            {"name": "t2", "success": True},
        ]
        result = RunResult("deploy", ["h1"], True, task_results)
        self.assertEqual(result.failed_tasks, [])

    def test_failed_tasks_returns_failed(self):
        task_results = [
            {"name": "t1", "success": True},
            {"name": "t2", "success": False},
            {"name": "t3", "success": False},
        ]
        result = RunResult("deploy", ["h1"], False, task_results)
        self.assertEqual(len(result.failed_tasks), 2)

    def test_playbook_name(self):
        result = RunResult("my-playbook", [], True, [])
        self.assertEqual(result.playbook_name, "my-playbook")

    def test_success_flag(self):
        result = RunResult("deploy", [], True, [])
        self.assertTrue(result.success)

    def test_host_count_empty(self):
        result = RunResult("deploy", [], True, [])
        self.assertEqual(result.host_count, 0)

    def test_task_count_empty(self):
        result = RunResult("deploy", ["h1"], True, [])
        self.assertEqual(result.task_count, 0)


if __name__ == "__main__":
    unittest.main()
