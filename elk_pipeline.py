"""
elk_pipeline.py
ELK stack pipeline simulation for Upsun SRE POC.
"""

import time


class LogRecord:
    def __init__(self, source, message, level="INFO", timestamp=None, fields=None):
        self.source = source
        self.message = message
        self.level = level.upper()
        self.timestamp = timestamp if timestamp is not None else time.time()
        self.fields = fields if fields is not None else {}

    @property
    def is_error(self):
        return self.level in ("ERROR", "CRITICAL", "FATAL")


class LogstashFilter:
    GROK = "GROK"
    MUTATE = "MUTATE"
    DROP = "DROP"
    ADD_FIELD = "ADD_FIELD"
    REMOVE_FIELD = "REMOVE_FIELD"

    def __init__(self, name, filter_type):
        self.name = name
        self.filter_type = filter_type
        self.processed_count = 0

    def apply(self, record):
        """Apply filter to record. DROP returns None."""
        self.processed_count += 1

        if self.filter_type == self.DROP:
            return None
        elif self.filter_type == self.ADD_FIELD:
            record.fields[f"filter_{self.name}"] = True
            return record
        elif self.filter_type == self.REMOVE_FIELD:
            if record.fields:
                first_key = next(iter(record.fields))
                del record.fields[first_key]
            return record
        else:
            # GROK, MUTATE — return unchanged
            return record


class LogstashPipeline:
    def __init__(self, name):
        self.name = name
        self._filters = []
        self.processed_count = 0
        self.dropped_count = 0

    def add_filter(self, f):
        self._filters.append(f)

    def process(self, record):
        """Apply all filters in order. None short-circuits the pipeline."""
        self.processed_count += 1
        for f in self._filters:
            record = f.apply(record)
            if record is None:
                self.dropped_count += 1
                return None
        return record


class ElasticsearchIndex:
    def __init__(self, name, shards=1, replicas=1):
        self.name = name
        self.shards = shards
        self.replicas = replicas
        self._documents = []

    def index(self, record):
        self._documents.append(record)

    def search(self, query="", level="", source=""):
        """Filter records by query (in message), level match, source match."""
        results = self._documents
        if query:
            results = [r for r in results if query in r.message]
        if level:
            results = [r for r in results if r.level == level.upper()]
        if source:
            results = [r for r in results if r.source == source]
        return results

    @property
    def document_count(self):
        return len(self._documents)

    @property
    def error_count(self):
        return sum(1 for r in self._documents if r.is_error)

    def delete(self, source):
        """Delete all records from a given source."""
        self._documents = [r for r in self._documents if r.source != source]


class KibanaVisualization:
    LINE = "LINE"
    BAR = "BAR"
    PIE = "PIE"
    TABLE = "TABLE"
    METRIC = "METRIC"

    def __init__(self, title, viz_type, index):
        self.title = title
        self.viz_type = viz_type
        self.index = index

    def build_query(self, filters):
        return {
            "title": self.title,
            "viz_type": self.viz_type,
            "filters": filters,
            "document_count": self.index.document_count,
        }

    def refresh(self):
        return self.build_query({})


class ILMPolicy:
    PHASES = ["hot", "warm", "cold", "delete"]

    def __init__(self, name):
        self.name = name
        self._phases = {}  # phase_name -> {max_age_days, max_size_gb}

    def set_phase(self, phase, max_age_days, max_size_gb=None):
        self._phases[phase] = {
            "max_age_days": max_age_days,
            "max_size_gb": max_size_gb,
        }

    def get_phase(self, age_days):
        """Return the phase name based on age thresholds."""
        # Sort phases by max_age_days ascending
        sorted_phases = sorted(
            self._phases.items(), key=lambda x: x[1]["max_age_days"]
        )
        for phase_name, config in sorted_phases:
            if age_days <= config["max_age_days"]:
                return phase_name
        return "delete"

    @property
    def phase_count(self):
        return len(self._phases)
