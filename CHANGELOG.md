# Novidades

## 1.3.0

- **Novo nome: Tokanner** (antes TokenController). Executável `Tokanner.exe`, pacote `tokanner`,
  dados em `%APPDATA%\Tokanner`.
- Na primeira abertura, tudo do nome antigo é migrado sozinho: pasta de dados (config, histórico,
  posição, log), "abrir junto com o Windows" e a cópia antiga em execução é fechada.
- Ícone novo: tucano com olho de scanner.
- **Codex (ChatGPT)**: nova seção no painel com os limites do plano do ChatGPT para o Codex (sessão 5h
  e semana nos planos pagos; 30 dias no grátis) e os tokens de hoje, lidos de `~/.codex/sessions`.
  Sem rede, sem senha e sem ler o texto das conversas. Também entra na bandeja, nos alertas e no `report`.
- **Uma IA por vez, ou várias:** o painel mostra só a IA escolhida (na 1ª abertura, a que estiver
  instalada). O botão ⇄ (ou o botão direito → "IA exibida") troca na hora. Marcando mais de uma, cada
  IA vira uma linha com o nome na frente. Quem não exibe o Claude não faz nenhuma consulta à Anthropic.
- **Marca "agora" nos anéis**, como no site do Claude: um traço branco mostra onde você está na
  janela, e embaixo aparece "agora: 1h 06min de 5h" / "agora: dia 7 de 7". Se o anel colorido passou
  do traço, você está gastando mais rápido que o tempo. Também nos detalhes e no `report`.
- **Uso coberto por créditos** (ex.: crédito promocional "$23.58 / $500 usados"): aparece num bloco
  próprio no painel, nos detalhes e no `report` quando o servidor informar. Não conta para os limites
  de 5h e da semana. Inclui o "uso extra" pago, se estiver ligado.
- Log mais claro: registra quando o painel é mostrado, escondido ou minimizado (e por quê), e quando o
  Windows encerra a sessão. Ajuda a explicar um painel que "sumiu".

## 1.2.0 - 30/11/2026

**Correções**
- O painel "sumia do nada": ficava atrás da barra de tarefas quando era salvo em cima dela. Agora ele
  sempre se encaixa na área útil da tela (ao soltar, redimensionar, abrir e quando o monitor muda).
- Abrir o programa de novo fecha a cópia que estava aberta (antes acumulavam várias, invisíveis).
- "Atualizado há 19 min": com várias cópias, uma ficava presa esperando o servidor (429). Agora os
  processos reaproveitam a leitura um do outro, e reabrir o programa não consulta o servidor antes
  de 2 min da última leitura.
- A previsão "chega a 100% em ~X" ficava parada entre leituras. Agora anda com o relógio e, sem
  leitura nova há mais de 10 min, aparece apagada com a idade dos dados.
- O histórico não grava mais a mesma leitura duas vezes.

**Novidades**
- Ícone novo: dois anéis como os do painel (sessão e semana), com desenho próprio para os tamanhos
  pequenos da barra de tarefas e da bandeja.
- `TokenController.exe`: um arquivo só, roda sem instalar Python (gerado por `scripts\gerar_exe.bat`).
  "Iniciar com o Windows" aponta para o próprio `.exe`.
- Log em arquivo: `%APPDATA%\TokenController\tokencontroller.log` (bandeja → Abrir log). Registra
  erros, falhas do servidor e cópias substituídas; nunca o token nem suas mensagens.
- Projeto reorganizado em pacotes (`core`, `sources`, `ui`), com `pyproject.toml`.
  Rode com `python -m tokencontroller`; os `.bat` do Windows ficam em `scripts\`.

## 1.1.0

- Interface nova em PySide6: painel com anéis animados, modo compacto, redimensionável, ícone na
  bandeja com o % da sessão, notificações e janela de detalhes com gráficos.
- Leitura exata do uso pelo servidor da Anthropic (o arquivo do Claude Desktop vira reserva).
- Ícone próprio e scripts para criar atalho e iniciar com o Windows.

## 1.0.0

- Primeira versão: painel em tkinter com o uso estimado pelo arquivo do Claude Desktop e os tokens
  do Claude Code.
