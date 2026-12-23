"""Patch exporter for approved fix suggestions.

Exports approved suggestions as .patch files. Validates patch format,
target paths, and clean apply (dry-run). Detects stale patches.
Never writes outside the configured output directory. Never modifies
source files.

# SECURITY-REVIEW: handles filesystem access and patch file paths.
"""

import logging
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger("api_sentinel.patch_exporter")


class PatchExporter:
    """Exports approved fix suggestions as .patch files."""

    def __init__(self, output_dir: str | Path):
        self.output_dir = Path(output_dir).resolve()
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def export(
        self,
        suggestion_id: int,
        fix_diff: str,
        status: str,
        target_file: str | None = None,
        output_path: str | None = None,
        suggested_filename: str | None = None,
    ) -> dict[str, Any]:
        """Export an approved suggestion as a .patch file.

        Args:
            suggestion_id: The suggestion ID.
            fix_diff: The unified diff text.
            status: Must be "approved" to export.
            target_file: Optional target file path for dry-run validation.
            output_path: Optional output path (must be within output_dir).
            suggested_filename: Suggested filename for the patch.

        Returns:
            dict with keys: status, patch_path, stale (optional).

        Raises:
            ValueError: If status is not "approved", path is unsafe,
                or patch format is invalid.
        """
        if status != "approved":
            raise ValueError(f"Cannot export suggestion {suggestion_id}: status is not approved")

        if not self._is_valid_unified_diff(fix_diff):
            raise ValueError("Invalid patch format")

        final_path = self._resolve_output_path(
            output_path=output_path,
            suggested_filename=suggested_filename,
            suggestion_id=suggestion_id,
        )

        stale = False
        if target_file:
            stale = not self._patch_applies_cleanly(fix_diff, target_file)

        patch_content = self._format_patch_file(
            suggestion_id=suggestion_id,
            fix_diff=fix_diff,
            target_file=target_file or "unknown",
        )
        final_path.write_text(patch_content, encoding="utf-8")

        logger.info(
            "Exported patch for suggestion %s to %s (stale=%s)",
            suggestion_id,
            final_path,
            stale,
        )

        return {
            "status": "stale" if stale else "exported",
            "patch_path": str(final_path),
            "stale": stale,
        }

    def _resolve_output_path(
        self,
        output_path: str | None,
        suggested_filename: str | None,
        suggestion_id: int,
    ) -> Path:
        """Resolve and validate the output path for a patch file.

        Ensures the resolved path is within the output directory and
        does not contain path traversal or symlink escapes.
        """
        if output_path:
            candidate = (self.output_dir / output_path).resolve()
        elif suggested_filename:
            safe_name = self._sanitize_filename(suggested_filename)
            candidate = self.output_dir / safe_name
        else:
            candidate = self.output_dir / f"suggestion_{suggestion_id}.patch"

        resolved = candidate.resolve()

        try:
            resolved.relative_to(self.output_dir.resolve())
        except ValueError:
            raise ValueError(
                f"Path traversal detected: {resolved} escapes output directory"
            ) from None

        if resolved.is_symlink():
            real_path = resolved.resolve()
            try:
                real_path.relative_to(self.output_dir.resolve())
            except ValueError:
                raise ValueError(f"Symlink escapes output directory: {resolved}") from None

        return resolved

    def _sanitize_filename(self, filename: str) -> str:
        """Sanitize a filename to prevent path traversal."""
        filename = filename.replace("\x00", "")
        filename = filename.replace("/", "_").replace("\\", "_")
        parts = filename.split("_")
        parts = [p for p in parts if p not in ("..", ".")]
        return "_".join(parts) if parts else "patch"

    def _is_valid_unified_diff(self, diff_text: str) -> bool:
        """Validate that the text is a valid unified diff."""
        if not diff_text or not diff_text.strip():
            raise ValueError("Invalid patch format")
        lines = diff_text.strip().split("\n")
        has_minus = any(line.startswith("--- ") for line in lines)
        has_plus = any(line.startswith("+++ ") for line in lines)
        has_hunk = any(line.startswith("@@ ") for line in lines)
        return has_minus and has_plus and has_hunk

    def _patch_applies_cleanly(self, fix_diff: str, target_file: str) -> bool:
        """Dry-run: check if the patch applies cleanly to target_file."""
        try:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".patch", delete=False) as tmp:
                tmp.write(fix_diff)
                tmp_path = tmp.name

            try:
                result = subprocess.run(
                    ["patch", "--dry-run", "-p1", "-i", tmp_path, target_file],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                return result.returncode == 0
            finally:
                os.unlink(tmp_path)
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return False

    def _format_patch_file(
        self,
        suggestion_id: int,
        fix_diff: str,
        target_file: str,
    ) -> str:
        """Format the complete patch file with header metadata."""
        lines = [
            "# API Sentinel Fix Suggestion",
            f"# Suggestion ID: {suggestion_id}",
            f"# Target: {target_file}",
            "# Type: fix",
            "",
        ]
        lines.append(fix_diff if fix_diff.endswith("\n") else fix_diff + "\n")
        return "\n".join(lines)
