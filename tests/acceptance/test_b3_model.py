"""B3 Model: a gemma4 model is installed, supports tools, and returns a structured tool call."""
import subprocess
import sys

import ollama

from conftest import ROOT

sys.path.insert(0, str(ROOT))
import agent  # noqa: E402

TOOL = {"type": "function", "function": {
    "name": "find_weak_regions",
    "description": "Return stretches of the protein with pLDDT below a threshold.",
    "parameters": {"type": "object", "properties": {
        "threshold": {"type": "number", "description": "pLDDT cutoff"}},
        "required": ["threshold"]}}}


def test_b3_gemma4_installed_and_used_by_agent():
    assert agent.MODEL.startswith("gemma4"), agent.MODEL
    listed = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout
    names = [line.split()[0] for line in listed.splitlines()[1:] if line.strip()]
    assert any(n == agent.MODEL or n == agent.MODEL + ":latest" for n in names), listed


def test_b3_model_supports_tools():
    shown = subprocess.run(["ollama", "show", agent.MODEL], capture_output=True, text=True).stdout
    assert "tools" in shown.lower(), shown


def test_b3_smoke_tool_call():
    response = ollama.chat(
        model=agent.MODEL,
        messages=[{"role": "user", "content": "Find the weak regions of the protein using a threshold of 60. Use the tool."}],
        tools=[TOOL],
        options={"temperature": 0},
    )
    calls = response.message.tool_calls
    assert calls, f"no tool call returned: {response.message}"
    call = calls[0]
    assert call.function.name == "find_weak_regions"
    assert isinstance(call.function.arguments, dict)
    assert "threshold" in call.function.arguments
    float(call.function.arguments["threshold"])
