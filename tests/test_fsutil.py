from pathlib import Path

from fsutil import write_text_atomic


def test_zapis_tworzy_plik_i_nie_zostawia_tymczasowych():
    write_text_atomic(Path("a.json"), '{"x": 1}')
    assert Path("a.json").read_text(encoding="utf-8") == '{"x": 1}'
    assert [p.name for p in Path(".").iterdir()] == ["a.json"]


def test_zapis_nadpisuje_i_zachowuje_uprawnienia():
    p = Path("a.json")
    p.write_text("stare", encoding="utf-8")
    p.chmod(0o600)
    write_text_atomic(p, "nowe")
    assert p.read_text(encoding="utf-8") == "nowe"
    assert (p.stat().st_mode & 0o777) == 0o600
