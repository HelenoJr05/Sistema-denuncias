#!/usr/bin/env python3
"""Gera tráfego realista contra a aplicação para alimentar o dashboard do Grafana.

Uso (somente biblioteca padrão, funciona em Windows, Linux e macOS):

    python scripts/gerar_trafego.py                 # 60 segundos, ~5 requisições/s
    python scripts/gerar_trafego.py --duracao 120   # 2 minutos
    python scripts/gerar_trafego.py --erros         # inclui bastante tráfego inválido (422/404)
    python scripts/gerar_trafego.py --url http://localhost:8000
"""

import argparse
import random
import time
import urllib.error
import urllib.parse
import urllib.request

TIPOS = ["Agressão verbal", "Agressão física", "Discriminação", "Ameaça", "Outro"]


def requisitar(url, dados=None):
    corpo = urllib.parse.urlencode(dados).encode() if dados is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=corpo), timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as erro:
        return erro.code
    except urllib.error.URLError:
        return 0


def denuncia_valida():
    return {
        "data_ocorrido": "2026-12-01",
        "horario_ocorrido": f"{random.randint(0, 23):02d}:{random.randint(0, 59):02d}",
        "local_ocorrido": "Local de teste (tráfego sintético)",
        "descricao_ocorrido": "Registro gerado pelo script de demonstração.",
        "descricao_individuo": "Sem identificação.",
        "tipo_ocorrido": random.choice(TIPOS),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--duracao", type=int, default=60, help="segundos (padrão: 60)")
    ap.add_argument("--taxa", type=float, default=5, help="requisições por segundo (padrão: 5)")
    ap.add_argument("--erros", action="store_true", help="aumenta a proporção de requisições com erro")
    args = ap.parse_args()

    # (peso, ação): mistura de leitura, escrita e requisições inválidas
    peso_erro = 5 if args.erros else 1
    acoes = [
        (40, lambda: requisitar(f"{args.url}/health")),
        (20, lambda: requisitar(f"{args.url}/")),
        (15, lambda: requisitar(f"{args.url}/admin/denuncias")),
        (15, lambda: requisitar(f"{args.url}/denunciar", denuncia_valida())),
        (5, lambda: requisitar(f"{args.url}/api/cep/70040010")),
        (3 * peso_erro, lambda: requisitar(f"{args.url}/denunciar", {"data_ocorrido": "incompleta"})),  # 422
        (2 * peso_erro, lambda: requisitar(f"{args.url}/rota-inexistente")),  # 404
    ]
    pesos = [p for p, _ in acoes]

    print(f"Gerando tráfego em {args.url} por {args.duracao}s (~{args.taxa:g} req/s). Ctrl+C para parar.")
    contagem = {}
    fim = time.time() + args.duracao
    try:
        while time.time() < fim:
            status = random.choices(acoes, weights=pesos)[0][1]()
            contagem[status] = contagem.get(status, 0) + 1
            time.sleep(random.expovariate(args.taxa))
    except KeyboardInterrupt:
        pass
    print("Respostas por status:", dict(sorted(contagem.items())))
    if contagem.get(0):
        print("Atenção: houve falhas de conexão (status 0). A aplicação está no ar?")


if __name__ == "__main__":
    main()
