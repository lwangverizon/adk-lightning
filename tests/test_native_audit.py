import unittest
from adkl.inspection import audit_snapshot


class TestNativeAudit(unittest.TestCase):
    def test_checks_every_declared_skill_and_preserves_logical_names(self):
        report = audit_snapshot({"skills": [{"name": "math", "description": "",
            "instructions": "Use the tool.", "tools": ["missing_tool"]}],
            "tools": [{"name": "available_tool", "scope": "core", "description": "Read facts"}]}, "")
        self.assertFalse(report["passed"])
        findings = report["findings"]
        self.assertTrue(any(f["rule"] == "TOOL_UNRESOLVED" for f in findings), findings)
        self.assertTrue(all(f["skill"] == "math" for f in findings if f["severity"] == "ERROR"), findings)
        self.assertFalse(any(f["rule"] == "NAME_DIR_MISMATCH" for f in findings))

    def test_global_tool_usage_does_not_require_per_skill_binding(self):
        report = audit_snapshot({"skills": [{"name": "math", "description": "Teach math",
            "instructions": "Call `available_tool`.", "tools": []}],
            "tools": [{"name": "available_tool", "scope": "core", "description": "Read facts"}]}, "")
        self.assertFalse(any(f["rule"] == "TOOL_USED_NOT_DECLARED" for f in report["findings"]))

    def test_served_variants_are_audited_as_served_configurations(self):
        tools = [{"name": name, "scope": "skill", "description": f"{name} tool"}
                 for name in ("lookup_plan", "publish_answer", "close_ticket", "track_order",
                              "never_used")]
        snapshot = {
            "skills": [{"name": "plans", "description": "Explain plans",
                        "instructions": "Call `lookup_plan` for the plan.",
                        "tools": ["lookup_plan", "track_order"]}],
            "tools": tools,
            "servedVariants": [{
                "skill": "plans", "variant": "express", "label": "Express body",
                "instructions": ("Call `lookup_plan`, then call `publish_answer` once. "
                                 "After that, call `close_ticket` to finish."),
                "tools": ["lookup_plan", "publish_answer", "missing_tool"]}]}
        report = audit_snapshot(snapshot, "")
        findings = {(f["rule"], f["skill"]): f["message"] for f in report["findings"]}
        # A tool only the served body uses is referenced; one no copy uses is not.
        self.assertNotIn(("TOOL_NOT_IN_ANY_SKILL", "publish_answer"), findings)
        self.assertNotIn(("TOOL_NOT_IN_ANY_SKILL", "close_ticket"), findings)
        self.assertIn(("TOOL_NOT_IN_ANY_SKILL", "never_used"), findings)
        # Only the served copy instructs an undeclared tool and declares an unknown one.
        self.assertTrue(findings[("TOOL_USED_NOT_DECLARED", "plans")].startswith(
            "Served variant express of plans: "), findings)
        self.assertIn("close_ticket", findings[("TOOL_USED_NOT_DECLARED", "plans")])
        self.assertIn("missing_tool", findings[("TOOL_UNRESOLVED", "plans")])
        self.assertFalse(report["passed"])
        self.assertIn("omits registered tools track_order",
                      findings[("SKILL_VARIANT_TOOLS_DIFFER", "plans")])
        # Every served-copy finding is attributed; registered findings stay unchanged.
        for finding in report["findings"]:
            served = finding["message"].startswith("Served variant express of plans: ")
            self.assertEqual(finding.get("variant"), "express" if served else None, finding)

    def test_an_identical_served_variant_adds_no_findings(self):
        skill = {"name": "plans", "description": "Explain plans",
                 "instructions": "Explain the plan.", "tools": []}
        tools = [{"name": "stale_tool", "scope": "skill", "description": "Old"}]
        base = audit_snapshot({"skills": [skill], "tools": tools}, "")
        served = audit_snapshot({"skills": [skill], "tools": tools, "servedVariants": [{
            "skill": "plans", "variant": "copy", "label": "", "instructions": "Explain the plan.",
            "tools": []}]}, "")
        self.assertEqual(served["findings"], base["findings"])
        self.assertTrue(any(f["rule"] == "TOOL_NOT_IN_ANY_SKILL" for f in served["findings"]))

    def test_global_tools_are_not_dead_skill_bindings(self):
        report = audit_snapshot({"skills": [{"name": "math", "description": "Teach math",
            "instructions": "Explain addition.", "tools": []}],
            "tools": [{"name": "available_tool", "scope": "core", "description": "Read facts"}]}, "")
        self.assertFalse(any(f["rule"] == "TOOL_NOT_IN_ANY_SKILL" for f in report["findings"]))
