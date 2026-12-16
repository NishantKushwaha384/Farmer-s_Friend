"""Tests for Kheti Sathi agent construction."""

import os

from google.adk.agents import Agent

from kheti_sathi.agent import MCP_SERVER_PATH, reference_gemini_agent, root_agent


def test_root_agent_routes_to_three_sub_agents() -> None:
    """The root agent exposes the three required specialists."""
    names = {agent.name for agent in root_agent.sub_agents}

    assert root_agent.name == "kheti_sathi"
    assert names == {"diagnosis", "market", "weather"}


def test_mcp_server_path_is_relative_to_project() -> None:
    """The MCP subprocess path is resolved from this project file."""
    assert MCP_SERVER_PATH.is_absolute()
    assert MCP_SERVER_PATH.name == "kheti_data.py"


def test_reference_agent_uses_gemini() -> None:
    """The standalone reference agent remains Gemini-only."""
    assert isinstance(reference_gemini_agent, Agent)
    assert reference_gemini_agent.name == "kheti_sathi_gemini"
    assert reference_gemini_agent.model == os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite",
    )
