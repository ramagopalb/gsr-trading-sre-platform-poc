"""
tests/test_linux_profiler.py
Tests for linux_profiler module.
"""

import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from linux_profiler import (
    ProcessInfo, SystemMetrics, PerformanceProfiler,
    EBPFTrace, KernelParameter, TuningRecommendation
)


class TestProcessInfo(unittest.TestCase):
    def test_basic_creation(self):
        p = ProcessInfo(1234, "nginx", 5.0, 256.0)
        self.assertEqual(p.pid, 1234)
        self.assertEqual(p.name, "nginx")

    def test_cpu_pct(self):
        p = ProcessInfo(1, "proc", 42.5, 100.0)
        self.assertEqual(p.cpu_pct, 42.5)

    def test_mem_mb(self):
        p = ProcessInfo(1, "proc", 5.0, 512.0)
        self.assertEqual(p.mem_mb, 512.0)

    def test_default_state_running(self):
        p = ProcessInfo(1, "proc", 5.0, 100.0)
        self.assertEqual(p.state, "running")

    def test_is_zombie_false_running(self):
        p = ProcessInfo(1, "proc", 5.0, 100.0, state="running")
        self.assertFalse(p.is_zombie)

    def test_is_zombie_false_sleeping(self):
        p = ProcessInfo(1, "proc", 0.0, 50.0, state="sleeping")
        self.assertFalse(p.is_zombie)

    def test_is_zombie_true(self):
        p = ProcessInfo(1, "proc", 0.0, 0.0, state="zombie")
        self.assertTrue(p.is_zombie)

    def test_is_zombie_false_stopped(self):
        p = ProcessInfo(1, "proc", 0.0, 50.0, state="stopped")
        self.assertFalse(p.is_zombie)

    def test_memory_gb(self):
        p = ProcessInfo(1, "proc", 5.0, 2048.0)
        self.assertAlmostEqual(p.memory_gb, 2.0)

    def test_memory_gb_less_than_gb(self):
        p = ProcessInfo(1, "proc", 5.0, 512.0)
        self.assertAlmostEqual(p.memory_gb, 0.5)

    def test_memory_gb_zero(self):
        p = ProcessInfo(1, "proc", 5.0, 0.0)
        self.assertEqual(p.memory_gb, 0.0)


class TestSystemMetrics(unittest.TestCase):
    def setUp(self):
        self.sm = SystemMetrics("prod-host-01")

    def test_hostname(self):
        self.assertEqual(self.sm.hostname, "prod-host-01")

    def test_cpu_avg_no_records(self):
        self.assertEqual(self.sm.cpu_avg, 0.0)

    def test_record_cpu_single(self):
        self.sm.record_cpu(75.0)
        self.assertEqual(self.sm.cpu_avg, 75.0)

    def test_cpu_avg_multiple(self):
        self.sm.record_cpu(50.0)
        self.sm.record_cpu(100.0)
        self.assertAlmostEqual(self.sm.cpu_avg, 75.0)

    def test_memory_pct_no_record(self):
        self.assertEqual(self.sm.memory_pct, 0.0)

    def test_record_memory(self):
        self.sm.record_memory(4096.0, 8192.0)
        self.assertAlmostEqual(self.sm.memory_pct, 50.0)

    def test_memory_pct_full(self):
        self.sm.record_memory(8192.0, 8192.0)
        self.assertAlmostEqual(self.sm.memory_pct, 100.0)

    def test_memory_pct_zero_total(self):
        self.sm.record_memory(0.0, 0.0)
        self.assertEqual(self.sm.memory_pct, 0.0)

    def test_disk_io_initial_zero(self):
        totals = self.sm.disk_io_total
        self.assertEqual(totals["read_mb"], 0.0)
        self.assertEqual(totals["write_mb"], 0.0)

    def test_record_disk_io(self):
        self.sm.record_disk_io(100.0, 50.0)
        totals = self.sm.disk_io_total
        self.assertAlmostEqual(totals["read_mb"], 100.0)
        self.assertAlmostEqual(totals["write_mb"], 50.0)

    def test_disk_io_accumulates(self):
        self.sm.record_disk_io(100.0, 50.0)
        self.sm.record_disk_io(200.0, 75.0)
        totals = self.sm.disk_io_total
        self.assertAlmostEqual(totals["read_mb"], 300.0)
        self.assertAlmostEqual(totals["write_mb"], 125.0)


