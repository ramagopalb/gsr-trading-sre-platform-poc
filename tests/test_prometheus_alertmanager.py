"""
tests/test_prometheus_alertmanager.py
Tests for prometheus_alertmanager module.
"""

import time
import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prometheus_alertmanager import (
    MetricSample, AlertRule, Alert, AlertRoute, AlertManager
)


class TestMetricSample(unittest.TestCase):
    def test_basic_creation(self):
        s = MetricSample("cpu_usage", 75.0)
        self.assertEqual(s.name, "cpu_usage")
        self.assertEqual(s.value, 75.0)

    def test_default_labels_empty(self):
        s = MetricSample("cpu_usage", 75.0)
        self.assertEqual(s.labels, {})

    def test_custom_labels(self):
        s = MetricSample("cpu_usage", 75.0, labels={"host": "web-01"})
        self.assertEqual(s.labels["host"], "web-01")

    def test_default_timestamp_set(self):
        before = time.time()
        s = MetricSample("metric", 1.0)
        after = time.time()
        self.assertGreaterEqual(s.timestamp, before)
        self.assertLessEqual(s.timestamp, after)

    def test_explicit_timestamp(self):
        s = MetricSample("metric", 1.0, timestamp=1000.0)
        self.assertEqual(s.timestamp, 1000.0)

    def test_value_zero(self):
        s = MetricSample("metric", 0.0)
        self.assertEqual(s.value, 0.0)

    def test_negative_value(self):
        s = MetricSample("metric", -5.0)
        self.assertEqual(s.value, -5.0)


class TestAlertRule(unittest.TestCase):
    def test_evaluate_greater_than_true(self):
        rule = AlertRule("high_cpu", "cpu_usage > 80.0", "warning")
        sample = MetricSample("cpu_usage", 85.0)
        self.assertTrue(rule.evaluate(sample))

    def test_evaluate_greater_than_false(self):
        rule = AlertRule("high_cpu", "cpu_usage > 80.0", "warning")
        sample = MetricSample("cpu_usage", 70.0)
        self.assertFalse(rule.evaluate(sample))

    def test_evaluate_less_than_true(self):
        rule = AlertRule("low_disk", "disk_free < 10.0", "critical")
        sample = MetricSample("disk_free", 5.0)
        self.assertTrue(rule.evaluate(sample))

    def test_evaluate_less_than_false(self):
        rule = AlertRule("low_disk", "disk_free < 10.0", "critical")
        sample = MetricSample("disk_free", 15.0)
        self.assertFalse(rule.evaluate(sample))

    def test_evaluate_equal_boundary_gt(self):
        rule = AlertRule("test", "value > 5.0", "info")
        sample = MetricSample("value", 5.0)
        self.assertFalse(rule.evaluate(sample))

    def test_evaluate_just_above_boundary(self):
        rule = AlertRule("test", "value > 5.0", "info")
        sample = MetricSample("value", 5.1)
        self.assertTrue(rule.evaluate(sample))

    def test_should_fire_no_duration(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=0)
        sample = MetricSample("cpu", 90.0)
        self.assertTrue(rule.should_fire(sample))

    def test_should_fire_not_met(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=0)
        sample = MetricSample("cpu", 50.0)
        self.assertFalse(rule.should_fire(sample))

    def test_should_fire_with_duration_first_call(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=60)
        sample = MetricSample("cpu", 90.0)
        t = time.time()
        # First call: sets first_triggered, should not fire yet
        self.assertFalse(rule.should_fire(sample, current_time=t))

    def test_should_fire_with_duration_after_elapsed(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=60)
        sample = MetricSample("cpu", 90.0)
        t = 1000.0
        rule.should_fire(sample, current_time=t)
        # 61 seconds later
        self.assertTrue(rule.should_fire(sample, current_time=t + 61))

    def test_should_fire_with_duration_not_elapsed(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=60)
        sample = MetricSample("cpu", 90.0)
        t = 1000.0
        rule.should_fire(sample, current_time=t)
        self.assertFalse(rule.should_fire(sample, current_time=t + 30))

    def test_should_fire_resets_when_condition_fails(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=60)
        sample_high = MetricSample("cpu", 90.0)
        sample_low = MetricSample("cpu", 50.0)
        t = 1000.0
        rule.should_fire(sample_high, current_time=t)
        # Condition drops below threshold — resets
        rule.should_fire(sample_low, current_time=t + 10)
        # Back up — should start timer fresh
        self.assertFalse(rule.should_fire(sample_high, current_time=t + 15))

    def test_reset(self):
        rule = AlertRule("test", "cpu > 80.0", "warning", for_duration_s=60)
        sample = MetricSample("cpu", 90.0)
        t = 1000.0
        rule.should_fire(sample, current_time=t)
        rule.reset()
        self.assertIsNone(rule._first_triggered)

    def test_rule_severity(self):
        rule = AlertRule("test", "cpu > 80.0", "critical")
        self.assertEqual(rule.severity, "critical")

    def test_rule_name(self):
        rule = AlertRule("my_rule", "cpu > 80.0", "warning")
        self.assertEqual(rule.name, "my_rule")


