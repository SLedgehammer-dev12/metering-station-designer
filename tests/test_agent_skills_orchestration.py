"""Tests for Addy Osmani agent skills & orchestration integration across OpenCode and Antigravity."""

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

EXPECTED_PERSONAS = [
    "code-reviewer",
    "security-auditor",
    "test-engineer",
    "web-performance-auditor",
]

EXPECTED_COMMANDS = [
    "spec.md",
    "plan.md",
    "build.md",
    "test.md",
    "review.md",
    "ship.md",
    "code-simplify.md",
    "constraints.md",
    "webperf.md",
]

CORE_SKILLS = [
    "spec-driven-development",
    "planning-and-task-breakdown",
    "incremental-implementation",
    "test-driven-development",
    "code-review-and-quality",
    "shipping-and-launch",
    "code-simplification",
    "security-and-hardening",
    "performance-optimization",
]


def test_cross_cutting_personas_exist_and_valid():
    agents_dir = ROOT_DIR / ".opencode" / "agents"
    assert agents_dir.is_dir()
    for persona in EXPECTED_PERSONAS:
        p_file = agents_dir / f"{persona}.md"
        assert p_file.is_file(), f"Missing persona: {p_file}"
        content = p_file.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Missing YAML frontmatter in {p_file}"
        assert "description:" in content
        assert "mode: subagent" in content


def test_sdlc_commands_exist_and_valid():
    command_dir = ROOT_DIR / ".opencode" / "command"
    assert command_dir.is_dir()
    for cmd in EXPECTED_COMMANDS:
        c_file = command_dir / cmd
        assert c_file.is_file(), f"Missing command: {c_file}"
        content = c_file.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Missing YAML frontmatter in {c_file}"
        assert "description:" in content


def test_skills_exist_in_both_platforms():
    for skill in CORE_SKILLS:
        antigravity_skill = ROOT_DIR / ".agents" / "skills" / skill / "SKILL.md"
        opencode_skill = ROOT_DIR / ".opencode" / "skills" / skill / "SKILL.md"
        assert antigravity_skill.is_file(), f"Missing in Antigravity: {antigravity_skill}"
        assert opencode_skill.is_file(), f"Missing in OpenCode: {opencode_skill}"
        content = antigravity_skill.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Invalid frontmatter in {antigravity_skill}"
        assert "description:" in content


def test_orchestration_rules_exist():
    rule_file = ROOT_DIR / ".agents" / "rules" / "orchestration.md"
    assert rule_file.is_file(), f"Missing rule file: {rule_file}"
    content = rule_file.read_text(encoding="utf-8")
    assert "Two-Tier Agent Architecture" in content
    assert "Tier 1: Domain Subagents" in content
    assert "Tier 2: Quality Personas" in content
    assert "Parallel Fan-Out Orchestration" in content
    assert "Never Cut Physics" in content


def test_references_exist():
    orch_patterns = ROOT_DIR / "references" / "orchestration-patterns.md"
    assert orch_patterns.is_file(), f"Missing reference: {orch_patterns}"
    content = orch_patterns.read_text(encoding="utf-8")
    assert "Parallel fan-out with merge" in content


def test_opencode_json_includes_orchestration_and_personas():
    config_file = ROOT_DIR / "opencode.json"
    assert config_file.is_file()
    with open(config_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    instructions = data.get("instructions", [])
    assert ".agents/rules/orchestration.md" in instructions

    agents = data.get("agent", {})
    for persona in EXPECTED_PERSONAS:
        assert persona in agents, f"Missing persona '{persona}' in opencode.json"


def test_agents_md_includes_cross_cutting_and_sdlc():
    agents_file = ROOT_DIR / "AGENTS.md"
    assert agents_file.is_file()
    content = agents_file.read_text(encoding="utf-8")
    assert "Cross-Cutting Quality Personas" in content
    assert "SDLC Lifecycle Orchestration Matrix" in content
    assert "/ship" in content
    assert "code-reviewer" in content
    assert "security-auditor" in content
    assert "test-engineer" in content
