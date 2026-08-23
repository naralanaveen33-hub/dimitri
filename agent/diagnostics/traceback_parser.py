"""
Dimitri — Self-Healing Server (Phase 5)
Robust Traceback Parser & Stack Frame Extractor
"""

import os
import re
from typing import List, Optional
from pydantic import BaseModel, Field


class StackFrame(BaseModel):
    """Represents a single execution frame in a Python traceback."""
    file_path: str
    file_name: str
    line_number: int
    function_name: str
    code_line: Optional[str] = None
    is_app_code: bool = True


class ParsedTraceback(BaseModel):
    """Structured representation of a parsed Python exception traceback."""
    exception_type: str
    exception_message: str
    frames: List[StackFrame] = Field(default_factory=list)
    top_app_frame: Optional[StackFrame] = None


class TracebackParser:
    """Parses standard Python traceback strings into structured frame objects."""

    # Regex for standard Python traceback frame header:
    #   File "/path/to/file.py", line 123, in function_name
    FRAME_PATTERN = re.compile(
        r'^\s*File\s+"(?P<path>[^"]+)",\s+line\s+(?P<line>\d+),\s+in\s+(?P<func>[^\n\r]+)',
        re.MULTILINE,
    )

    # Regex for final exception header:
    #   KeyError: 'target_account_id'
    #   ZeroDivisionError: division by zero
    EXCEPTION_PATTERN = re.compile(
        r"^(?P<type>[a-zA-Z_][a-zA-Z0-9_\.]*Error|[a-zA-Z_][a-zA-Z0-9_\.]*Exception|[a-zA-Z_][a-zA-Z0-9_]*)(?::\s*(?P<msg>.*))?$",
        re.MULTILINE,
    )

    def parse(self, traceback_str: str) -> ParsedTraceback:
        """
        Parse raw traceback string into a structured ParsedTraceback instance.
        """
        if not traceback_str or not traceback_str.strip():
            return ParsedTraceback(
                exception_type="UnknownError",
                exception_message="Empty traceback provided.",
                frames=[],
            )

        lines = traceback_str.strip().splitlines()

        # 1. Extract Exception Type and Message from the final line(s)
        exception_type = "UnknownError"
        exception_message = ""
        for line in reversed(lines):
            line_str = line.strip()
            match = self.EXCEPTION_PATTERN.match(line_str)
            if match and "File " not in line_str:
                exception_type = match.group("type")
                exception_message = (match.group("msg") or "").strip()
                break

        # 2. Extract Stack Frames
        frames: List[StackFrame] = []
        i = 0
        while i < len(lines):
            line = lines[i]
            frame_match = self.FRAME_PATTERN.match(line)
            if frame_match:
                path = frame_match.group("path")
                line_num = int(frame_match.group("line"))
                func = frame_match.group("func").strip()

                # Next line usually contains the source code snippet
                code_line = None
                if i + 1 < len(lines) and not self.FRAME_PATTERN.match(lines[i + 1]) and not self.EXCEPTION_PATTERN.match(lines[i + 1].strip()):
                    code_line = lines[i + 1].strip()
                    i += 1

                file_name = os.path.basename(path)
                # Determine if this frame is within application code (vs python stdlib / site-packages)
                is_app = not (
                    "site-packages" in path
                    or "dist-packages" in path
                    or "/lib/python" in path
                    or "importlib" in path
                )

                frame = StackFrame(
                    file_path=path,
                    file_name=file_name,
                    line_number=line_num,
                    function_name=func,
                    code_line=code_line,
                    is_app_code=is_app,
                )
                frames.append(frame)
            i += 1

        # 3. Identify Top App Frame (deepest frame that belongs to application code)
        top_app_frame = None
        for frame in reversed(frames):
            if frame.is_app_code:
                top_app_frame = frame
                break

        # Fallback to the very last frame if no explicit app frame filter matched
        if top_app_frame is None and frames:
            top_app_frame = frames[-1]

        return ParsedTraceback(
            exception_type=exception_type,
            exception_message=exception_message,
            frames=frames,
            top_app_frame=top_app_frame,
        )
