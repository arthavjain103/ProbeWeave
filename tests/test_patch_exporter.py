"""Tests for patch exporter."""

import tempfile
from pathlib import Path

import pytest
from app.services.patch_exporter import PatchExporter


@pytest.fixture
def temp_patch_dir():
    """Create a temporary directory for patch exports."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.mark.asyncio
async def test_export_valid_patch(temp_patch_dir):
    """Export an approved suggestion as a .patch file."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    fix_diff = """--- a/app/main.py
+++ b/app/main.py
@@ -1,3 +1,5 @@
+from fastapi import Depends
+from app.core.security import require_auth

 @app.get("/profile")
-async def profile():
+async def profile(current_user: dict = Depends(require_auth)):
     return {"user": current_user}
"""

    result = await exporter.export(
        suggestion_id=1,
        fix_diff=fix_diff,
        status="approved",
    )

    assert result is not None
    assert result["status"] == "exported"
    assert result["patch_path"].endswith(".patch")
    assert Path(result["patch_path"]).exists()

    content = Path(result["patch_path"]).read_text()
    assert "@@ -1,3 +1,5 @@" in content
    assert "+from fastapi import Depends" in content


@pytest.mark.asyncio
async def test_export_rejected_suggestion_raises(temp_patch_dir):
    """Exporting a rejected suggestion must raise."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    with pytest.raises(ValueError, match="not approved"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="diff",
            status="rejected",
        )


@pytest.mark.asyncio
async def test_export_proposed_suggestion_raises(temp_patch_dir):
    """Exporting a proposed (not approved) suggestion must raise."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    with pytest.raises(ValueError, match="not approved"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="diff",
            status="proposed",
        )


@pytest.mark.asyncio
async def test_suggested_filename_path_traversal_is_sanitized(temp_patch_dir):
    """A suggested filename containing traversal is sanitized inside the output directory."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    fix_diff = """--- a/app/main.py
+++ b/app/main.py
@@ -1 +1 @@
-old
+new
"""

    result = await exporter.export(
        suggestion_id=1,
        fix_diff=fix_diff,
        status="approved",
        suggested_filename="../../../etc/passwd.patch",
    )

    patch_path = Path(result["patch_path"])
    assert patch_path.parent == temp_patch_dir
    assert patch_path.name == "etc_passwd.patch"
    assert patch_path.exists()


@pytest.mark.asyncio
async def test_export_stale_patch_detected(temp_patch_dir):
    """Exporting a patch that no longer applies cleanly is detected as stale."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    target_file = temp_patch_dir / "app.py"
    target_file.write_text("completely different content\n")

    fix_diff = """--- a/app/main.py
+++ b/app/main.py
@@ -1 +1 @@
-original line
+new line
"""

    result = await exporter.export(
        suggestion_id=1,
        fix_diff=fix_diff,
        status="approved",
        target_file=str(target_file),
    )

    assert result["status"] == "stale" or result.get("stale") is True


@pytest.mark.asyncio
async def test_export_never_writes_outside_output_dir(temp_patch_dir):
    """Patch export must never write outside the output directory."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    fix_diff = """--- a/app/main.py
+++ b/app/main.py
@@ -1 +1 @@
-old
+new
"""

    with pytest.raises(ValueError, match="unsafe|outside|traversal"):
        await exporter.export(
            suggestion_id=1,
            fix_diff=fix_diff,
            status="approved",
            output_path="/tmp/escape.patch",
        )


@pytest.mark.asyncio
async def test_patch_format_validation(temp_patch_dir):
    """Invalid patch format is rejected."""
    exporter = PatchExporter(output_dir=temp_patch_dir)

    with pytest.raises(ValueError, match="Invalid patch format"):
        await exporter.export(
            suggestion_id=1,
            fix_diff="this is not a valid unified diff",
            status="approved",
        )
