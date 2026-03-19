"""
linux_profiler.py
Linux performance profiling with eBPF simulation for Upsun SRE POC.
"""


class ProcessInfo:
    RUNNING = "running"
    SLEEPING = "sleeping"
    ZOMBIE = "zombie"
    STOPPED = "stopped"

    def __init__(self, pid, name, cpu_pct, mem_mb, state="running"):
        self.pid = pid
        self.name = name
        self.cpu_pct = cpu_pct
        self.mem_mb = mem_mb
        self.state = state

    @property
    def is_zombie(self):
        return self.state == self.ZOMBIE

    @property
    def memory_gb(self):
        return self.mem_mb / 1024.0


class SystemMetrics:
    def __init__(self, hostname):
        self.hostname = hostname
        self._cpu_records = []
        self._memory_used_mb = 0.0
        self._memory_total_mb = 0.0
        self._disk_read_mb = 0.0
        self._disk_write_mb = 0.0

    def record_cpu(self, pct):
        self._cpu_records.append(pct)

    def record_memory(self, used_mb, total_mb):
        self._memory_used_mb = used_mb
        self._memory_total_mb = total_mb

    def record_disk_io(self, read_mb, write_mb):
        self._disk_read_mb += read_mb
        self._disk_write_mb += write_mb

    @property
    def cpu_avg(self):
        if not self._cpu_records:
            return 0.0
        return sum(self._cpu_records) / len(self._cpu_records)

    @property
    def memory_pct(self):
        if self._memory_total_mb == 0:
            return 0.0
        return (self._memory_used_mb / self._memory_total_mb) * 100.0

    @property
    def disk_io_total(self):
        return {
            "read_mb": self._disk_read_mb,
            "write_mb": self._disk_write_mb,
        }


class PerformanceProfiler:
    def __init__(self, hostname):
        self.hostname = hostname
        self._processes = {}  # pid -> ProcessInfo

    def add_process(self, proc):
        self._processes[proc.pid] = proc

    def remove_process(self, pid):
        self._processes.pop(pid, None)

    def top_cpu(self, n=5):
        """Return top n processes by cpu_pct descending."""
        sorted_procs = sorted(
            self._processes.values(), key=lambda p: p.cpu_pct, reverse=True
        )
        return sorted_procs[:n]

    def top_memory(self, n=5):
        """Return top n processes by mem_mb descending."""
        sorted_procs = sorted(
            self._processes.values(), key=lambda p: p.mem_mb, reverse=True
        )
        return sorted_procs[:n]

    @property
    def zombie_processes(self):
        return [p for p in self._processes.values() if p.is_zombie]

    @property
    def process_count(self):
        return len(self._processes)


class EBPFTrace:
    KPROBE = "KPROBE"
    TRACEPOINT = "TRACEPOINT"
    UPROBE = "UPROBE"
    PERF_EVENT = "PERF_EVENT"

    def __init__(self, program_name, trace_type):
        self.program_name = program_name
        self.trace_type = trace_type
        self._events = {}  # event_name -> {count, total_latency_us}

    def record_event(self, event_name, count, latency_us=0):
        if event_name not in self._events:
            self._events[event_name] = {"count": 0, "total_latency_us": 0}
        self._events[event_name]["count"] += count
        self._events[event_name]["total_latency_us"] += latency_us

    @property
    def events(self):
        return self._events

    @property
    def event_count(self):
        return len(self._events)

    def avg_latency_us(self, event_name):
        evt = self._events.get(event_name)
        if evt is None or evt["count"] == 0:
            return 0.0
        return evt["total_latency_us"] / evt["count"]


class KernelParameter:
    NETWORK = "network"
    MEMORY = "memory"
    IO = "io"
    SECURITY = "security"

    def __init__(self, name, current_value, recommended_value, category):
        self.name = name
        self.current_value = current_value
        self.recommended_value = recommended_value
        self.category = category

    @property
    def needs_tuning(self):
        return self.current_value != self.recommended_value

    @property
    def tuning_delta(self):
        try:
            return float(self.recommended_value) - float(self.current_value)
        except (TypeError, ValueError):
            return "N/A"


class TuningRecommendation:
    def __init__(self, hostname):
        self.hostname = hostname
        self._parameters = []

    def add_parameter(self, param):
        self._parameters.append(param)

    @property
    def parameters_needing_tuning(self):
        return [p for p in self._parameters if p.needs_tuning]

    @property
    def tuning_count(self):
        return len(self.parameters_needing_tuning)

    def generate_report(self):
        return {
            "hostname": self.hostname,
            "total_params": len(self._parameters),
            "needs_tuning": self.tuning_count,
            "recommendations": [p.name for p in self.parameters_needing_tuning],
        }
