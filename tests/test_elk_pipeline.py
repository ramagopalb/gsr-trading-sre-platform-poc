"""
tests/test_elk_pipeline.py
Tests for elk_pipeline module.
"""

import time
import unittest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from elk_pipeline import (
    LogRecord, LogstashFilter, LogstashPipeline,
    ElasticsearchIndex, KibanaVisualization, ILMPolicy
)


class TestLogRecord(unittest.TestCase):
    def test_basic_creation(self):
        r = LogRecord("app", "test message")
        self.assertEqual(r.source, "app")
        self.assertEqual(r.message, "test message")

    def test_default_level_info(self):
        r = LogRecord("app", "msg")
        self.assertEqual(r.level, "INFO")

    def test_level_uppercased(self):
        r = LogRecord("app", "msg", level="error")
        self.assertEqual(r.level, "ERROR")

    def test_is_error_false_for_info(self):
        r = LogRecord("app", "msg", level="INFO")
        self.assertFalse(r.is_error)

    def test_is_error_false_for_warning(self):
        r = LogRecord("app", "msg", level="WARNING")
        self.assertFalse(r.is_error)

    def test_is_error_true_for_error(self):
        r = LogRecord("app", "msg", level="ERROR")
        self.assertTrue(r.is_error)

    def test_is_error_true_for_critical(self):
        r = LogRecord("app", "msg", level="CRITICAL")
        self.assertTrue(r.is_error)

    def test_is_error_true_for_fatal(self):
        r = LogRecord("app", "msg", level="FATAL")
        self.assertTrue(r.is_error)

    def test_default_fields_empty(self):
        r = LogRecord("app", "msg")
        self.assertEqual(r.fields, {})

    def test_custom_fields(self):
        r = LogRecord("app", "msg", fields={"request_id": "abc123"})
        self.assertEqual(r.fields["request_id"], "abc123")

    def test_default_timestamp_set(self):
        before = time.time()
        r = LogRecord("app", "msg")
        after = time.time()
        self.assertGreaterEqual(r.timestamp, before)
        self.assertLessEqual(r.timestamp, after)

    def test_explicit_timestamp(self):
        r = LogRecord("app", "msg", timestamp=9999.0)
        self.assertEqual(r.timestamp, 9999.0)


class TestLogstashFilter(unittest.TestCase):
    def test_grok_returns_record(self):
        f = LogstashFilter("parse", LogstashFilter.GROK)
        r = LogRecord("app", "msg")
        result = f.apply(r)
        self.assertIs(result, r)

    def test_mutate_returns_record(self):
        f = LogstashFilter("mut", LogstashFilter.MUTATE)
        r = LogRecord("app", "msg")
        result = f.apply(r)
        self.assertIs(result, r)

    def test_drop_returns_none(self):
        f = LogstashFilter("drop_all", LogstashFilter.DROP)
        r = LogRecord("app", "msg")
        result = f.apply(r)
        self.assertIsNone(result)

    def test_add_field_adds_filter_key(self):
        f = LogstashFilter("enrich", LogstashFilter.ADD_FIELD)
        r = LogRecord("app", "msg")
        result = f.apply(r)
        self.assertIn("filter_enrich", result.fields)
        self.assertTrue(result.fields["filter_enrich"])

    def test_remove_field_removes_first_field(self):
        f = LogstashFilter("clean", LogstashFilter.REMOVE_FIELD)
        r = LogRecord("app", "msg", fields={"key1": "v1", "key2": "v2"})
        result = f.apply(r)
        self.assertNotIn("key1", result.fields)

    def test_remove_field_empty_fields_no_error(self):
        f = LogstashFilter("clean", LogstashFilter.REMOVE_FIELD)
        r = LogRecord("app", "msg")
        result = f.apply(r)
        self.assertIsNotNone(result)

    def test_processed_count_increments(self):
        f = LogstashFilter("parse", LogstashFilter.GROK)
        r = LogRecord("app", "msg")
        f.apply(r)
        f.apply(r)
        self.assertEqual(f.processed_count, 2)

    def test_processed_count_drop_increments(self):
        f = LogstashFilter("drop_all", LogstashFilter.DROP)
        r = LogRecord("app", "msg")
        f.apply(r)
        self.assertEqual(f.processed_count, 1)

    def test_filter_name(self):
        f = LogstashFilter("my_filter", LogstashFilter.GROK)
        self.assertEqual(f.name, "my_filter")


