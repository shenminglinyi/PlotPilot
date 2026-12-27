import pytest

from scripts.release_names import expected_names, validate_names


def test_exact_desktop_filenames_and_tauri_extensions():
    names = expected_names("4.10.0")
    assert len(names) == 9
    assert "PlotPilot_4.10.0_x64-setup.exe.sig" in names
    assert "PlotPilot_4.10.0_aarch64.dmg" in names
    assert all(".." not in name for name in names)
    validate_names("4.10.0", [{"name": name, "label": name} for name in names])


@pytest.mark.parametrize("field", ["name", "label"])
def test_double_dot_rejected_even_if_only_in_display_label(field):
    items = [{"name": name} for name in expected_names("4.10.0")]
    installer = next(item for item in items if item["name"].endswith(".exe"))
    installer[field] = installer["name"].replace(".exe", "..exe")
    with pytest.raises(SystemExit):
        validate_names("4.10.0", items)
