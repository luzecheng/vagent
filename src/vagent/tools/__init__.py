"""Declarative tool registry for Vagent visual and audio backends."""
from .registry import ToolAdapter, ToolDescriptor, ToolHealth, ToolRegistry, default_registry

__all__ = [
    "ToolAdapter",
    "ToolDescriptor",
    "ToolHealth",
    "ToolRegistry",
    "default_registry",
]
