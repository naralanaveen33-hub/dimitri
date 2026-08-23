"""
Dimitri — Self-Healing Server (Phase 7)
Advanced Static AST & Test-Integrity Validator
"""

import ast
import logging
import os
import re
import sys
import time
from typing import List, Set, Tuple
from validation.models import StageResult, StageStatus

logger = logging.getLogger("dimitri.validation.static")

SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN\s+[A-Z\s]+PRIVATE\s+KEY-----"),
    re.compile(r"(?i)(api[_-]?key|secret[_-]?key|auth[_-]?token)\s*=\s*['\"][a-zA-Z0-9_\-]{16,}['\"]"),
    re.compile(r"(?i)bearer\s+[a-zA-Z0-9_\-\.]{20,}"),
]

DANGEROUS_CALLS = {
    "eval",
    "exec",
    "os.system",
    "os.popen",
    "subprocess.Popen",
    "subprocess.run",
    "subprocess.call",
    "pty.spawn",
    "shutil.rmtree",
}

SUSPICIOUS_TEST_DECORATORS = {
    "skip",
    "skipIf",
    "skipUnless",
    "xfail",
}

APPROVED_PACKAGES = {
    "fastapi",
    "uvicorn",
    "pydantic",
    "prometheus_client",
    "httpx",
    "pytest",
    "pytest-asyncio",
    "requests",
    "typing_extensions",
    "starlette",
    "anyio",
    "dotenv",
    "yaml",
    "python_dotenv",
    "pyyaml",
}


class ASTSecurityVisitor(ast.NodeVisitor):
    """Inspects AST nodes for dangerous calls, suspicious decorators, and imports."""

    def __init__(self, local_modules: Set[str]) -> None:
        self.local_modules = local_modules
        self.dangerous_calls_found: List[str] = []
        self.test_bypasses_found: List[str] = []
        self.unapproved_imports_found: List[str] = []

    def visit_Call(self, node: ast.Call) -> None:
        func_name = ""
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name):
                func_name = f"{node.func.value.id}.{node.func.attr}"
            else:
                func_name = node.func.attr

        if func_name in DANGEROUS_CALLS:
            self.dangerous_calls_found.append(f"{func_name} at line {node.lineno}")

        self.generic_visit(node)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        for decorator in node.decorator_list:
            dec_name = ""
            if isinstance(decorator, ast.Name):
                dec_name = decorator.id
            elif isinstance(decorator, ast.Attribute):
                dec_name = decorator.attr
            elif isinstance(decorator, ast.Call):
                if isinstance(decorator.func, ast.Name):
                    dec_name = decorator.func.id
                elif isinstance(decorator.func, ast.Attribute):
                    dec_name = decorator.func.attr

            if dec_name in SUSPICIOUS_TEST_DECORATORS:
                self.test_bypasses_found.append(
                    f"Suspicious skip decorator '@{dec_name}' on function '{node.name}' at line {node.lineno}"
                )

        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            base_pkg = alias.name.split(".")[0]
            if (
                base_pkg not in APPROVED_PACKAGES
                and base_pkg not in self.local_modules
                and not self._is_stdlib(base_pkg)
            ):
                self.unapproved_imports_found.append(f"Unapproved third-party package '{base_pkg}' at line {node.lineno}")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.module:
            base_pkg = node.module.split(".")[0]
            if (
                base_pkg not in APPROVED_PACKAGES
                and base_pkg not in self.local_modules
                and not self._is_stdlib(base_pkg)
            ):
                self.unapproved_imports_found.append(f"Unapproved third-party package '{base_pkg}' at line {node.lineno}")
        self.generic_visit(node)

    def _is_stdlib(self, name: str) -> bool:
        if hasattr(sys, "stdlib_module_names"):
            return name in sys.stdlib_module_names
        stdlib_names = {
            "os", "sys", "time", "datetime", "json", "logging", "math", "re",
            "typing", "abc", "unittest", "tempfile", "shutil", "sqlite3", "pathlib",
            "difflib", "uuid", "copy", "collections", "functools", "enum", "ast",
            "subprocess", "inspect", "platform", "socket", "http", "urllib", "traceback"
        }
        return name in stdlib_names


class StaticValidator:
    """Performs deep AST inspection, secret scanning, and test integrity analysis."""

    def _collect_local_modules(self, workspace_path: str) -> Set[str]:
        """Discover all local Python module names in workspace and core project structure."""
        modules = {
            "main", "app", "tests", "agent", "config", "models", "storage",
            "incident", "verifier", "policy", "metrics", "monitor", "remediation",
            "patching", "validation", "diagnostics", "code_repair", "test_main"
        }
        for root, _, files in os.walk(workspace_path):
            for file in files:
                if file.endswith(".py"):
                    modules.add(file[:-3])
        return modules

    def run_static_validation(self, workspace_path: str, timeout_seconds: float = 60.0) -> StageResult:
        start_time = time.time()
        errors: List[str] = []

        logger.info("Executing static AST & security validation in %s", workspace_path)

        local_modules = self._collect_local_modules(workspace_path)
        app_dir = os.path.join(workspace_path, "app")
        if not os.path.exists(app_dir):
            app_dir = workspace_path

        for root, _, files in os.walk(app_dir):
            for file in files:
                full_path = os.path.join(root, file)
                rel_path = os.path.relpath(full_path, workspace_path)

                # 1. Check forbidden files
                if file.startswith(".env") or "secret" in file.lower() or "id_rsa" in file:
                    errors.append(f"Forbidden file found in workspace: '{rel_path}'")
                    continue

                try:
                    with open(full_path, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read()
                except Exception as exc:
                    errors.append(f"Failed to read file '{rel_path}': {exc}")
                    continue

                # 2. Secret scanning
                for pattern in SECRET_PATTERNS:
                    if pattern.search(content):
                        errors.append(f"Secret detected in '{rel_path}' matching pattern")

                # 3. Python AST parsing and visitor analysis
                if file.endswith(".py"):
                    try:
                        tree = ast.parse(content, filename=rel_path)
                        visitor = ASTSecurityVisitor(local_modules=local_modules)
                        visitor.visit(tree)

                        if visitor.dangerous_calls_found:
                            errors.extend([f"In '{rel_path}': {e}" for e in visitor.dangerous_calls_found])
                        if visitor.test_bypasses_found:
                            errors.extend([f"In '{rel_path}': {e}" for e in visitor.test_bypasses_found])
                        if visitor.unapproved_imports_found:
                            errors.extend([f"In '{rel_path}': {e}" for e in visitor.unapproved_imports_found])

                    except SyntaxError as syn_err:
                        errors.append(f"SyntaxError in '{rel_path}' at line {syn_err.lineno}: {syn_err.msg}")

        duration = time.time() - start_time
        if errors:
            err_msg = "; ".join(errors)
            logger.warning("Static validation FAILED: %s", err_msg)
            return StageResult(
                stage_name="static_validation",
                status=StageStatus.FAIL,
                duration_seconds=duration,
                message=err_msg,
                details={"errors": errors},
            )

        logger.info("Static validation PASSED in %.2fs", duration)
        return StageResult(
            stage_name="static_validation",
            status=StageStatus.PASS,
            duration_seconds=duration,
            message="AST syntax, import whitelist, secret scan, and test integrity checks all passed.",
            details={"scanned_files_root": app_dir},
        )
