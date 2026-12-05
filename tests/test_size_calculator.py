from wbpp_purge.scanner.size_calculator import SizeCalculator


def test_size_calculator_sums_files_recursively(tmp_path):
    nested = tmp_path / "nested"
    nested.mkdir()
    (tmp_path / "one.fit").write_bytes(b"123")
    (nested / "two.xisf").write_bytes(b"12345")

    assert SizeCalculator.directory_size(tmp_path) == 8