class TestLogstashPipeline(unittest.TestCase):
    def setUp(self):
        self.pipeline = LogstashPipeline("test_pipeline")

    def test_process_no_filters(self):
        r = LogRecord("app", "msg")
        result = self.pipeline.process(r)
        self.assertIs(result, r)

    def test_process_grok_filter(self):
        self.pipeline.add_filter(LogstashFilter("f1", LogstashFilter.GROK))
        r = LogRecord("app", "msg")
        result = self.pipeline.process(r)
        self.assertIsNotNone(result)

    def test_process_drop_returns_none(self):
        self.pipeline.add_filter(LogstashFilter("f1", LogstashFilter.DROP))
        r = LogRecord("app", "msg")
        result = self.pipeline.process(r)
        self.assertIsNone(result)

    def test_drop_increments_dropped_count(self):
        self.pipeline.add_filter(LogstashFilter("f1", LogstashFilter.DROP))
        r = LogRecord("app", "msg")
        self.pipeline.process(r)
        self.assertEqual(self.pipeline.dropped_count, 1)

    def test_processed_count_increments(self):
        r = LogRecord("app", "msg")
        self.pipeline.process(r)
        self.pipeline.process(r)
        self.assertEqual(self.pipeline.processed_count, 2)

    def test_drop_short_circuits_remaining_filters(self):
        drop_filter = LogstashFilter("dropper", LogstashFilter.DROP)
        add_filter = LogstashFilter("adder", LogstashFilter.ADD_FIELD)
        self.pipeline.add_filter(drop_filter)
        self.pipeline.add_filter(add_filter)
        r = LogRecord("app", "msg")
        self.pipeline.process(r)
        # Second filter should not have processed
        self.assertEqual(add_filter.processed_count, 0)

    def test_pipeline_name(self):
        self.assertEqual(self.pipeline.name, "test_pipeline")

    def test_multiple_filters_applied_in_order(self):
        f1 = LogstashFilter("f1", LogstashFilter.ADD_FIELD)
        f2 = LogstashFilter("f2", LogstashFilter.ADD_FIELD)
        self.pipeline.add_filter(f1)
        self.pipeline.add_filter(f2)
        r = LogRecord("app", "msg")
        result = self.pipeline.process(r)
        self.assertIn("filter_f1", result.fields)
        self.assertIn("filter_f2", result.fields)


class TestElasticsearchIndex(unittest.TestCase):
    def setUp(self):
        self.idx = ElasticsearchIndex("logs-2024")

    def test_index_adds_document(self):
        r = LogRecord("app", "msg")
        self.idx.index(r)
        self.assertEqual(self.idx.document_count, 1)

    def test_document_count_initial_zero(self):
        self.assertEqual(self.idx.document_count, 0)

    def test_search_by_query(self):
        self.idx.index(LogRecord("app", "connection refused"))
        self.idx.index(LogRecord("app", "request processed"))
        results = self.idx.search(query="connection")
        self.assertEqual(len(results), 1)

    def test_search_by_level(self):
        self.idx.index(LogRecord("app", "msg", level="ERROR"))
        self.idx.index(LogRecord("app", "msg", level="INFO"))
        results = self.idx.search(level="ERROR")
        self.assertEqual(len(results), 1)

    def test_search_by_source(self):
        self.idx.index(LogRecord("web", "msg"))
        self.idx.index(LogRecord("db", "msg"))
        results = self.idx.search(source="web")
        self.assertEqual(len(results), 1)

    def test_search_empty_returns_all(self):
        self.idx.index(LogRecord("app", "msg1"))
        self.idx.index(LogRecord("app", "msg2"))
        results = self.idx.search()
        self.assertEqual(len(results), 2)

    def test_error_count(self):
        self.idx.index(LogRecord("app", "msg", level="ERROR"))
        self.idx.index(LogRecord("app", "msg", level="CRITICAL"))
        self.idx.index(LogRecord("app", "msg", level="INFO"))
        self.assertEqual(self.idx.error_count, 2)

    def test_error_count_fatal(self):
        self.idx.index(LogRecord("app", "msg", level="FATAL"))
        self.assertEqual(self.idx.error_count, 1)

    def test_delete_by_source(self):
        self.idx.index(LogRecord("web", "msg"))
        self.idx.index(LogRecord("db", "msg"))
        self.idx.delete("web")
        self.assertEqual(self.idx.document_count, 1)
        self.assertEqual(self.idx.search(source="web"), [])

    def test_search_combined_filters(self):
        self.idx.index(LogRecord("web", "error occurred", level="ERROR"))
        self.idx.index(LogRecord("db", "error occurred", level="ERROR"))
        self.idx.index(LogRecord("web", "info msg", level="INFO"))
        results = self.idx.search(query="error", source="web")
        self.assertEqual(len(results), 1)