class TestAlert(unittest.TestCase):
    def test_basic_creation(self):
        a = Alert("HighCPU", "warning")
        self.assertEqual(a.name, "HighCPU")
        self.assertEqual(a.severity, "warning")

    def test_default_labels_empty(self):
        a = Alert("HighCPU", "warning")
        self.assertEqual(a.labels, {})

    def test_custom_labels(self):
        a = Alert("HighCPU", "warning", labels={"env": "prod"})
        self.assertEqual(a.labels["env"], "prod")

    def test_default_fired_at_set(self):
        before = time.time()
        a = Alert("HighCPU", "warning")
        after = time.time()
        self.assertGreaterEqual(a.fired_at, before)
        self.assertLessEqual(a.fired_at, after)

    def test_explicit_fired_at(self):
        a = Alert("HighCPU", "warning", fired_at=1000.0)
        self.assertEqual(a.fired_at, 1000.0)

    def test_age_s(self):
        a = Alert("HighCPU", "warning", fired_at=1000.0)
        self.assertAlmostEqual(a.age_s(now=1060.0), 60.0)

    def test_age_s_default_now(self):
        a = Alert("HighCPU", "warning")
        age = a.age_s()
        self.assertGreaterEqual(age, 0.0)
        self.assertLess(age, 5.0)

    def test_age_s_zero(self):
        t = 1000.0
        a = Alert("HighCPU", "warning", fired_at=t)
        self.assertEqual(a.age_s(now=t), 0.0)


class TestAlertRoute(unittest.TestCase):
    def test_matches_all_labels(self):
        route = AlertRoute({"env": "prod", "team": "sre"}, "pagerduty")
        alert = Alert("test", "critical", labels={"env": "prod", "team": "sre"})
        self.assertTrue(route.matches(alert))

    def test_matches_partial_labels_fails(self):
        route = AlertRoute({"env": "prod", "team": "sre"}, "pagerduty")
        alert = Alert("test", "critical", labels={"env": "prod"})
        self.assertFalse(route.matches(alert))

    def test_matches_empty_matchers(self):
        route = AlertRoute({}, "default_receiver")
        alert = Alert("test", "warning", labels={"env": "dev"})
        self.assertTrue(route.matches(alert))

    def test_no_match_wrong_value(self):
        route = AlertRoute({"env": "prod"}, "pagerduty")
        alert = Alert("test", "warning", labels={"env": "dev"})
        self.assertFalse(route.matches(alert))

    def test_receiver_name(self):
        route = AlertRoute({"env": "prod"}, "slack-prod")
        self.assertEqual(route.receiver, "slack-prod")

    def test_continue_routing_default_false(self):
        route = AlertRoute({}, "receiver")
        self.assertFalse(route.continue_routing)

    def test_continue_routing_true(self):
        route = AlertRoute({}, "receiver", continue_routing=True)
        self.assertTrue(route.continue_routing)


class TestAlertManager(unittest.TestCase):
    def setUp(self):
        self.am = AlertManager("main")

    def test_name(self):
        self.assertEqual(self.am.name, "main")

    def test_route_alert_default(self):
        alert = Alert("test", "warning")
        self.assertEqual(self.am.route_alert(alert), "default")

    def test_route_alert_first_match(self):
        route = AlertRoute({"env": "prod"}, "pagerduty")
        self.am.add_route(route)
        alert = Alert("test", "critical", labels={"env": "prod"})
        self.assertEqual(self.am.route_alert(alert), "pagerduty")

    def test_route_alert_multiple_routes_first_wins(self):
        self.am.add_route(AlertRoute({"env": "prod"}, "pagerduty"))
        self.am.add_route(AlertRoute({"env": "prod"}, "slack"))
        alert = Alert("test", "critical", labels={"env": "prod"})
        self.assertEqual(self.am.route_alert(alert), "pagerduty")

    def test_route_alert_no_match_returns_default(self):
        self.am.add_route(AlertRoute({"env": "prod"}, "pagerduty"))
        alert = Alert("test", "warning", labels={"env": "dev"})
        self.assertEqual(self.am.route_alert(alert), "default")

    def test_fire_adds_alert(self):
        alert = Alert("HighCPU", "warning")
        self.am.fire(alert)
        self.assertEqual(self.am.alert_count, 1)

    def test_fire_duplicate_ignored(self):
        alert = Alert("HighCPU", "warning")
        self.am.fire(alert)
        self.am.fire(alert)
        self.assertEqual(self.am.alert_count, 1)

    def test_resolve_removes_alert(self):
        alert = Alert("HighCPU", "warning")
        self.am.fire(alert)
        self.am.resolve("HighCPU")
        self.assertEqual(self.am.alert_count, 0)

    def test_resolve_nonexistent_no_error(self):
        self.am.resolve("ghost_alert")
        self.assertEqual(self.am.alert_count, 0)

    def test_active_alerts_list(self):
        a1 = Alert("Alert1", "warning")
        a2 = Alert("Alert2", "critical")
        self.am.fire(a1)
        self.am.fire(a2)
        self.assertEqual(len(self.am.active_alerts), 2)

    def test_inhibited_matching(self):
        self.am.add_inhibit(
            source_labels={"env": "prod"},
            target_labels={"env": "prod"}
        )
        alert = Alert("test", "warning", labels={"env": "prod"})
        self.assertTrue(self.am.inhibited(alert))

    def test_inhibited_not_matching(self):
        self.am.add_inhibit(
            source_labels={"env": "prod"},
            target_labels={"env": "prod"}
        )
        alert = Alert("test", "warning", labels={"env": "dev"})
        self.assertFalse(self.am.inhibited(alert))

    def test_inhibited_no_rules(self):
        alert = Alert("test", "warning", labels={"env": "prod"})
        self.assertFalse(self.am.inhibited(alert))

    def test_alert_count_initial_zero(self):
        self.assertEqual(self.am.alert_count, 0)

    def test_multiple_fire_and_resolve(self):
        for i in range(5):
            self.am.fire(Alert(f"Alert{i}", "warning"))
        self.assertEqual(self.am.alert_count, 5)
        self.am.resolve("Alert2")
        self.assertEqual(self.am.alert_count, 4)


if __name__ == "__main__":
    unittest.main()
