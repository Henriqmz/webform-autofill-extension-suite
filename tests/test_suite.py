import json
from pathlib import Path

from dashboard.app import PackageStore


def test_extension_manifest_is_valid_mv3():
    manifest = json.loads(Path("extension/manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert "activeTab" in manifest["permissions"]


def test_package_store_transitions():
    store = PackageStore()
    assert len(store.list_all()) == 2
    updated = store.update_status("PKG-001", "SUBMITTED", protocol_number="PROT-2026-99")
    assert updated["status"] == "SUBMITTED"
    assert updated["protocol_number"] == "PROT-2026-99"
