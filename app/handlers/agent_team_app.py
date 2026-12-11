"""App factory for agent management and orchestration."""

from google.adk.agents import LlmAgent
from google.adk.apps.app import App
from google.adk.plugins.save_files_as_artifacts_plugin import SaveFilesAsArtifactsPlugin

from app.context.memory.memory_plugin import MemoryPlugin


def create_agent_app(agent: LlmAgent) -> App:
    """Create an ADK App wrapping the given agent.

    Plugins apply to every agent: uploads become artifacts, and the Memory Bank
    is read before and written after each turn (MemoryPlugin).
    """
    return App(
        name=f"{agent.name}_app",
        root_agent=agent,
        plugins=[SaveFilesAsArtifactsPlugin(), MemoryPlugin()],
    )
