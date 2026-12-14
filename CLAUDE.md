# Tokanner - contexto para o Claude Code

Projeto pessoal (pt-BR; responder sempre em português). Monitor do uso do plano do Claude
(sessão 5h e semana) + tokens do Claude Code. Python, licença MIT, código aberto, editado no PyCharm/IntelliJ.
Windows 11 é o alvo. Dados específicos da máquina do autor ficam em `CLAUDE.local.md` (fora do git).

## Arquitetura (camadas: core -> sources -> service -> ui/cli; nada de baixo importa algo de cima)
- `tokanner/service.py` - junta as fontes num `Snapshot` (plan + code). Não depende de GUI.
- `tokanner/sources/api.py` - **fonte principal (exata)**: lê o token de `~/.claude/.credentials.json`
  (`claudeAiOauth.accessToken`, só leitura, nunca renova/salva) e faz GET
  `https://api.anthropic.com/api/oauth/usage` (headers: Bearer, `anthropic-beta: oauth-2025-04-20`,
  `anthropic-version: 2023-06-01`). Intervalo mín. 60 s (padrão 120), backoff em 429. Aceita resposta
  no formato `limits[]` (kind/group/percent/resets_at/scope) e no antigo (`five_hour.utilization`...).
  Produtos em `seven_day_breakdown.rows`. Créditos em US$ (`parse_credits`, tolerante: `promo_credits` etc. +
  `extra_usage` ligado) -> `PlanStatus.credits`; o formato desses campos ainda não foi visto preenchido (dez/2026),
  campos novos preenchidos têm só o NOME registrado no log (`new_fields`). Marca "agora": `Gauge.window_ms`/`elapsed_pct`. Leituras salvas em `%APPDATA%\Tokanner\history.json`.
