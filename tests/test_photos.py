"""Testy źródła zdjęć z lokalnego folderu (photos.py): rekurencja, cache listy, bez powtórzeń."""
import json
import os
import threading
import time
from urllib.parse import unquote

import pytest

import photos
from photos import PhotoManager


def _plik(root, rel, dane=b"x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(dane)
    return p


def _manager(root) -> PhotoManager:
    """Zapisz board_config.json w bieżącym (tymczasowym) katalogu i wczytaj konfigurację."""
    cfg = {"photos": {"source": "local_folder", "local_path": str(root)}}
    with open("board_config.json", "w", encoding="utf-8") as f:
        json.dump(cfg, f)
    m = PhotoManager()
    m.load_config()
    return m


def _wszystkie(m: PhotoManager, n: int = 200) -> set[str]:
    return {unquote(m.get_random_photo()["proxy_url"].removeprefix("/api/photo/local/"))
            for _ in range(n)}


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / "zdjecia"
    root.mkdir()
    return root


@pytest.fixture
def zegar(monkeypatch):
    """Sterowalny zegar listy zdjęć."""
    stan = {"t": 1000.0}
    monkeypatch.setattr(photos, "_teraz", lambda: stan["t"])
    return stan


def test_zdjecia_z_trzech_poziomow_sa_losowane(folder):
    _plik(folder, "a.jpg")
    _plik(folder, "rok/b.png")
    _plik(folder, "rok/miesiac/c.webp")
    _plik(folder, "rok/miesiac/dzien/d.JPG")
    m = _manager(folder)
    assert _wszystkie(m) == {"a.jpg", "rok/b.png", "rok/miesiac/c.webp", "rok/miesiac/dzien/d.JPG"}


def test_ukryte_i_systemowe_wpisy_sa_pomijane(folder):
    _plik(folder, "ok.jpg")
    _plik(folder, ".ukryty.jpg")
    _plik(folder, "@eaDir/ok.jpg/SYNOPHOTO_THUMB_XL.jpg")
    _plik(folder, "album/@eaDir/miniatura.jpg")
    _plik(folder, "#recycle/stare.jpg")
    _plik(folder, "album/#recycle/stare2.jpg")
    _plik(folder, ".cache/x.jpg")
    _plik(folder, "album/@plik.jpg")
    _plik(folder, "album/dobre.jpg")
    m = _manager(folder)
    assert _wszystkie(m) == {"ok.jpg", "album/dobre.jpg"}


def test_pliki_nie_bedace_obrazami_sa_pomijane(folder):
    _plik(folder, "notatki.txt")
    _plik(folder, "podfolder/film.mp4")
    _plik(folder, "podfolder/foto.gif")
    m = _manager(folder)
    assert _wszystkie(m) == {"podfolder/foto.gif"}


def test_proxy_url_ma_segmenty_zakodowane_a_ukosniki_zachowane(folder):
    _plik(folder, "Wakacje 2020/zażółć gęślą#1 50%?.jpg")
    m = _manager(folder)
    url = m.get_random_photo()["proxy_url"]
    assert url == ("/api/photo/local/Wakacje%202020/"
                   "za%C5%BC%C3%B3%C5%82%C4%87%20g%C4%99%C5%9Bl%C4%85%231%2050%25%3F.jpg")


def test_symlink_do_katalogu_poza_folderem_nie_jest_przeszukiwany(folder, tmp_path):
    poza = tmp_path / "poza"
    _plik(poza, "tajne.jpg")
    _plik(folder, "swoje.jpg")
    os.symlink(poza, folder / "wyjscie")
    os.symlink(poza / "tajne.jpg", folder / "link.jpg")
    m = _manager(folder)
    assert _wszystkie(m) == {"swoje.jpg"}


def test_petla_symlinkow_katalogow_nie_zawiesza_skanu(folder):
    _plik(folder, "a/foto.jpg")
    os.symlink(folder, folder / "a" / "petla")
    m = _manager(folder)
    assert _wszystkie(m) == {"a/foto.jpg"}


def test_symlink_do_katalogu_wewnatrz_folderu_nie_dubluje_zdjec(folder):
    _plik(folder, "a/foto.jpg")
    os.symlink(folder / "a", folder / "b")
    m = _manager(folder)
    assert len(_wszystkie(m)) == 1


def test_lista_jest_cache_owana_przez_dziesiec_minut(folder, zegar):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    assert _wszystkie(m, 20) == {"a.jpg"}
    _plik(folder, "b.jpg")
    zegar["t"] += photos.PHOTO_LIST_TTL - 1
    assert _wszystkie(m, 50) == {"a.jpg"}          # bez ponownego skanu
    zegar["t"] += 2
    assert _wszystkie(m, 50) == {"a.jpg", "b.jpg"}  # po upływie interwału


def test_skan_nie_jest_powtarzany_w_obrebie_interwalu(folder, zegar, monkeypatch):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    wywolania = []
    oryginal = PhotoManager._scan_local
    monkeypatch.setattr(PhotoManager, "_scan_local",
                        lambda self, *a, **k: wywolania.append(1) or oryginal(self, *a, **k))
    for _ in range(30):
        m.get_random_photo()
    assert len(wywolania) == 1


def test_load_config_wymusza_ponowny_skan(folder, zegar):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    assert _wszystkie(m, 10) == {"a.jpg"}
    _plik(folder, "b.jpg")
    m.load_config()
    assert _wszystkie(m, 50) == {"a.jpg", "b.jpg"}


def test_zmiana_folderu_w_konfiguracji_porzuca_stara_liste(folder, tmp_path, zegar):
    _plik(folder, "a.jpg")
    inny = tmp_path / "inny"
    _plik(inny, "z.jpg")
    m = _manager(folder)
    assert _wszystkie(m, 10) == {"a.jpg"}
    _manager(inny)  # nadpisuje board_config.json
    m.load_config()
    assert _wszystkie(m, 10) == {"z.jpg"}


def test_chwilowo_niedostepny_folder_zachowuje_poprzednia_liste(folder, tmp_path, zegar, caplog):
    _plik(folder, "a.jpg")
    _plik(folder, "sub/b.jpg")
    m = _manager(folder)
    assert len(_wszystkie(m)) == 2
    ukryty = tmp_path / "odmontowany"
    folder.rename(ukryty)                      # współdzielony zasób zniknął
    zegar["t"] += photos.PHOTO_LIST_TTL + 1
    with caplog.at_level("WARNING"):
        assert _wszystkie(m, 50) == {"a.jpg", "sub/b.jpg"}
    ostrzezenia = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(ostrzezenia) == 1               # jedno ostrzeżenie na przebudowę
    ukryty.rename(folder)


def test_pusty_wynik_przy_niepustej_liscie_zachowuje_liste(folder, zegar):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    assert _wszystkie(m, 5) == {"a.jpg"}
    (folder / "a.jpg").unlink()
    zegar["t"] += photos.PHOTO_LIST_TTL + 1
    assert _wszystkie(m, 5) == {"a.jpg"}


def test_pusty_folder_od_poczatku_zwraca_none(folder):
    m = _manager(folder)
    assert m.get_random_photo() is None


def test_brak_natychmiastowego_powtorzenia_przy_dwoch_zdjeciach(folder):
    _plik(folder, "a.jpg")
    _plik(folder, "b.jpg")
    m = _manager(folder)
    poprzednie = m.get_random_photo()["proxy_url"]
    for _ in range(200):
        nowe = m.get_random_photo()["proxy_url"]
        assert nowe != poprzednie
        poprzednie = nowe


def test_jedno_zdjecie_moze_sie_powtarzac(folder):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    assert m.get_random_photo()["proxy_url"] == m.get_random_photo()["proxy_url"]


def test_rownolegle_zadania_nie_uruchamiaja_rownoleglych_skanow(folder, monkeypatch):
    _plik(folder, "a.jpg")
    m = _manager(folder)
    aktywne, maks, wywolania = [0], [0], [0]
    oryginal = PhotoManager._scan_local

    def wolny(self, *a, **k):
        aktywne[0] += 1
        wywolania[0] += 1
        maks[0] = max(maks[0], aktywne[0])
        time.sleep(0.1)
        try:
            return oryginal(self, *a, **k)
        finally:
            aktywne[0] -= 1

    monkeypatch.setattr(PhotoManager, "_scan_local", wolny)
    wyniki = []
    watki = [threading.Thread(target=lambda: wyniki.append(m.get_random_photo())) for _ in range(8)]
    for t in watki:
        t.start()
    for t in watki:
        t.join()
    assert maks[0] == 1
    assert wywolania[0] == 1
    assert all(w is not None for w in wyniki)


def test_resolve_local_przyjmuje_zagniezdzone_sciezki(folder):
    _plik(folder, "a/b/c.jpg", b"dane")
    m = _manager(folder)
    p = m.resolve_local("a/b/c.jpg")
    assert p is not None and p.read_bytes() == b"dane"


@pytest.mark.parametrize("rel", [
    "../x.jpg", "a/../../x.jpg", "/etc/passwd.jpg", "a//b.jpg", "a\\b.jpg",
    ".ukryty.jpg", "@eaDir/x.jpg", "#recycle/x.jpg", "a/.x/b.jpg", "", ".", "..",
    "a/\x00b.jpg",
])
def test_resolve_local_odrzuca_niebezpieczne_sciezki(folder, rel):
    _plik(folder, "a/b.jpg")
    _plik(folder, ".ukryty.jpg")
    _plik(folder, "@eaDir/x.jpg")
    _plik(folder, "#recycle/x.jpg")
    _plik(folder, "a/.x/b.jpg")
    m = _manager(folder)
    with pytest.raises(photos.PhotoPathError):
        m.resolve_local(rel)
