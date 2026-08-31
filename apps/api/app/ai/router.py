"""Task → model id. Changing a model in Settings does not change analyst code."""

from app.ai.tasks import TaskSpec, model_for

__all__ = ["TaskSpec", "model_for"]
