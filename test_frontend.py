"""Formulário e painel administrativo falam com a própria API (e não com a AWS)."""

from fastapi.testclient import TestClient

import main
from main import app

DENUNCIA = {
    "data_ocorrido": "2026-01-10",
    "local_ocorrido": "Praça central",
    "descricao_ocorrido": "Descrição de teste.",
    "descricao_individuo": "Pessoa não identificada.",
}


def test_paginas_nao_apontam_para_a_aws():
    client = TestClient(app)
    for rota in ("/", "/admin/denuncias"):
        assert "amazonaws.com" not in client.get(rota).text, f"{rota} ainda aponta para a AWS"


def test_painel_le_da_api_local():
    html = TestClient(app).get("/admin/denuncias").text
    assert "/api/denuncias" in html


def test_denuncia_aparece_na_api_do_painel(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DENUNCIAS_FILE", str(tmp_path / "d.json"))
    client = TestClient(app)
    protocolo = client.post("/denunciar", data=DENUNCIA).json()["protocolo"]

    lista = client.get("/api/denuncias").json()
    assert lista["total"] == 1
    assert lista["denuncias"][0]["protocolo"] == protocolo


def test_api_denuncias_vem_da_mais_recente_para_a_mais_antiga(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DENUNCIAS_FILE", str(tmp_path / "d.json"))
    client = TestClient(app)
    primeiro = client.post("/denunciar", data=DENUNCIA).json()["protocolo"]
    segundo = client.post("/denunciar", data=DENUNCIA).json()["protocolo"]

    protocolos = [d["protocolo"] for d in client.get("/api/denuncias").json()["denuncias"]]
    assert protocolos == [segundo, primeiro]


def test_painel_escapa_html_das_denuncias():
    """O texto das denúncias é anônimo e não confiável: o painel nunca o insere sem escapar."""
    html = TestClient(app).get("/admin/denuncias").text
    assert "esc(d.descricao_ocorrido)" in html
    assert "${d.descricao_ocorrido" not in html
