# TokenController - contexto para o Claude Code

Projeto pessoal do João (pt-BR; responder sempre em português). Monitor do uso do plano do Claude
(sessão 5h e semana) + tokens do Claude Code. Python, licença MIT, código aberto, editado no PyCharm/IntelliJ.
Windows 11 é o alvo. Pasta: `C:\Jmj Desenvolvimento\Workspace-claude\TokenController`.

## Arquitetura
- `tokencontroller/service.py` - junta as fontes num `Snapshot` (plan + code). Não depende de GUI.
- `tokencontroller/api_usage.py` - **fonte principal (exata)**: lê o token de `~/.claude/.credentials.json`
  (`claudeAiOauth.accessToken`, só leitura, nunca renova/salva) e faz GET
  `https://api.anthropic.com/api/oauth/usage` (headers: Bearer, `anthropic-beta: oauth-2025-04-20`,
  `anthropic-version: 2023-06-01`). Intervalo mín. 60 s (padrão 120), backoff em 429. Aceita resposta
  no formato `limits[]` (kind/group/percent/resets_at/scope) e no antigo (`five_hour.utilization`...).
  Produtos em `seven_day_breakdown.rows`. Leituras salvas em `%APPDATA%\TokenController\history.json`.
- `tokencontroller/plan_usage.py` - **reserva (estimada)**: `plan-usage-history.json` do Claude Desktop.
  No PC do João (Desktop da Microsoft Store) fica em `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\`.
  Só atualiza quando o Desktop grava; reset é deduzido do histórico (impreciso).
- `tokencontroller/code_logs.py` - tokens reais do Claude Code (`~/.claude/projects/**/*.jsonl`), incremental,
  deduplicado por message.id+requestId. Nunca lê o texto das mensagens.
- `tokencontroller/qtgui/` - **interface nova (PySide6)**: `panel.py` (cartão frameless com anéis animados,
  modo compacto), `app.py` (bandeja com ícone dinâmico, notificações, thread de leitura -> Signal),
  `details.py` (abas com cartões, gráficos QPainter, tabelas), `settings.py`, `widgets.py`, `theme.py` (paleta + QSS).
- `tokencontroller/gui/` - interface antiga em tkinter, só como reserva se PySide6 faltar.
- `__main__.py`: `python main.py` (painel), `report [--json] [--watch N]`, `config`, `diagnostico`.
- Testes: `python -m unittest discover -s tests -v` (24 testes; `test_api.py` usa servidor HTTP falso local).

## Decisões já tomadas (não reverter sem perguntar)
- User-Agent honesto (`TokenController/...`), NÃO se passar pelo Claude Code. Configurável em `api_user_agent`.
- A única rede do programa é api.anthropic.com. Dependências externas são OK (PySide6).
- `data_source`: auto (servidor com reserva local) | api | local.
- Atalho com ícone: `criar_atalho.bat` -> `tools/criar_atalho.ps1` (prefere pythonw do python.org).
  Python do João: `C:\Users\joao.bittencourt\AppData\Local\Python\pythoncore-3.15-64\`.

## Estado atual / próximos passos
1. Interface Qt já roda e foi revisada (30/11/2026). Painel redimensionável: arrastar bordas/cantos ou Ctrl+roda
   muda a escala proporcional (`Config.scale`, 0.75-2.0; menu "Tamanho"). Largura nunca fica menor que o texto.
   ARMADILHA: não pôr `font-size`/`font-family` no seletor `*` do QSS - anula todo `setFont()`. A fonte padrão vai em
   `qapp.setFont`; no painel os `SLabel` definem a fonte via QSS próprio. Prévia sem abrir janela: plataforma
   padrão do Windows + `widget.grab()` (com `QT_QPA_PLATFORM=offscreen` as fontes viram quadrados). Cuidado: cada
   prévia com `UsageService` real consulta o servidor e pode tomar 429.
2. Objetivo do João: interface **bonita e agradável**, "o máximo possível". Tema escuro, destaque laranja #d97757.
3. O commit git das mudanças desde o primeiro commit ainda não foi feito.
4. Ideias: estimativa de custo em US$ por modelo, exportar CSV, empacotar .exe com PyInstaller.
