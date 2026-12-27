"""Tests for filesystem isolation and path traversal protection."""

import tempfile
from pathlib import Path

import pytest
from app.services.patch_exporter import PatchExporter


@pytest.fixture
def temp_output_dir():
    """Create a temporary directory for patch exports."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.mark.asyncio
async def test_path_traversal_in_suggested_filename_is_sanitized(temp_output_dir):
    """Patch export sanitizes traversal in the suggested filename."""
    exporter = PatchExporter(output_dir=temp_output_dir)

    result = await exporter.export(
        suggestion_id=1,
        fix_diff="--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-old\n+new",
        status="approved",
        suggested_filename="../../../etc/passwd.patch",
    )

    patch_path = Path(result["patch_path"])
    assert patch_path.parent == temp_output_dir
    assert patch_path.name == "etc_passwd.patch"
    assert patch_path.exists()


@pytest.mark.asyncio
async def test_path_traversal_with_absolute_path_rejected(temp_output_dir):
    """Patch export with absolute path must be rejected."""
    exporter = PatchExporter(output_dir=temp_output_dir)

    with pytest.raises(ValueError, match="traversal|outside|unsafe"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-old\n+new",
            status="approved",
            output_path="/etc/passwd.patch",
        )


@pytest.mark.asyncio
async def test_output_within_directory_allowed(temp_output_dir):
    """Writing within the output directory is allowed."""
    exporter = PatchExporter(output_dir=temp_output_dir)

    result = await exporter.export(
        suggestion_id=1,
        fix_diff="--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-old\n+new",
        status="approved",
    )

    assert result["status"] == "exported"
    patch_path = Path(result["patch_path"])
    assert patch_path.exists()
    assert temp_output_dir in patch_path.parents


@pytest.mark.asyncio
async def test_relative_path_with_dotdot_blocked(temp_output_dir):
    """Relative path with dotdot components must be blocked."""
    exporter = PatchExporter(output_dir=temp_output_dir)

    with pytest.raises(ValueError, match="traversal|outside|unsafe"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-old\n+new",
            status="approved",
            output_path="../../escape.patch",
        )


@pytest.mark.asyncio
async def test_null_byte_in_filename_rejected(temp_output_dir):
    """Null byte injection in filename must be rejected."""
    exporter = PatchExporter(output_dir=temp_output_dir)

    with pytest.raises(ValueError, match="null|invalid|unsafe"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="--- a/f.py\n+++ b/f.py\n@@ -1 +1 @@\n-old\n+new",
            status="approved",
            output_path="patch.patch\x00/escape",
        )
