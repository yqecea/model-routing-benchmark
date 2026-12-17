"""Nightly traffic digest: edge log lines (JSON, one event per line) -> a plain-text report."""
from .config import Config, load_config
from .pipeline import build_report

__all__ = ["Config", "build_report", "load_config"]
