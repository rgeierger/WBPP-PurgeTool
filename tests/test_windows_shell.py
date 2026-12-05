import os

import pytest

from wbpp_purge.utils.windows_shell import show_context_menu


@pytest.mark.skipif(os.name != "nt", reason="Windows Shell only")
def test_native_shell_context_menu_can_be_queried_without_display(tmp_path):
    file_path = tmp_path / "context-menu-test.txt"
    file_path.write_text("test")

    item_count = show_context_menu(file_path, 0, 0, 0, display=False)

    assert item_count > 0
