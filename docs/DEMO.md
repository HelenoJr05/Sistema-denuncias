# Roteiro da demonstração ao vivo (A3)

Fluxo a demonstrar: **Commit → Testes/SAST → Build/Deploy → Visualização no Dashboard**.
Duração prevista: 8 a 10 minutos.

## Antes da apresentação (30 minutos antes)

- [ ] Docker Desktop aberto e funcionando.
- [ ] Repositório clonado e atualizado (`git pull` na `main`).
- [ ] Imagens baixadas com antecedência (internet de sala de aula costuma falhar):
  `docker compose --profile observability pull`
- [ ] Stack no ar: `docker compose --profile observability up -d`
- [ ] Grafana aberto em http://localhost:3000 (o dashboard já é a página inicial).
- [ ] Terminal pronto com `python scripts/gerar_trafego.py --duracao 600` rodando em segundo plano.
- [ ] Abas abertas no navegador: GitHub (Actions), Grafana, repositório.
- [ ] **Ensaio feito**: a mesma mudança foi publicada ao menos uma vez antes (ver "Plano B").
- [ ] Versão da próxima tag definida (ex.: se a atual é `1.3.0`, a da demo é `1.3.1`).

## Roteiro

| Min | O que fazer | O que dizer |
|---|---|---|
| 0:00 | Mostrar o dashboard com tráfego rodando | "Aplicação no ar com tráfego sintético: latência, erros, tráfego e consumo de recursos em tempo real. Esta é a versão 1.3.0." |
| 1:30 | Mostrar o diagrama do pipeline no README | "Cada alteração passa por testes, análise estática, varredura de dependências e de imagem antes de ser publicada." |
| 2:30 | Criar branch e editar o texto da mensagem de sucesso em `main.py` (linha do `"mensagem"`); abrir o PR | "Uma alteração de código real, aberta como Pull Request. A `main` é protegida: não aceita push direto." |
| 3:30 | Abrir **Actions**: mostrar `build`, `sast` e `dependencias` rodando no PR | "Testes com PostgreSQL de verdade, SAST com Bandit, pip-audit e Trivy. Só com tudo verde o merge é liberado." |
| 5:00 | Fazer o merge; criar a release/tag `v1.3.1` | "Versionamento semântico: correção compatível, incrementa o PATCH." |
| 5:30 | Abrir o **CD**: mostrar segurança, testes, build, varredura da imagem, publicação | "A imagem só é publicada no registry depois de passar na varredura do Trivy." |
| 7:00 | No resumo do deploy, mostrar a versão e o smoke test | "Deploy simulado: sobe app e banco, grava uma denúncia, confere no PostgreSQL e reinicia a aplicação para provar que o dado persiste." |
| 7:30 | No terminal: `APP_TAG=1.3.1 docker compose --profile observability pull app` e depois `... up -d --no-build app` | "Agora a nova versão roda localmente, como seria em homologação." |
| 8:30 | Voltar ao Grafana: o painel **Versão em execução** passa a mostrar `1.3.1`; o tráfego continua | "A mudança chegou ao ambiente e o dashboard mostra a versão nova, com o tráfego sem interrupção relevante." |
| 9:30 | Encerrar com a análise de riscos do README | "Riscos identificados, o que foi mitigado e o que ainda está aberto." |

### Bônus (se sobrar tempo): o pipeline barrando código inseguro

1. Em outra branch, acrescente no `main.py`:
   ```python
   def calcular(expressao):
       return eval(expressao)
   ```
2. Abra o PR: o job **sast** fica vermelho (Bandit, B307) e o merge é bloqueado.
3. Diga: "O pipeline impede que código inseguro chegue à `main`." Feche o PR sem mesclar.

### Bônus: mostrar o dashboard reagindo a erros

`python scripts/gerar_trafego.py --duracao 60 --erros` — a taxa de erros 4xx sobe e a de
5xx permanece em zero (erros do cliente, não da aplicação).

## Plano B (se algo falhar ao vivo)

| Problema | O que fazer |
|---|---|
| Internet lenta, pipeline demorando | Mostrar a execução do ensaio (já concluída) em **Actions** e narrar o mesmo fluxo |
| CD falhou | É uma boa demonstração: mostrar o log, e executar o **rollback** (`rollback.yml`) para a versão anterior |
| Grafana sem dados | Conferir se o tráfego está rodando e se o Prometheus está *UP* em http://localhost:9090/targets |
| Painel de logs vazio | Conferir `docker compose --profile observability logs promtail`; o restante do dashboard independe dele |
| Docker não sobe | Usar os prints da pasta `docs/evidencias/` |

## Perguntas prováveis

- **Por que Trivy e Bandit, e não SonarQube?** SonarQube exige um servidor próprio; Bandit (SAST para Python) e Trivy rodam direto no runner, sem infraestrutura extra, e cobrem código, dependências, segredos e imagem.
- **Por que só CRITICAL bloqueia a imagem?** Vulnerabilidades altas no sistema operacional da imagem base aparecem com frequência e muitas não têm correção; bloquear por elas travaria entregas sem ganho de segurança. Elas aparecem no relatório do job.
- **O deploy é real?** Não: é simulado no runner do GitHub Actions, como o enunciado permite. O artefato publicado (imagem no GHCR) é o mesmo que seria implantado.
- **Como garantem o anonimato nos logs?** Nenhum log traz IP, corpo da requisição ou dados da denúncia; há teste automatizado verificando o formato do log.
- **O que falta?** Autenticação do painel admin, alertas automáticos, backup do banco e alinhar o formulário à API (ver README).
