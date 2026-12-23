"""Multiscale visual comparison."""
from .engine import Comparison, compare, evaluate_gate
from .landmarks import register_landmarks
from .modes import MODES
from .registration import register
from .suite import run_suite

__all__ = ["Comparison", "MODES", "compare", "evaluate_gate", "register", "register_landmarks", "run_suite"]
__version__ = "0.2.0"
