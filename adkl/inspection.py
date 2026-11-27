"""Read native ADKL declarations without running domain tools or prompt callables."""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

from adkl import capabilities, features

_VARIANT_ID = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}\Z")
_TOOL_LIMIT = 8


@dataclass(frozen=True)
class ServedVariant:
    """A body a host serves in place of one registered skill's body.

    The registered name, description and activation stay the selection surface;
    after selection the host substitutes these instructions and declared tools
    (for example per presentation, rollout arm or channel). ``variant`` is a short
    stable ID; ``label`` states the host's configured selection, not traffic.
    """

    skill: str
    variant: str
    body: Any
    label: str = ""


def bindings(agent):
    """Find explicit attachments and issued bindings without enumerating toolsets."""
    from adkl.skill_runtime import SelectedSkillToolset
    from adkl.bindings import RuntimeBindings
    found = list(getattr(agent, "_adkl_inspection_bindings", ()))
    found.extend(tool.runtime for tool in getattr(agent, "tools", [])
                 if isinstance(tool, SelectedSkillToolset))
    callbacks = getattr(agent, "before_agent_callback", None) or []
    for callback in callbacks if isinstance(callbacks, (list, tuple)) else [callbacks]:
        owner = getattr(callback, "__self__", None)
        if isinstance(owner, RuntimeBindings):
            found.append(owner)
    return list({id(binding): binding for binding in found}.values())


def workflow_graph(workflow):
    """Project declared native topology without executing nodes or resolving tools."""
    graph = workflow.graph
    return {"name": workflow.name, "available": graph is not None,
            "nodes": [{"name": node.name, "kind": type(node).__name__,
                       "description": node.description} for node in graph.nodes]
                     if graph is not None else [],
            "edges": [{"from": edge.from_node.name, "to": edge.to_node.name,
                       "route": edge.route} for edge in graph.edges]
                     if graph is not None else []}


def attach(agent, *, skills, tools=(), workflows=()):
    """Attach explicit host declarations for inspection only; return the agent.

    Does not enumerate dynamic toolsets, install callbacks, or replace execution.
    Workflows are explicit host declarations, not discovered closures or proof
    that the host exposes them for execution. Graphs are projected at snapshot.
    Repeated attachment is refused; create a fresh factory result to refresh it.
    Declarations are trusted host metadata, not proof of tool availability.
    """
    from adkl.bindings import RuntimeBindings
    if bindings(agent):
        raise ValueError("Agent already has ADKL declarations")
    declaration = RuntimeBindings(skills=skills, tools=tools, feature_config={"pipeline": []})
    declaration._inspection_only = True
    declaration._inspection_workflows = tuple(workflows)
    object.__setattr__(agent, "_adkl_inspection_bindings", (declaration,))
    return agent


def declare_served_variants(binding, variants):
    """Record host-served alternative skill bodies for inspection; return ``binding``.

    Trusted host metadata, like :func:`attach`: ADKL does not select or serve these
    bodies, and it does not verify the host's selection logic or traffic. Doctor
    audits each served configuration and the static portal publishes each body as
    a non-selectable variant of its skill. Each ``ServedVariant`` names a skill this
    binding registers and supplies a same-named ADK ``Skill``. Repeated declaration
    is refused; create a fresh factory result to refresh it.
    """
    from adkl.bindings import RuntimeBindings
    if not isinstance(binding, RuntimeBindings):
        raise TypeError("Served variants attach to an ADKL binding")
    if getattr(binding, "_inspection_served_variants", ()):
        raise ValueError("Binding already has served variants")
    declared, seen = [], set()
    for variant in variants:
        if not isinstance(variant, ServedVariant):
            raise TypeError("Declare served variants with ServedVariant")
        if variant.skill not in binding._skills:
            raise ValueError(f"Served variant names an unregistered skill: {variant.skill}")
        if not isinstance(variant.variant, str) or not _VARIANT_ID.fullmatch(variant.variant):
            raise ValueError("Served variant IDs are lowercase slugs of at most 64 characters")
        if (variant.skill, variant.variant) in seen:
            raise ValueError(f"Duplicate served variant: {variant.skill}/{variant.variant}")
        if getattr(variant.body, "name", None) != variant.skill:
            raise ValueError("A served variant body must keep its skill's name")
        if not isinstance(variant.label, str) or len(variant.label) > 500:
            raise ValueError("Served variant labels are strings of at most 500 characters")
        seen.add((variant.skill, variant.variant))
        declared.append(variant)
    binding._inspection_served_variants = tuple(declared)
    return binding