class TestPerformanceProfiler(unittest.TestCase):
    def setUp(self):
        self.profiler = PerformanceProfiler("host-01")
        self.p1 = ProcessInfo(1, "nginx", 80.0, 512.0)
        self.p2 = ProcessInfo(2, "mysql", 40.0, 2048.0)
        self.p3 = ProcessInfo(3, "redis", 60.0, 256.0)
        self.p4 = ProcessInfo(4, "ghost1", 0.0, 0.0, state="zombie")
        self.p5 = ProcessInfo(5, "ghost2", 0.0, 0.0, state="zombie")

    def test_process_count_initial_zero(self):
        self.assertEqual(self.profiler.process_count, 0)

    def test_add_process(self):
        self.profiler.add_process(self.p1)
        self.assertEqual(self.profiler.process_count, 1)

    def test_remove_process(self):
        self.profiler.add_process(self.p1)
        self.profiler.remove_process(1)
        self.assertEqual(self.profiler.process_count, 0)

    def test_remove_nonexistent_no_error(self):
        self.profiler.remove_process(9999)

    def test_top_cpu_order(self):
        self.profiler.add_process(self.p1)
        self.profiler.add_process(self.p2)
        self.profiler.add_process(self.p3)
        top = self.profiler.top_cpu(2)
        self.assertEqual(top[0].cpu_pct, 80.0)
        self.assertEqual(top[1].cpu_pct, 60.0)

    def test_top_cpu_limit(self):
        for i in range(10):
            self.profiler.add_process(ProcessInfo(i, f"proc{i}", float(i), 100.0))
        top = self.profiler.top_cpu(3)
        self.assertEqual(len(top), 3)

    def test_top_memory_order(self):
        self.profiler.add_process(self.p1)
        self.profiler.add_process(self.p2)
        self.profiler.add_process(self.p3)
        top = self.profiler.top_memory(2)
        self.assertEqual(top[0].mem_mb, 2048.0)
        self.assertEqual(top[1].mem_mb, 512.0)

    def test_top_memory_limit(self):
        for i in range(10):
            self.profiler.add_process(ProcessInfo(i, f"proc{i}", 5.0, float(i * 100)))
        top = self.profiler.top_memory(3)
        self.assertEqual(len(top), 3)

    def test_zombie_processes(self):
        self.profiler.add_process(self.p1)
        self.profiler.add_process(self.p4)
        self.profiler.add_process(self.p5)
        zombies = self.profiler.zombie_processes
        self.assertEqual(len(zombies), 2)

    def test_zombie_processes_empty(self):
        self.profiler.add_process(self.p1)
        self.assertEqual(self.profiler.zombie_processes, [])

    def test_hostname(self):
        self.assertEqual(self.profiler.hostname, "host-01")


class TestEBPFTrace(unittest.TestCase):
    def setUp(self):
        self.trace = EBPFTrace("syscall_monitor", EBPFTrace.KPROBE)

    def test_basic_creation(self):
        self.assertEqual(self.trace.program_name, "syscall_monitor")
        self.assertEqual(self.trace.trace_type, EBPFTrace.KPROBE)

    def test_event_count_initial_zero(self):
        self.assertEqual(self.trace.event_count, 0)

    def test_record_event(self):
        self.trace.record_event("sys_read", 10)
        self.assertEqual(self.trace.event_count, 1)

    def test_events_dict(self):
        self.trace.record_event("sys_read", 5, latency_us=100)
        events = self.trace.events
        self.assertIn("sys_read", events)
        self.assertEqual(events["sys_read"]["count"], 5)

    def test_record_event_accumulates(self):
        self.trace.record_event("sys_read", 5, latency_us=100)
        self.trace.record_event("sys_read", 3, latency_us=50)
        events = self.trace.events
        self.assertEqual(events["sys_read"]["count"], 8)
        self.assertEqual(events["sys_read"]["total_latency_us"], 150)

    def test_avg_latency_us(self):
        self.trace.record_event("sys_read", 2, latency_us=200)
        avg = self.trace.avg_latency_us("sys_read")
        self.assertAlmostEqual(avg, 100.0)

    def test_avg_latency_us_nonexistent_event(self):
        avg = self.trace.avg_latency_us("nonexistent")
        self.assertEqual(avg, 0.0)

    def test_multiple_events(self):
        self.trace.record_event("sys_read", 10)
        self.trace.record_event("sys_write", 5)
        self.assertEqual(self.trace.event_count, 2)

    def test_trace_types(self):
        for ttype in [EBPFTrace.KPROBE, EBPFTrace.TRACEPOINT,
                      EBPFTrace.UPROBE, EBPFTrace.PERF_EVENT]:
            t = EBPFTrace("prog", ttype)
            self.assertEqual(t.trace_type, ttype)


