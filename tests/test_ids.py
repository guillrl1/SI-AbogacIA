import pytest

from abogacia.ids import es_id_articulo, normalizar_id_articulo, numero_legible


@pytest.mark.parametrize(
    "cita, esperado",
    [
        ("Artículo 234", "art_234"),
        ("art. 234 bis", "art_234_bis"),
        ("Art. 234bis CP", "art_234_bis"),
        ("artículo 570 quáter", "art_570_quater"),
        ("Artículo 340 quater ", "art_340_quater"),
        ("art_31_bis", "art_31_bis"),
        ("138", "art_138"),
        ("Artículo 021", "art_21"),
    ],
)
def test_normalizar(cita, esperado):
    assert normalizar_id_articulo(cita) == esperado


def test_cita_sin_numero():
    with pytest.raises(ValueError):
        normalizar_id_articulo("Disposición adicional primera")


def test_es_id_y_numero_legible():
    assert es_id_articulo("art_234_bis")
    assert not es_id_articulo("art_234_xyz")
    assert not es_id_articulo("234")
    assert numero_legible("art_570_quater") == "570 quater"


def test_un_ano_no_se_lee_como_articulo():
    import pytest

    with pytest.raises(ValueError):
        normalizar_id_articulo("1995")
    assert normalizar_id_articulo("art. 234.1") == "art_234"
