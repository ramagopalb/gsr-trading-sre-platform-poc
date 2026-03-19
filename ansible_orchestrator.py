"""
ansible_orchestrator.py
Ansible runbook orchestration simulation for Upsun SRE POC.
"""


class InventoryHost:
    def __init__(self, hostname, ip, groups=None, variables=None):
        self.hostname = hostname
        self.ip = ip
        self.groups = groups if groups is not None else []
        self.variables = variables if variables is not None else {}

    def add_variable(self, k, v):
        self.variables[k] = v

    def in_group(self, group_name):
        return group_name in self.groups

    def to_dict(self):
        return {
            "hostname": self.hostname,
            "ip": self.ip,
            "groups": self.groups,
            "variables": self.variables,
        }


class Inventory:
    def __init__(self, name):
        self.name = name
        self._hosts = {}  # hostname -> InventoryHost

    def add_host(self, host):
        self._hosts[host.hostname] = host

    def get_host(self, hostname):
        return self._hosts.get(hostname)

    def get_group(self, group_name):
        return [h for h in self._hosts.values() if h.in_group(group_name)]

    @property
    def host_count(self):
        return len(self._hosts)

    @property
    def group_names(self):
        groups = set()
        for host in self._hosts.values():
            groups.update(host.groups)
        return groups


class AnsibleTask:
    def __init__(self, name, module, args=None):
        self.name = name
        self.module = module
        self.args = args if args is not None else {}

    def to_dict(self):
        return {
            "name": self.name,
            "module": self.module,
            "args": self.args,
        }


class Playbook:
    def __init__(self, name, hosts_pattern):
        self.name = name
        self.hosts_pattern = hosts_pattern
        self._tasks = []
        self._variables = {}

    def add_task(self, task):
        self._tasks.append(task)

    def add_variable(self, k, v):
        self._variables[k] = v

    @property
    def task_count(self):
        return len(self._tasks)

    def to_dict(self):
        return {
            "name": self.name,
            "hosts": self.hosts_pattern,
            "tasks": [t.to_dict() for t in self._tasks],
            "variables": self._variables,
        }


class RunResult:
    def __init__(self, playbook_name, hosts_targeted, success, task_results):
        self.playbook_name = playbook_name
        self.hosts_targeted = hosts_targeted
        self.success = success
        self.task_results = task_results  # list of dicts with at least {"name", "success"}

    @property
    def host_count(self):
        return len(self.hosts_targeted)

    @property
    def task_count(self):
        return len(self.task_results)

    @property
    def failed_tasks(self):
        return [t for t in self.task_results if not t.get("success", True)]


class PlaybookRunner:
    def __init__(self, inventory):
        self.inventory = inventory
        self.run_history = []

    def run(self, playbook, target_hosts=None):
        """
        Run playbook against target_hosts (or all matching hosts if None).
        Returns RunResult.
        """
        if target_hosts is None:
            # All hosts matching the playbook's hosts_pattern (group or "all")
            pattern = playbook.hosts_pattern
            if pattern == "all":
                hosts = [h.hostname for h in self.inventory._hosts.values()]
            else:
                hosts = [h.hostname for h in self.inventory.get_group(pattern)]
        else:
            hosts = target_hosts

        task_results = []
        for task in playbook._tasks:
            task_results.append({"name": task.name, "success": True})

        result = RunResult(
            playbook_name=playbook.name,
            hosts_targeted=hosts,
            success=True,
            task_results=task_results,
        )
        self.run_history.append(result)
        return result
