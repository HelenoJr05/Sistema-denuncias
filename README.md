# 🛡️ Sistema de Denúncias Anônimas — Combate à Homofobia

Sistema web para registro anônimo de ocorrências de homofobia, entregue com um
pipeline **DevSecOps** completo (CI/CD, varredura de segurança, versionamento e
rollback) e uma stack de **observabilidade** (métricas, logs e dashboard no Grafana).

> Projeto da disciplina Integração DevOps — Ciência da Computação (CEUB) 2026/2.

---

## 📚 Sumário

1. [Arquitetura](#️-arquitetura)
2. [Pipeline DevSecOps](#-pipeline-devsecops)
3. [Observabilidade](#-observabilidade)
4. [Execução local](#-execução-local)
5. [Endpoints](#-endpoints)
6. [Testes](#-testes)
7. [Segredos](#-gestão-de-segredos)
8. [Versionamento e rollback](#-versionamento-e-rollback)
9. [Análise de riscos e post-mortem](#️-análise-de-riscos-e-post-mortem)
10. [Estrutura do repositório](#-estrutura-do-repositório)
11. [Limitações conhecidas](#️-limitações-conhecidas)

---

## ☁️ Arquitetura

```mermaid
flowchart LR
    U([Usuário]) -->|HTTP :8000| APP

    subgraph compose["docker compose"]
        APP["app<br/>FastAPI + Jinja2"]
        DB[("db<br/>PostgreSQL 16<br/>volume pgdata")]
        PROM["prometheus<br/>métricas"]
        PT["promtail<br/>coletor de logs"]
        LOKI[("loki<br/>logs")]
        GRAF["grafana<br/>dashboard :3000"]
    end

    APP -->|SQL| DB
    APP -->|"GET /metrics (a cada 5 s)"| PROM
    APP -. "stdout JSON" .-> PT
    PT --> LOKI
    PROM --> GRAF
    LOKI --> GRAF
    APP -->|"HTTPS (CEP)"| VIACEP([ViaCEP])
    ADM([Equipe]) -->|":3000"| GRAF
```

| Componente | Função |
|---|---|
| **app** | API FastAPI que serve o formulário, registra denúncias, expõe `/health` e `/metrics` e escreve logs em JSON |
| **db** | PostgreSQL 16 com as denúncias (volume `pgdata`) |
| **prometheus** | Coleta e armazena as métricas da aplicação |
| **promtail + loki** | Coletam e armazenam os logs estruturados dos containers |
| **grafana** | Dashboard provisionado automaticamente (métricas + logs) |
| **ViaCEP** | API pública externa usada para enriquecer o endereço pelo CEP |

Os serviços de observabilidade ficam no *profile* `observability` do compose, então
o deploy normal (e o CD) sobe só `app` + `db`.

> **Nota:** existe também um protótipo anterior publicado na AWS
> (S3 + API Gateway + Lambda + DynamoDB), mantido apenas como prova de conceito.
> A fonte da verdade do projeto é este repositório (FastAPI + Docker).

---

## 🔐 Pipeline DevSecOps

```mermaid
flowchart LR
    DEV([Commit / Pull Request]) --> CI

    subgraph CI["CI — a cada push/PR para main"]
        direction TB
        B["build<br/>flake8 + pytest + PostgreSQL"]
        S["sast<br/>Bandit"]
        D["dependencias<br/>pip-audit + Trivy fs"]
    end

    CI -->|"verde → merge"| MAIN[(main protegida)]
    MAIN -->|"tag vX.Y.Z"| CD

    subgraph CD["CD — a cada tag de versão"]
        direction TB
        T["Testes"] --> BP
        SEG["Segurança<br/>Bandit + pip-audit + Trivy"] --> BP
        BP["Build da imagem<br/>→ varredura Trivy da imagem<br/>→ push no GHCR"]
        BP --> R["Release no GitHub"]
        BP --> DP["Deploy em homologação (simulado)<br/>compose + smoke test"]
    end

    DP -.->|"falhou?"| RB["Rollback manual<br/>(workflow rollback.yml)"]
    DP --> OBS["Dashboard Grafana<br/>(execução local)"]
```

### Etapas e portões de qualidade

| Etapa | Ferramenta | O que verifica | Quando bloqueia |
|---|---|---|---|
| Lint | flake8 | Estilo e erros de sintaxe | Qualquer ocorrência |
| Testes | pytest (+ PostgreSQL de serviço) | Regras de negócio, persistência, métricas | Qualquer falha |
| **SAST** | **Bandit** | Padrões inseguros no código: `eval`, `shell=True`, SQL concatenado, criptografia fraca… | Severidade média ou alta |
| **Dependências** | **pip-audit** | CVEs conhecidas nas bibliotecas Python | Qualquer vulnerabilidade |
| **Segredos e IaC** | **Trivy** (`fs`) | Segredos no código e más práticas no `Dockerfile` | Severidade alta ou crítica |
| **Imagem de container** | **Trivy** (`image`) | CVEs no sistema operacional e nos pacotes da imagem, **antes** de publicar | Severidade crítica com correção disponível |
| Deploy simulado | docker compose + smoke test | App sobe com o banco, grava no PostgreSQL e mantém o dado após reinício | Qualquer falha |

A imagem só é publicada no GHCR **depois** de aprovada na varredura (build → scan → push).
Falhas altas sem correção disponível aparecem no relatório do job, mas não bloqueiam.

Complementos: **Dependabot** (`.github/dependabot.yml`) abre PRs semanais para
dependências Python, imagem base do Docker e GitHub Actions.

### Proteção da branch principal

A `main` é protegida por um *ruleset*: push direto bloqueado (sem bypass), merge somente
via Pull Request e com o check `build` verde. Recomenda-se também exigir os checks `sast`
e `dependencias` em *Settings → Rules → Rulesets → main → Require status checks*.

---

## 📈 Observabilidade

A aplicação é instrumentada para emitir **métricas** (Prometheus) e **logs** (JSON).

**Métricas** — `GET /metrics`:

| Métrica | Tipo | Uso no dashboard |
|---|---|---|
| `http_requests_total{method,path,status}` | contador | Tráfego e taxa de erros |
| `http_request_duration_seconds` | histograma | Latência p50/p95/p99 |
| `http_requests_in_progress` | gauge | Requisições simultâneas |
| `denuncias_registradas_total` | contador | Métrica de negócio |
| `viacep_consultas_total{resultado}` | contador | Saúde da dependência externa |
| `app_info{version}` | gauge | Versão em execução |
| `process_cpu_seconds_total`, `process_resident_memory_bytes` | padrão | Consumo de CPU e memória |

O rótulo `path` usa o padrão da rota (`/api/cep/{cep}`), não o valor real, para não
criar uma série por CEP consultado.

**Logs** — uma linha JSON por evento, com `ts`, `level`, `event`, `version` e, nas
requisições, `method`, `path`, `status` e `duration_ms`. **Por ser um sistema anônimo,
os logs nunca contêm IP, corpo da requisição nem dados da denúncia**; o log de acesso
padrão do uvicorn (que registra IP) é desativado.

**Dashboard** — *Sistema de Denúncias: Observabilidade*, provisionado automaticamente:

| Indicador pedido | Painéis |
|---|---|
| **Latência** | Latência p95 (destaque) e p50/p95/p99 ao longo do tempo |
| **Taxa de erros** | Taxa de erros 5xx (destaque) e 4xx/5xx ao longo do tempo |
| **Tráfego** | Req/s total, por status HTTP e por rota; denúncias registradas |
| **Consumo de recursos** | CPU e memória (RSS) da aplicação |
| Extras | Versão em execução, aplicação no ar, consultas ao ViaCEP, logs estruturados (Loki) |

---

## 🚀 Execução local

**Requisitos:** Docker com Docker Compose. Python 3.11+ apenas para rodar o script de tráfego e os testes.

```bash
git clone https://github.com/HelenoJr05/Sistema-denuncias
cd Sistema-denuncias

# Aplicação + banco
docker compose up --build

# Aplicação + banco + observabilidade (Prometheus, Loki, Promtail, Grafana)
docker compose --profile observability up --build -d
```

| Serviço | Endereço |
|---|---|
| Aplicação | http://localhost:8000 |
| Métricas brutas | http://localhost:8000/metrics |
| **Grafana (dashboard)** | http://localhost:3000 (visualização sem login; administração: `admin` / senha de `GRAFANA_ADMIN_PASSWORD`, padrão `admin`) |
| Prometheus | http://localhost:9090 |

Para ver o dashboard "ganhar vida", gere tráfego:

```bash
python scripts/gerar_trafego.py --duracao 120          # tráfego normal
python scripts/gerar_trafego.py --duracao 120 --erros  # com mais erros 4xx
```

Para parar: `docker compose --profile observability down` (acrescente `-v` para apagar também os dados).

**Senhas:** crie um arquivo `.env` (não versionado) com `POSTGRES_PASSWORD=...` e
`GRAFANA_ADMIN_PASSWORD=...` (sem caracteres especiais). Sem ele, valem valores padrão
apenas para desenvolvimento local.

**Rodar uma versão publicada (imagem do GHCR):**

```bash
APP_TAG=1.3.0 docker compose --profile observability pull app
APP_TAG=1.3.0 docker compose --profile observability up -d --no-build
```

Imagem: `ghcr.io/helenojr05/sistema-denuncias` (tags `X.Y.Z` e `latest`).

**Sem Docker:**

```bash
pip install -r requirements.txt
uvicorn main:app --reload     # sem DATABASE_URL, grava em denuncias.json (só desenvolvimento)
```

---

## 🔌 Endpoints

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Formulário de denúncia (HTML) |
| POST | `/denunciar` | Registra denúncia (form-data) |
| GET | `/api/cep/{cep}` | Consulta endereço no ViaCEP |
| GET | `/admin/denuncias` | Painel administrativo (HTML) |
| GET | `/api/denuncias` | Lista as denúncias em JSON, da mais recente para a mais antiga (consumido pelo painel) |
| GET | `/health` | `{"status": "ok", "version": "X.Y.Z"}` |
| GET | `/metrics` | Métricas no formato Prometheus |

Campos de `POST /denunciar`: `data_ocorrido`*, `local_ocorrido`*,
`descricao_ocorrido`*, `descricao_individuo`*, `horario_ocorrido`,
`tipo_ocorrido`, `cep_ocorrido` (*obrigatórios).

---

## 🧪 Testes

```bash
pip install -r requirements.txt

pytest                   # testes mockados (sem internet); é o que o CI roda
pytest -m integration    # testes reais contra o ViaCEP (requer internet)

# persistência contra um PostgreSQL real (o CI sobe um automaticamente)
TEST_DATABASE_URL=postgresql://denuncias:denuncias@localhost:5432/denuncias pytest -m postgres
```

Verificações de segurança localmente:

```bash
pip install bandit pip-audit
bandit -r main.py -ll          # SAST
pip-audit -r requirements.txt  # dependências
```

---

## 🔑 Gestão de segredos

- Nenhuma credencial fica no código nem no repositório.
- O login no registry (GHCR) usa o `GITHUB_TOKEN`, gerado pelo GitHub Actions a cada
  execução e descartado ao final.
- A senha do PostgreSQL no deploy simulado é gerada aleatoriamente a cada execução e
  mascarada nos logs.
- Localmente, senhas vêm de variáveis de ambiente (`.env` fora do controle de versão);
  os valores padrão do compose servem só para desenvolvimento.
- O Trivy varre o repositório em busca de segredos a cada push/PR.

---

## 🏷️ Versionamento e rollback

Versionamento semântico (`vX.Y.Z`): cada tag gera a imagem no GHCR e uma release.
Rollback manual pelo workflow `rollback.yml`, com a simulação documentada em
[docs/ROLLBACK.md](docs/ROLLBACK.md).

| Versão | O que mudou |
|---|---|
| `1.0.0` | Primeira versão estável |
| `1.1.0` | Versão com defeito proposital (simulação de falha) |
| `1.1.1` | Correção do defeito |
| `1.2.0` | Persistência em PostgreSQL |
| `1.3.0` | DevSecOps (SAST, dependências, imagem) e observabilidade |

---

## ⚠️ Análise de riscos e post-mortem

### Matriz de riscos

| # | Risco | Impacto | Probab. | Mitigação | Situação |
|---|---|---|---|---|---|
| 1 | **Painel `/admin/denuncias` e `/api/denuncias` sem autenticação**: qualquer pessoa com acesso à rede lê as denúncias | Alto | Média | Nenhuma ainda; recomendado autenticação (OAuth/JWT) e rede restrita | 🔴 Aberto |
| 2 | Quebra do anonimato por logs ou métricas | Alto | Baixa | Logs sem IP, sem corpo de requisição e sem dados da denúncia; teste automatizado do formato do log | 🟢 Mitigado |
| 3 | Dependência Python com vulnerabilidade conhecida | Médio | Média | `pip-audit` no CI e no CD; Dependabot semanal | 🟢 Mitigado |
| 4 | Imagem de container com CVE crítica | Alto | Média | Varredura Trivy antes de publicar; bloqueio em CRITICAL com correção | 🟢 Mitigado |
| 5 | Segredo vazado no repositório | Alto | Baixa | Trivy `secret`; token efêmero; senha do banco gerada por execução | 🟢 Mitigado |
| 6 | Código inseguro entrando na `main` | Alto | Média | Bandit no CI; `main` protegida (PR + checks, sem bypass) | 🟢 Mitigado |
| 7 | Release defeituosa em produção | Alto | Média | Smoke test no deploy; rollback testado (v1.1.0 → 1.0.0) | 🟢 Mitigado |
| 8 | Perda de dados do banco | Alto | Baixa | Volume persistente; **sem backup automatizado** | 🟡 Parcial |
| 9 | Indisponibilidade do ViaCEP | Baixo | Média | Timeout de 5 s e degradação graciosa (denúncia é salva sem o endereço); métrica `viacep_consultas_total` | 🟢 Mitigado |
| 10 | `/metrics` exposto publicamente | Baixo | Média | Em produção, restringir por rede/proxy; no compose, Prometheus e Grafana ficam só em `localhost` | 🟡 Parcial |
| 11 | XSS armazenado: texto anônimo das denúncias exibido no painel administrativo | Alto | Média | O painel escapa todo texto antes de exibir; teste automatizado garante o uso do escape | 🟢 Mitigado |

### Post-mortem: falha da release v1.1.0

Incidente **simulado de propósito** na A2 para exercitar o rollback.

| | |
|---|---|
| **Resumo** | O deploy em homologação da `v1.1.0` falhou: a aplicação não subia (porta 8000 inacessível). |
| **Impacto** | Nenhum em usuários reais (ambiente de homologação). Durante a falha, a tag `latest` apontava para a versão com defeito. |
| **Detecção** | Pelo smoke test do deploy, cerca de 1 min 30 s após a publicação da release. |
| **Causa raiz** | Erro de digitação no `CMD` do `Dockerfile` (`main:apps` em vez de `main:app`): o uvicorn não encontrava o objeto da aplicação e o container reiniciava em loop. |
| **Resolução** | Rollback para a `1.0.0` pelo workflow `rollback.yml` (14 s), validado por smoke test; depois, PR corrigindo o `CMD` e lançamento da `v1.1.1`. |
| **Por que o CI não pegou** | O CI não constrói nem sobe a imagem; só o CD faz isso. |

**Ações de melhoria:**

| Ação | Situação |
|---|---|
| Smoke test no deploy como barreira (foi o que detectou o problema) | ✅ Feito (A2) |
| Rollback documentado e automatizado | ✅ Feito (A2) |
| Varredura e portão de segurança antes de publicar a imagem | ✅ Feito (A3) |
| Observabilidade para detectar falhas em execução (taxa de erros, aplicação no ar) | ✅ Feito (A3) |
| Construir a imagem e testar o `/health` já no CI, para barrar o defeito antes do merge | ⏳ Pendente |
| Mover a tag `latest` somente depois que o deploy em homologação passar | ⏳ Pendente |
| Alertas automáticos (Alertmanager) a partir das métricas | ⏳ Pendente |

---

## 📁 Estrutura do repositório

```
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                  # CI: build (lint + testes), sast, dependencias
│   │   ├── cd.yml                  # CD: segurança, build, scan da imagem, GHCR, release, deploy simulado
│   │   └── rollback.yml            # Rollback manual para uma versão anterior
│   └── dependabot.yml              # Atualização semanal de dependências
├── observability/
│   ├── prometheus/                 # Coleta de métricas
│   ├── loki/  promtail/            # Armazenamento e coleta de logs
│   └── grafana/                    # Datasources e dashboard provisionados
├── docs/
│   ├── ROLLBACK.md                 # Versionamento semântico e simulação de rollback
│   ├── DEMO.md                     # Roteiro da demonstração ao vivo
│   └── evidencias/                 # Prints
├── scripts/gerar_trafego.py        # Gerador de tráfego para o dashboard
├── templates/                      # Templates Jinja2
├── main.py                         # Aplicação FastAPI (métricas e logs incluídos)
├── test_*.py                       # Testes (integração, health, persistência, observabilidade, frontend)
├── Dockerfile  docker-compose.yml
├── pytest.ini  requirements.txt
└── .flake8  .dockerignore
```

---

## ⚠️ Limitações conhecidas

- O ambiente de homologação é **simulado** (efêmero, roda no runner do GitHub Actions);
  o dashboard é exibido a partir da execução local do `docker compose`.
- `/admin/denuncias` e `/api/denuncias` ainda não têm autenticação (risco 1).
- Sem migrações de esquema (a tabela é criada na inicialização, se não existir).
- Sem alertas automáticos nem backup do banco.

---

## 📞 Contatos de Emergência

- **190** — Polícia Militar
- **Disque 100** — Direitos Humanos (MMFDH)

---

## 🛠️ Tecnologias

Python 3.11 · FastAPI · Jinja2 · httpx · PostgreSQL 16 · psycopg · Prometheus · Grafana ·
Loki · Promtail · Bandit · pip-audit · Trivy · pytest · Docker · GitHub Actions · GHCR
