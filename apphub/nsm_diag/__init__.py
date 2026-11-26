"""nsm-diag: explain to a user why their interactive session (JupyterLab, t4, Slicer) dropped."""
from .classify import Diagnosis, diagnose  # noqa: F401
from .messages import MESSAGES, render  # noqa: F401

__version__ = "0.1.0"
