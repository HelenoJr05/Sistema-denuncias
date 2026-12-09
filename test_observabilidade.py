"""Testes da instrumentação: métricas Prometheus e logs JSON."""

import json
import logging

from fastapi.testclient import TestClient

import main
from main import app

DENUNCIA = {
    "data_ocorrido": "2026-01-10",
    "local_ocorrido": "Praça central",
    "descricao_ocorrido": "Descrição de teste.",
    "descricao_individuo": "Pessoa não identificada.",
}


def valor_metrica(texto: str, prefixo: str) -> float:
    """Soma o valor de todas as linhas que começam com o prefixo informado."""
    return sum(
        float(linha.rsplit(" ", 1)[1])
        for linha in texto.splitlines()
        if linha.startswith(prefixo)
    )


def test_metrics_expoe_formato_prometheus():
    client = TestClient(app)
    resp = client.get("/metrics")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    assert "http_requests_total" in resp.text or "app_info" in resp.text
    assert f'app_info{{version="{main.APP_VERSION}"}} 1.0' in resp.text
    assert "process_resident_memory_bytes" in resp.text  # consumo de recursos


def test_requisicoes_sao_contadas_por_rota_e_status(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DENUNCIAS_FILE", str(tmp_path / "d.json"))
    client = TestClient(app)
    antes = client.get("/metrics").text

    client.get("/health")
    client.get("/health")
    client.post("/denunciar", data={"data_ocorrido": "só um campo"})  # 422: erro do cliente

    depois = client.get("/metrics").text
    prefixo_ok = 'http_requests_total{method="GET",path="/health",status="200"}'
    prefixo_422 = 'http_requests_total{method="POST",path="/denunciar",status="422"}'
    assert valor_metrica(depois, prefixo_ok) - valor_metrica(antes, prefixo_ok) == 2
    assert valor_metrica(depois, prefixo_422) - valor_metrica(antes, prefixo_422) == 1
    assert "http_request_duration_seconds_bucket" in depois


def test_rota_com_parametro_nao_cria_uma_serie_por_valor():
    client = TestClient(app)
    client.get("/api/cep/123")
    client.get("/api/cep/456")
    texto = client.get("/metrics").text
    assert 'path="/api/cep/{cep}"' in texto
    assert 'path="/api/cep/123"' not in texto


def test_denuncia_registrada_incrementa_contador(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DENUNCIAS_FILE", str(tmp_path / "d.json"))
    client = TestClient(app)
    antes = valor_metrica(client.get("/metrics").text, "denuncias_registradas_total")
    assert client.post("/denunciar", data=DENUNCIA).status_code == 200
    depois = valor_metrica(client.get("/metrics").text, "denuncias_registradas_total")
    assert depois - antes == 1


def test_formato_do_log_e_json_e_nao_contem_dados_pessoais():
    registro = logging.LogRecord("denuncias", logging.INFO, __file__, 1, "x", None, None)
    registro.event = "http_request"
    registro.campos = {"method": "GET", "path": "/health", "status": 200}
    linha = main.JsonFormatter().format(registro)

    evento = json.loads(linha)
    assert evento["event"] == "http_request"
    assert evento["status"] == 200
    assert {"ts", "level", "version"} <= set(evento)
    assert "ip" not in evento and "client" not in evento


def test_log_de_requisicao_e_emitido(caplog):
    with caplog.at_level(logging.INFO, logger="denuncias"):
        TestClient(app).get("/health")
    registros = [r for r in caplog.records if getattr(r, "event", "") == "http_request"]
    assert registros, "nenhum log de requisição foi emitido"
    assert registros[-1].campos["path"] == "/health"
    assert registros[-1].campos["status"] == 200