- `tokanner/sources/desktop.py` - **reserva (estimada)**: `plan-usage-history.json` do Claude Desktop.
  No Desktop da Microsoft Store fica em `%LOCALAPPDATA%\Claude-Data\claude_<id>\`.
  Só atualiza quando o Desktop grava; reset é deduzido do histórico (impreciso).
- `tokanner/sources/code_logs.py` - tokens reais do Claude Code (`~/.claude/projects/**/*.jsonl`), incremental,
  deduplicado por message.id+requestId. Nunca lê o texto das mensagens.
- `tokanner/sources/codex_logs.py` - Codex/ChatGPT (`$CODEX_HOME` ou `~/.codex/sessions|archived_sessions/**/*.jsonl`).
  Subclasse do `CodeLogScanner` (sobrescreve `_iter_files`/`_parse`). Eventos `event_msg/token_count`:
  `info.last_token_usage` (input JÁ inclui cached; output já inclui reasoning) e `rate_limits.primary/secondary`
  (`used_percent`, `window_minutes`, `resets_at` epoch s; antigo `resets_in_seconds`). Grátis = só primary de 43200 min.
  Dedup por id da sessão + `total_token_usage.total_tokens`. Limites = evento mais recente; sem rede.
  `Config.ais` (lista; vazia = 1ª instalada, via `service.selected_ais`). Pedido do autor: interface limpa, UMA IA
  por vez trocada pelo botão ⇄ (`Panel._ai_menu`); várias marcadas = uma linha por IA com o nome na frente
  (`Panel.crow`, compacto). Claude não exibido => `Snapshot.show_claude=False` e NENHUMA rede.
  ChatGPT site/app não tem fonte (não imitar navegador). Usuário-alvo extra: amigo do autor que só usa ChatGPT.
- `tokanner/ui/qt/` - **interface nova (PySide6)**: `panel.py` (cartão frameless com anéis animados,
  modo compacto), `app.py` (bandeja com ícone dinâmico, notificações, thread de leitura -> Signal),
  `details.py` (abas com cartões, gráficos QPainter, tabelas), `settings.py`, `widgets.py`, `theme.py` (paleta + QSS).
- `tokanner/ui/tk/` - interface antiga em tkinter, só como reserva se PySide6 faltar.
- Log: `core/log.py` -> `%APPDATA%\Tokanner\tokanner.log` (1 MB x 3, `log.setup()` no `cli.main`,
  captura exceções não tratadas e de threads; avisos do Qt via `qInstallMessageHandler`). Use `log.get(__name__)`,
  nunca `print` (pythonw não tem console). NUNCA logar token, resposta crua do servidor ou texto de mensagens.
  A API só registra mudanças de estado (erro novo / voltou), não cada falha repetida.
- `tokanner/core/` - `config.py`, `paths.py` (inclui `resource()` e `launcher_path()`; NUNCA calcular caminho
  com `dirname(dirname(__file__))` nos módulos), `fmt.py`, `timeutil.py` (`start_of_today`).
- `tokanner/resources/` - ícones. `scripts/` - .bat/.ps1 do Windows. `tools/` - ferramentas de dev.
- `cli.py`: `python -m tokanner` (painel), `report [--json] [--watch N]`, `config`, `diagnostico`.
  `Tokanner.pyw` chama `cli.gui_main()`. Dependências e comandos no `pyproject.toml` (não há requirements.txt).
- `.exe`: `scripts\gerar_exe.bat` (venv em `.venv\`, receita `Tokanner.spec`: onefile, sem console,
  sem tkinter, sem UPX) -> `dist\Tokanner.exe` (~40 MB). Rodando como exe, `core.paths.is_frozen()` é True
  e `launch_command()` devolve o próprio exe (autostart). Onefile = 2 processos (lançador + programa), normal.
- CI (`.github/workflows/`): `testes.yml` em todo push/PR, Windows, Python 3.9 e 3.13 sem PySide6 + 3.15 com
  PySide6 (testes das interfaces são pulados sem a lib). `release.yml` em tag `v*`: confere tag == `__version__`
  (`tools/notas_da_versao.py --conferir`), testa, gera o .exe e cria a Release com as notas do CHANGELOG.
  Testes não podem depender de qual Python roda (ex.: Python da Store muda mensagens; use mock de sys.executable).
- Nova versão: subir `tokanner/__init__.py` (`__version__`, o User-Agent usa ele), escrever no
  `CHANGELOG.md` (teste exige a seção) e, se a interface mudou, `python tools/gerar_prints.py` (refaz `docs/*.png` com dados de demo).
- Testes: `python -m unittest discover -s tests -v` (61 testes; `test_api.py` usa servidor HTTP falso local).
- Renomeado de TokenController para Tokanner na 1.3.0. `core/paths.py` migra `%APPDATA%\TokenController` na 1ª
  abertura, `core/autostart.py` troca o "abrir com o Windows", `ui/qt/app.py` fecha cópias antigas
  (`LEGACY_INSTANCE_KEY`). Os nomes antigos que sobram no código são dessa migração: não apagar.
- Log de visibilidade: `Panel.visibility_reason` + show/hide/changeEvent registram por que o painel sumiu.

## Decisões já tomadas (não reverter sem perguntar)
- User-Agent honesto (`Tokanner/...`), NÃO se passar pelo Claude Code. Configurável em `api_user_agent`.
- A única rede do programa é api.anthropic.com. Dependências externas são OK (PySide6). Fontes que exijam
  rede nova (API da OpenAI, OpenRouter...) = perguntar ao autor antes. O Codex é só leitura local.
- `data_source`: auto (servidor com reserva local) | api | local.
- Atalho com ícone: `scripts/criar_atalho.bat` -> `scripts/criar_atalho.ps1` (prefere pythonw do python.org).

## Estado atual / próximos passos
1. Interface Qt já roda e foi revisada (30/11/2026). Painel redimensionável: arrastar bordas/cantos ou Ctrl+roda
   muda a escala proporcional (`Config.scale`, 0.75-2.0; menu "Tamanho"). Largura nunca fica menor que o texto.
   ARMADILHA: não pôr `font-size`/`font-family` no seletor `*` do QSS - anula todo `setFont()`. A fonte padrão vai em
   `qapp.setFont`; no painel os `SLabel` definem a fonte via QSS próprio. Prévia sem abrir janela: plataforma
   padrão do Windows + `widget.grab()` (com `QT_QPA_PLATFORM=offscreen` as fontes viram quadrados). Cuidado: cada
   prévia com `UsageService` real consulta o servidor e pode tomar 429.
2. Objetivo do autor: interface **bonita e agradável**, "o máximo possível". Tema escuro, destaque laranja #d97757.
3. Projeto reorganizado em pacotes (30/11/2026). Sem repositório remoto configurado.
   "App fecha do nada" (30/11/2026) era o painel ATRÁS da barra de tarefas (salvo em y=1014, sobre ela; a barra
   também é topmost e passa na frente ao ganhar foco) + várias cópias abertas. Correção: `Panel.keep_on_screen()`
   (encaixa na `availableGeometry` ao soltar/redimensionar/abrir/mudar monitor) e instância única via
   `QLocalServer` (`INSTANCE_KEY` em `ui/qt/app.py`). Pedido do autor: a cópia NOVA sempre substitui as antigas
   (`_close_running_instances`: a antiga responde o PID, salva e sai; se travar ~3 s, `taskkill /F`).
   Servidor aceita ~1 consulta/2 min por login: com várias cópias, a perdedora entrava em backoff de 429 até 15 min
   ("atualizado há 19 min"). `ApiUsageClient._adopt_shared()` agora reaproveita a leitura de outro processo via
   `last_usage.json`. Previsão de 100%: `Gauge.full_at`/`eta_in_ms(now)` (conta a partir de agora; a UI mostra
   apagada com a idade se a leitura tem > 10 min, `STALE_FORECAST_S`).
4. Ideias: estimativa de custo em US$ por modelo, exportar CSV, empacotar .exe com PyInstaller.
