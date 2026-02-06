"""Amplifier Google Workspace collaboration module.

Provides Google Workspace integration:
- Google Chat (spaces, messaging)
- Google Drive (documents, files)
- Gmail (email)
- Google Tasks
- Admin SDK Directory (users)
"""

from amplifier_core import ModuleCoordinator
from amplifier_module_tool_collab_core import register_provider

from .providers.google import GoogleProvider

__all__ = ["GoogleProvider", "mount"]

# Register provider with core module
register_provider("google", GoogleProvider)


async def mount(coordinator: ModuleCoordinator, config: dict) -> None:
    """Mount Google Workspace collaboration to an Amplifier session.

    The provider is auto-registered on import. Tools from collab-core
    can use provider_name='google' to access Google Workspace functionality.
    """
    pass  # Provider registration happens on import
