"""Core di FileShift: nessuna dipendenza da Qt (usato da GUI, CLI e test)."""
from .models import ExecutionResult, FileItem, Operation, ScanOptions, Status  # noqa: F401
from .rules import METHODS, RenameMethod, RuleChain, RuleError, make_rule  # noqa: F401