class TestKernelParameter(unittest.TestCase):
    def test_basic_creation(self):
        p = KernelParameter("net.core.somaxconn", 128, 1024, "network")
        self.assertEqual(p.name, "net.core.somaxconn")

    def test_needs_tuning_true(self):
        p = KernelParameter("net.core.somaxconn", 128, 1024, "network")
        self.assertTrue(p.needs_tuning)

    def test_needs_tuning_false(self):
        p = KernelParameter("net.core.somaxconn", 1024, 1024, "network")
        self.assertFalse(p.needs_tuning)

    def test_tuning_delta_numeric(self):
        p = KernelParameter("net.core.somaxconn", 128, 1024, "network")
        self.assertAlmostEqual(p.tuning_delta, 896.0)

    def test_tuning_delta_negative(self):
        p = KernelParameter("vm.swappiness", 60, 10, "memory")
        self.assertAlmostEqual(p.tuning_delta, -50.0)

    def test_tuning_delta_non_numeric(self):
        p = KernelParameter("kernel.hostname", "old-host", "new-host", "network")
        self.assertEqual(p.tuning_delta, "N/A")

    def test_categories(self):
        for cat in [KernelParameter.NETWORK, KernelParameter.MEMORY,
                    KernelParameter.IO, KernelParameter.SECURITY]:
            p = KernelParameter("param", 0, 1, cat)
            self.assertEqual(p.category, cat)

    def test_tuning_delta_zero_when_no_change(self):
        p = KernelParameter("vm.swappiness", 60, 60, "memory")
        self.assertAlmostEqual(p.tuning_delta, 0.0)


class TestTuningRecommendation(unittest.TestCase):
    def setUp(self):
        self.tr = TuningRecommendation("prod-host-01")
        self.p_needs = KernelParameter("net.core.somaxconn", 128, 1024, "network")
        self.p_ok = KernelParameter("vm.swappiness", 10, 10, "memory")
        self.p_needs2 = KernelParameter("fs.file-max", 65536, 1000000, "io")

    def test_hostname(self):
        self.assertEqual(self.tr.hostname, "prod-host-01")

    def test_tuning_count_initial_zero(self):
        self.assertEqual(self.tr.tuning_count, 0)

    def test_add_parameter(self):
        self.tr.add_parameter(self.p_needs)
        self.assertEqual(self.tr.tuning_count, 1)

    def test_parameters_needing_tuning(self):
        self.tr.add_parameter(self.p_needs)
        self.tr.add_parameter(self.p_ok)
        self.assertEqual(len(self.tr.parameters_needing_tuning), 1)

    def test_parameters_needing_tuning_none(self):
        self.tr.add_parameter(self.p_ok)
        self.assertEqual(self.tr.parameters_needing_tuning, [])

    def test_generate_report_keys(self):
        report = self.tr.generate_report()
        self.assertIn("hostname", report)
        self.assertIn("total_params", report)
        self.assertIn("needs_tuning", report)
        self.assertIn("recommendations", report)

    def test_generate_report_hostname(self):
        report = self.tr.generate_report()
        self.assertEqual(report["hostname"], "prod-host-01")

    def test_generate_report_total_params(self):
        self.tr.add_parameter(self.p_needs)
        self.tr.add_parameter(self.p_ok)
        report = self.tr.generate_report()
        self.assertEqual(report["total_params"], 2)

    def test_generate_report_needs_tuning_count(self):
        self.tr.add_parameter(self.p_needs)
        self.tr.add_parameter(self.p_ok)
        self.tr.add_parameter(self.p_needs2)
        report = self.tr.generate_report()
        self.assertEqual(report["needs_tuning"], 2)

    def test_generate_report_recommendations_names(self):
        self.tr.add_parameter(self.p_needs)
        self.tr.add_parameter(self.p_ok)
        report = self.tr.generate_report()
        self.assertIn("net.core.somaxconn", report["recommendations"])
        self.assertNotIn("vm.swappiness", report["recommendations"])

    def test_tuning_count_multiple(self):
        self.tr.add_parameter(self.p_needs)
        self.tr.add_parameter(self.p_needs2)
        self.assertEqual(self.tr.tuning_count, 2)


if __name__ == "__main__":
    unittest.main()
