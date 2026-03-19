"""
prometheus_alertmanager.py
Prometheus AlertManager simulation for Upsun SRE POC.
"""

import time


class MetricSample:
    def __init__(self, name, value, labels=None, timestamp=None):
        self.name = name
        self.value = value
        self.labels = labels if labels is not None else {}
        self.timestamp = timestamp if timestamp is not None else time.time()


class AlertRule:
    def __init__(self, name, condition_expr, severity, for_duration_s=0):
        self.name = name
        self.condition_expr = condition_expr
        self.severity = severity
        self.for_duration_s = for_duration_s
        self._first_triggered = None

    def _parse_rhs(self):
        """Parse the right-hand side float from the condition expression."""
        parts = self.condition_expr.split()
        return float(parts[-1])

    def _get_operator(self):
        """Return the operator from the condition expression."""
        parts = self.condition_expr.split()
        return parts[1]

    def evaluate(self, sample):
        """Evaluate condition against sample value. Returns bool."""
        rhs = self._parse_rhs()
        op = self._get_operator()
        if op == ">":
            return sample.value > rhs
        elif op == "<":
            return sample.value < rhs
        elif op == ">=":
            return sample.value >= rhs
        elif op == "<=":
            return sample.value <= rhs
        elif op == "==":
            return sample.value == rhs
        return False

    def should_fire(self, sample, current_time=None):
        """Returns True only if evaluate passes AND for_duration constraint is met."""
        if current_time is None:
            current_time = time.time()

        if not self.evaluate(sample):
            self._first_triggered = None
            return False

        if self.for_duration_s == 0:
            return True

        if self._first_triggered is None:
            self._first_triggered = current_time
            return False

        elapsed = current_time - self._first_triggered
        return elapsed >= self.for_duration_s

    def reset(self):
        """Reset internal state."""
        self._first_triggered = None


class Alert:
    def __init__(self, name, severity, labels=None, fired_at=None):
        self.name = name
        self.severity = severity
        self.labels = labels if labels is not None else {}
        self.fired_at = fired_at if fired_at is not None else time.time()

    def age_s(self, now=None):
        """Return alert age in seconds."""
        if now is None:
            now = time.time()
        return now - self.fired_at


class AlertRoute:
    def __init__(self, matchers, receiver, continue_routing=False):
        self.matchers = matchers
        self.receiver = receiver
        self.continue_routing = continue_routing

    def matches(self, alert):
        """Returns True if all matchers match alert.labels."""
        for key, value in self.matchers.items():
            if alert.labels.get(key) != value:
                return False
        return True


class AlertManager:
    def __init__(self, name):
        self.name = name
        self._routes = []
        self._inhibit_rules = []
        self.active_alerts = []

    def add_route(self, route):
        self._routes.append(route)

    def add_inhibit(self, source_labels, target_labels):
        self._inhibit_rules.append({
            "source": source_labels,
            "target": target_labels
        })

    def route_alert(self, alert):
        """Return first matching route receiver, or 'default'."""
        for route in self._routes:
            if route.matches(alert):
                return route.receiver
        return "default"

    def inhibited(self, alert):
        """Returns True if any inhibit rule applies to this alert."""
        for rule in self._inhibit_rules:
            source_match = all(
                alert.labels.get(k) == v for k, v in rule["source"].items()
            )
            target_match = all(
                alert.labels.get(k) == v for k, v in rule["target"].items()
            )
            if source_match and target_match:
                return True
        return False

    def fire(self, alert):
        """Add alert to active alerts if not already present."""
        for a in self.active_alerts:
            if a.name == alert.name:
                return
        self.active_alerts.append(alert)

    def resolve(self, alert_name):
        """Remove alert by name from active alerts."""
        self.active_alerts = [a for a in self.active_alerts if a.name != alert_name]

    @property
    def alert_count(self):
        return len(self.active_alerts)
