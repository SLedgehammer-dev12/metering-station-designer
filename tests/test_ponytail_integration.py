"""Tests for Ponytail integration across OpenCode and Antigravity."""

import json
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent

EXPECTED_SKILLS = [
    "ponytail",
    "ponytail-review",
    "ponytail-audit",
    "ponytail-debt",
    "ponytail-gain",
    "ponytail-help",
]

EXPECTED_COMMANDS = [
    "ponytail.md",
    "ponytail-review.md",
    "ponytail-audit.md",
    "ponytail-debt.md",
    "ponytail-gain.md",
    "ponytail-help.md",
]


def test_antigravity_rules_exist():
    rule_file = ROOT_DIR / ".agents" / "rules" / "ponytail.md"
    assert rule_file.is_file(), f"Missing rule file: {rule_file}"
    content = rule_file.read_text(encoding="utf-8")
    assert "Ponytail, lazy senior dev mode" in content
    assert "The best code is the code never written" in content
    assert "Never cut:" in content


def test_antigravity_skills_exist_and_valid():
    for skill in EXPECTED_SKILLS:
        skill_file = ROOT_DIR / ".agents" / "skills" / skill / "SKILL.md"
        assert skill_file.is_file(), f"Missing Antigravity skill: {skill_file}"
        content = skill_file.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Missing YAML frontmatter in {skill_file}"
        assert f"name: {skill}" in content or f"name:\n  {skill}" in content or f"name: >\n  {skill}" in content
        assert "description:" in content


def test_opencode_skills_exist_and_valid():
    for skill in EXPECTED_SKILLS:
        skill_file = ROOT_DIR / ".opencode" / "skills" / skill / "SKILL.md"
        assert skill_file.is_file(), f"Missing OpenCode skill: {skill_file}"
        content = skill_file.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Missing YAML frontmatter in {skill_file}"
        assert "description:" in content


def test_opencode_commands_exist_and_valid():
    command_dir = ROOT_DIR / ".opencode" / "command"
    assert command_dir.is_dir()
    for cmd in EXPECTED_COMMANDS:
        cmd_file = command_dir / cmd
        assert cmd_file.is_file(), f"Missing OpenCode command: {cmd_file}"
        content = cmd_file.read_text(encoding="utf-8")
        assert content.startswith("---"), f"Missing frontmatter in {cmd_file}"
        assert "description:" in content


def test_opencode_config_includes_ponytail_instructions():
    config_file = ROOT_DIR / "opencode.json"
    assert config_file.is_file()
    with open(config_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    instructions = data.get("instructions", [])
    assert "AGENTS.md" in instructions
    assert ".agents/rules/ponytail.md" in instructions


def test_agents_md_includes_ponytail_section():
    agents_file = ROOT_DIR / "AGENTS.md"
    assert agents_file.is_file()
    content = agents_file.read_text(encoding="utf-8")
    assert "Ponytail Mode & Lean Development Guidelines" in content
    assert "The best code is the code never written" in content
    assert "/ponytail-review" in content
    assert "/ponytail-audit" in content