class TestKibanaVisualization(unittest.TestCase):
    def setUp(self):
        self.idx = ElasticsearchIndex("logs")
        self.idx.index(LogRecord("app", "msg1"))
        self.idx.index(LogRecord("app", "msg2"))
        self.viz = KibanaVisualization("Error Rate", KibanaVisualization.LINE, self.idx)

    def test_build_query_title(self):
        result = self.viz.build_query({})
        self.assertEqual(result["title"], "Error Rate")

    def test_build_query_viz_type(self):
        result = self.viz.build_query({})
        self.assertEqual(result["viz_type"], KibanaVisualization.LINE)

    def test_build_query_filters(self):
        filters = {"level": "ERROR"}
        result = self.viz.build_query(filters)
        self.assertEqual(result["filters"], filters)

    def test_build_query_document_count(self):
        result = self.viz.build_query({})
        self.assertEqual(result["document_count"], 2)

    def test_refresh_returns_dict(self):
        result = self.viz.refresh()
        self.assertIsInstance(result, dict)

    def test_refresh_empty_filters(self):
        result = self.viz.refresh()
        self.assertEqual(result["filters"], {})

    def test_viz_types_available(self):
        for vtype in [KibanaVisualization.LINE, KibanaVisualization.BAR,
                      KibanaVisualization.PIE, KibanaVisualization.TABLE,
                      KibanaVisualization.METRIC]:
            viz = KibanaVisualization("test", vtype, self.idx)
            self.assertEqual(viz.viz_type, vtype)


class TestILMPolicy(unittest.TestCase):
    def setUp(self):
        self.policy = ILMPolicy("logs-policy")
        self.policy.set_phase("hot", max_age_days=1)
        self.policy.set_phase("warm", max_age_days=7)
        self.policy.set_phase("cold", max_age_days=30)
        self.policy.set_phase("delete", max_age_days=90)

    def test_phase_count(self):
        self.assertEqual(self.policy.phase_count, 4)

    def test_get_phase_hot(self):
        self.assertEqual(self.policy.get_phase(0.5), "hot")

    def test_get_phase_warm(self):
        self.assertEqual(self.policy.get_phase(3), "warm")

    def test_get_phase_cold(self):
        self.assertEqual(self.policy.get_phase(15), "cold")

    def test_get_phase_delete_within(self):
        self.assertEqual(self.policy.get_phase(60), "delete")

    def test_get_phase_past_all_thresholds(self):
        self.assertEqual(self.policy.get_phase(200), "delete")

    def test_set_phase_with_size(self):
        p = ILMPolicy("test")
        p.set_phase("hot", max_age_days=1, max_size_gb=50.0)
        self.assertEqual(p._phases["hot"]["max_size_gb"], 50.0)

    def test_phase_count_empty(self):
        p = ILMPolicy("empty")
        self.assertEqual(p.phase_count, 0)

    def test_get_phase_at_exact_boundary(self):
        # At exactly 1 day, should still be in hot (<=)
        self.assertEqual(self.policy.get_phase(1), "hot")


if __name__ == "__main__":
    unittest.main()
