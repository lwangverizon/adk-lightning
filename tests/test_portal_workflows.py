"""Workflow export ownership, disclosure and publication identity contracts."""
import json

import pytest

from adkl import portal


def test_projection_keeps_owners_and_missing_topology(tmp_path):
    def agent(name):
        return {"name": name, "children": [], "adkl": [{
            "skills": [{"name": "help", "description": "Help", "tools": [],
                        "instructions": "## Overview\nPrivate instructions"}],
            "tools": [], "capabilities": [{"name": "flow", "kind": "workflow",
                "description": "Flow", "operation": None}],
            "workflowGraphs": []}]}
    root = agent("parent")
    root["children"] = [agent("child")]
    result = portal._inventory(tmp_path, {}, {"agent": root}, False)
    assert len(result["workflows"]) == 2
    assert len({row["owner"] for row in result["workflows"]}) == 2
    assert all(row["graph"] is None for row in result["workflows"])
    assert "Private instructions" not in json.dumps(result)
    disclosed = portal._inventory(tmp_path, {}, {"agent": root}, True)
    assert disclosed["skills"][0]["doc"]["sections"]
    assert {row["name"] for row in result["capabilities"]} == {"help", "flow"}
    assert all(row["owner"].startswith("/parent [") for row in result["capabilities"])


def test_capability_kinds_do_not_promote_internal_tools(tmp_path):
    binding = {
        "skills": [{"name": "private", "metadata": {"adk_exclude_from_matching": True}}],
        "tools": [{"name": "internal", "scope": "skill"}],
        "capabilities": [
            {"name": "lookup", "kind": "tool", "description": "Direct read"},
            {"name": "review", "kind": "tool", "description": "Slow work"},
            {"name": "expert", "kind": "agent", "description": "Specialist"},
        ],
        "backgroundCapabilities": [{"name": "review", "version": "v1"}],
    }
    result = portal._inventory(tmp_path, {}, {"agent": {
        "name": "root", "adkl": [binding], "children": []}}, False)
    assert {row["name"]: row["kind"] for row in result["capabilities"]} == {
        "lookup": "tool", "review": "background", "expert": "agent"}
    assert len({row["id"] for row in result["capabilities"]}) == 3


def test_served_variants_nest_under_their_skill_and_are_not_candidates(tmp_path):
    def agent(name, children=()):
        return {"name": name, "children": list(children), "adkl": [{
            "skills": [{"name": "plans", "description": "Explain plans", "tools": ["lookup"],
                        "instructions": "## Overview\nRegistered body"}],
            "tools": [], "capabilities": [],
            "servedVariants": [{"skill": "plans", "variant": "express",
                "label": "Express body · 50% configured", "tools": ["lookup", "publish"],
                "instructions": "## Overview\nServed body"}]}]}
    snapshot = {"agent": agent("parent", [agent("child")])}
    result = portal._inventory(tmp_path, {}, snapshot, False)
    rows = [row for row in result["capabilities"] if row["name"] == "plans"]
    assert [row.get("servedVariant") for row in rows] == [None, "express"]
    registered, served = rows
    assert served["id"] == f"{registered['id']}:express"
    assert (served["exposure"], served["directlySelectable"]) == ("served_variant", False)
    assert served["variant"] == "Express body · 50% configured"
    assert all(row["owner"].startswith("/parent [") for row in result["capabilities"])
    # One skill entry per declaration; served bodies follow instruction disclosure.
    assert [skill["name"] for skill in result["skills"]] == ["plans", "plans"]
    body, = result["skills"][0]["servedVariants"]
    assert (body["tools"], body["instructions"], body["doc"]) == (["lookup", "publish"], None, None)
    assert "Served body" not in json.dumps(result)
    disclosed = portal._inventory(tmp_path, {}, snapshot, True)
    assert disclosed["skills"][0]["servedVariants"][0]["instructions"].endswith("Served body")
    assert disclosed["skills"][0]["servedVariants"][0]["doc"]["sections"]


def test_registry_identity_and_invalid_identity_cleanup(tmp_path):
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"agents": [{"id": "a", "name": "A"}]}),
                        encoding="utf-8")
    out = tmp_path / "data"
    portal.assemble(registry, out, ui_build="0123456789abcdef")
    assert json.loads((out / "registry.json").read_text())["uiBuild"] == "0123456789abcdef"
    with pytest.raises(ValueError, match="UI build"):
        portal.assemble(registry, tmp_path / "bad", ui_build="bad")
    assert not (tmp_path / "bad").exists()
    assert not list(tmp_path.glob(".portal-*"))