def _served_variants(runtime):
    return [{"skill": variant.skill, "variant": variant.variant, "label": variant.label,
             "instructions": variant.body.instructions,
             "metadata": {key: variant.body.frontmatter.metadata[key]
                          for key in ("adk_exclude_from_matching", "adkl_presentation")
                          if key in variant.body.frontmatter.metadata},
             "tools": list(variant.body.frontmatter.metadata.get("adk_additional_tools", []))}
            for variant in getattr(runtime, "_inspection_served_variants", ())]


def snapshot(runtime):
    from adkl.capability_bindings import CapabilityBindings
    resolved = features.resolve(runtime.doc.get("features"))
    result = {
        **(runtime._capability_snapshot() if isinstance(runtime, CapabilityBindings) else {
            "capabilities": [{"name": workflow.name, "description": workflow.description,
                              "kind": "workflow", "operation": None}
                             for workflow in getattr(runtime, "_inspection_workflows", ())],
            "workflowGraphs": [workflow_graph(workflow)
                               for workflow in getattr(runtime, "_inspection_workflows", ())],
        }),
        "schemaVersion": 1,
        "executionOwnership": {
            "skills": "host" if (getattr(runtime, "_native_toolset", None) is not None
                                  or getattr(runtime, "_inspection_only", False)) else "adkl",
            "presentation": "adkl" if runtime._widgets_active else "host",
        },
        "evidence": "declarations",
        "features": list(resolved.active), "configuration": resolved.config,
        # `configuration` reports all features, active or not, so a reader cannot
        # tell a live setting from an inert one without cross-referencing
        # `features`. These are the resolver's own objections to this pairing.
        "warnings": list(resolved.warnings) + list(
            capabilities.manifest(resolved, "sdk")["warnings"]),
        "presentation": runtime.doc.get("presentation"),
        "domainRouting": getattr(runtime, "_route_skill", None) is not None,
        "seedToday": getattr(runtime, "_seed_today", True),
        "finalModelTransforms": getattr(runtime, "_final_model_transform_count", 0),
        "contractInjection": bool(runtime._widget_cfg.get("inject_contract", True)
                                  and runtime._widgets_active),
        "delivery": "host_sink" if getattr(runtime, "_widget_sink", None) else "adk_events",
        # A separate axis from the widget's own delivery, and worth naming: with a
        # host sink the companion never joins the transcript, so a console reading
        # only the reply text sees a widget with no sentence and no reason why.
        "companionDelivery": ("host_sink" if getattr(runtime, "_companion_sink", None)
                              else "model_content"),
        "skills": [{"name": skill.name, "description": skill.frontmatter.description,
                    "instructions": skill.instructions,
                    "metadata": {key: skill.frontmatter.metadata[key]
                                 for key in ("adk_exclude_from_matching", "adkl_presentation")
                                 if key in skill.frontmatter.metadata},
                    "tools": skill.frontmatter.metadata.get("adk_additional_tools", [])}
                   for skill in runtime._skills.values()],
        "tools": [{"name": name, "description": getattr(tool, "description", ""),
                   "declaration": declaration(tool),
                   "scope": "core" if (name in runtime.doc.get("tools", {}).get("core", [])
                                       or (isinstance(runtime, CapabilityBindings)
                                           and any(t.name == name for t in runtime._tools)))
                   else "presentation" if name in runtime._presentation_tools else "skill"}
                  for name, tool in runtime._tool_fns.items()],
        # The reply contract is what the staged pipeline exists for, so a
        # snapshot without `role` cannot answer the question a reviewer brings to
        # it: why a card arrived alongside a reply that restates the card. An
        # adopted spec's payload type is decided by its build rather than
        # declared, and `null` says that, where `""` read as an empty type.
        "widgets": [{"key": spec.key, "register": spec.register,
                     "payloadType": spec.payload_type or None,
                     "adoptionWarnings": list(spec.adoption_warnings),
                     "role": spec.role.value if spec.role else
                             ("dynamic" if spec.resolve_role else None)}
                    for spec in runtime._widget_specs],
    }
    # Present only when declared, so existing snapshots and scopes are unchanged.
    served = _served_variants(runtime)
    if served:
        result["servedVariants"] = served
    return result


def declaration(tool):
    """Only inspect declared native tools; never enumerate arbitrary dynamic toolsets."""
    result = tool._get_declaration()
    return result.model_dump(mode="json", exclude_none=True) if result is not None else None


