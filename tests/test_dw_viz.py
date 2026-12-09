"""Testes dos estágios dw e viz."""

from estagios_util import rodar_estagio


def test_dw_top5_empates_e_casas(tmp_path):
    entrada = tmp_path / "revenue_by_category.csv"
    entrada.write_text(
        "category,revenue\nb,10.00\na,10.00\nc,5.5\nd,100.00\ne,1.00\nf,0.50\n"
    )
    saida = tmp_path / "top_categories.csv"
    assert rodar_estagio("dw", entrada, saida).returncode == 0
    assert saida.read_text() == (
        "category,revenue,rank\nd,100.00,1\na,10.00,2\nb,10.00,3\nc,5.50,4\ne,1.00,5\n"
    )


def test_dw_menos_de_5(tmp_path):
    entrada = tmp_path / "r.csv"
    entrada.write_text("category,revenue\nx,1.00\n")
    saida = tmp_path / "t.csv"
    assert rodar_estagio("dw", entrada, saida).returncode == 0
    assert saida.read_text() == "category,revenue,rank\nx,1.00,1\n"


def test_viz_participacao(tmp_path):
    entrada = tmp_path / "top_categories.csv"
    entrada.write_text("category,revenue,rank\nb,1.00,2\na,2.00,1\n")
    saida = tmp_path / "dashboard_dataset.csv"
    assert rodar_estagio("viz", entrada, saida).returncode == 0
    assert saida.read_text() == (
        "category,revenue,rank,pct_share\na,2.00,1,66.67\nb,1.00,2,33.33\n"
    )