def audit_snapshot(snapshot, instruction):
    """Reuse static content rules on declared native content; never resolve a callable.

    Declared served variants are audited as served configurations: the registered
    skills with one body replaced. Findings only a variant causes are attributed
    to it and carry its ``variant`` ID, so Doctor gives them their own identity
    instead of merging them with the registered body's finding. A tool counts as
    unreferenced only when no configuration uses it.
    """
    raw = [(*finding, None) for finding in _lint(snapshot["skills"], snapshot["tools"], instruction)]
    if snapshot.get("servedVariants"):
        raw = _served_configurations(snapshot, instruction, raw)
    adoption_findings = [{"severity": "WARN", "rule": "WIDGET_ADOPTION_LOSS", "skill": widget["key"],
                         "message": message}
                        for widget in snapshot.get("widgets", [])
                        for message in widget.get("adoptionWarnings", [])]
    return {"evidence": "native_declarations", "behavioralEvaluation": "not_run",
            "dynamicInstructionEvaluated": False,
            "limitations": [] if isinstance(instruction, str) else ["Dynamic instruction was not evaluated"],
            "passed": not any(severity == "ERROR" for severity, *_ in raw),
            "findings": [{"severity": severity, "rule": rule, "skill": skill, "message": message,
                          **({"variant": variant} if variant else {})}
                         for severity, rule, skill, message, variant in raw] + adoption_findings}


def _served_configurations(snapshot, instruction, base):
    """Add what each served variant changes to the registered configuration's findings."""
    registered = {skill["name"]: skill for skill in snapshot["skills"]}
    unused = {subject for _severity, rule, subject, *_ in base
              if rule == "TOOL_NOT_IN_ANY_SKILL"}
    seen, added = {finding[:4] for finding in base}, []
    for variant in snapshot["servedVariants"]:
        name = variant["skill"]
        original = registered.get(name)
        if original is None:
            continue
        served = {**original, "instructions": variant["instructions"],
                  "tools": list(variant["tools"]), "metadata": variant.get("metadata") or {}}
        raw = _lint([served if skill["name"] == name else skill for skill in snapshot["skills"]],
                    snapshot["tools"], instruction)
        unused &= {subject for _severity, rule, subject, _message in raw
                   if rule == "TOOL_NOT_IN_ANY_SKILL"}
        prefix = f"Served variant {variant['variant']} of {name}: "
        for severity, rule, subject, message in raw:
            # Other skills' findings can shift with the swapped body (for example
            # reference medians); keep only those naming this skill.
            if (rule == "TOOL_NOT_IN_ANY_SKILL" or (severity, rule, subject, message) in seen
                    or (subject != name and name not in message)):
                continue
            finding = (severity, rule, subject, prefix + message)
            if finding not in seen:
                seen.add(finding)
                added.append((*finding, variant["variant"]))
        omitted = [tool for tool in original["tools"] if tool not in variant["tools"]]
        if omitted:
            more = len(omitted) - _TOOL_LIMIT
            added.append(("INFO", "SKILL_VARIANT_TOOLS_DIFFER", name, prefix + (
                f"omits registered tools {', '.join(omitted[:_TOOL_LIMIT])}"
                + (f" and {more} more" if more > 0 else "")
                + ". A fix to those tools' flow may not reach this served copy; confirm "
                "the difference is intentional."), variant["variant"]))
    return [finding for finding in base
            if finding[1] != "TOOL_NOT_IN_ANY_SKILL" or finding[2] in unused] + added


def _lint(skills, tools, instruction):
    import tempfile
    from pathlib import Path
    import yaml
    from adkl import skill_lint
    with tempfile.TemporaryDirectory(prefix="adkl-native-audit-") as directory:
        root = Path(directory)
        for index, skill in enumerate(skills):
            # Directory names are local indices; native names are untrusted paths.
            target = root / str(index)
            target.mkdir()
            frontmatter = {"name": skill["name"], "description": skill["description"],
                           "metadata": {**(skill.get("metadata") or {}),
                                        "adk_additional_tools": skill["tools"]}}
            (target / "SKILL.md").write_text("---\n" + yaml.safe_dump(frontmatter)
                                           + "---\n" + skill["instructions"], encoding="utf-8")
        catalog = {"tools": tools}
        core = [tool["name"] for tool in tools if tool["scope"] in {"core", "presentation"}]
        raw, _, _, _ = skill_lint.lint(root, None, None, catalog,
            instruction if isinstance(instruction, str) else "", core,
            logical_names={str(index): skill["name"] for index, skill in enumerate(skills)})
    return raw
