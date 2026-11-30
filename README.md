# TokenController

Painel pequeno, sempre no topo, que mostra **quanto do seu limite do Claude você já usou**
e **quantos tokens o Claude Code está gastando**. Código aberto (MIT), sem dependências.

```
┌──────────────────────────────────────┐
│ ● TokenController          ⟳ ≡ ⚙ ×  │
│ SESSÃO (janela de 5h)           65%  │
│ █████████████░░░░░░░                 │
│ reseta em 1h 59min (seg 12:11)       │
│ SEMANAL                         39%  │
│ ███████▌│░░░░░░░░░░░                 │
│ reseta em 4d 2h (sex 09:40) · ritmo +6 pts │
│ ──────────────────────────────────── │
│ Claude Code  5h: 87,7 mil · hoje: 175 mil │
│ saída hoje 3,3 mil · 4 respostas     │
│ plano há 2 min · lido há 4s          │
└──────────────────────────────────────┘
```

## Por que confiar

- **Nenhuma chamada de rede.** O programa não faz login, não pede token, não lê cookies,
  não fala com nenhum servidor. Procure por `urllib`, `http`, `socket` ou `requests` no código: não há.
- **Nenhuma dependência.** Só a biblioteca padrão do Python (tkinter para a janela).
- **Somente leitura.** Ele só lê arquivos que o próprio Claude já grava na sua máquina.
  A única coisa que ele escreve é o próprio `config.json`.
- **Não lê o conteúdo das conversas.** Dos logs do Claude Code ele extrai apenas horário,
  modelo, projeto e os contadores de tokens (`tokencontroller/code_logs.py`, função `parse_line`).

> Diferença para o ClaudeUsageMonitor: o modo "login claude.ai" daquele app usa o `client_id`
> do Claude Code e imita o User-Agent dele para chamar um endpoint não documentado. Aqui isso
> foi deixado de fora de propósito.

## De onde vêm os números

| O quê | Arquivo | Quem grava | Observações |
|---|---|---|---|
| % da sessão (5h) e % semanal | `%APPDATA%\Claude\plan-usage-history.json` (Windows) · `~/Library/Application Support/Claude/…` (macOS) | Claude Desktop | Só é atualizado com o Desktop **aberto**. O horário de reset é **estimado** (≈) pelo histórico. |
| Tokens reais por resposta | `~/.claude/projects/**/*.jsonl` (ou `CLAUDE_CONFIG_DIR`) | Claude Code | Cobre só o Claude Code **desta máquina**. Chats no claude.ai não têm log local. |

Os percentuais do plano são a medida oficial do limite. Os tokens do Claude Code servem para
entender **o que** está consumindo (modelo, projeto, dia).

## Rodar

Requisito: **Python 3.9+** do [python.org](https://www.python.org/downloads/) (já vem com tkinter).

```bash
python main.py                 # abre o painel
python main.py report          # relatório no terminal
python main.py report --json   # mesmo relatório em JSON
python main.py report --watch 30
python main.py config          # mostra onde fica o config.json
```

No Windows, dê **duplo clique em `TokenController.pyw`** para abrir sem janela de console,
e rode `iniciar_com_windows.bat` uma vez se quiser que ele abra junto com o PC.

### Usando o painel

- Arraste para mover (a posição é salva).
- **Clique duplo** ou **≡**: janela de detalhes com gráfico do histórico (6h / 24h / 7d / 30d),
  tokens por dia, por modelo e por projeto.
- **Botão direito**: menu (atualizar, detalhes, configurações, sempre no topo, sair).
- **⚙**: limites de aviso (padrão 70% e 90%), opacidade, intervalo, pastas alternativas.
- O traço branco na barra semanal é onde você "deveria" estar se gastasse por igual na semana.
  "ritmo +6 pts" = 6 pontos acima disso.
- Alertas aparecem no canto da tela ao cruzar o aviso/crítico e quando a janela zera.

## Abrir no IntelliJ IDEA

1. Instale o plugin **Python** (Settings → Plugins → "Python"). No PyCharm já vem pronto.
2. **File → Open** e escolha a pasta `TokenController`.
3. **File → Project Structure → SDK**: escolha seu Python 3.
4. Já existem duas configurações prontas em `.run/`: **TokenController (painel)** e
   **TokenController (relatório no terminal)**. É só escolher e clicar em Run.

Testes: `python -m unittest discover -s tests -v` (ou botão direito na pasta `tests` → Run).

## Estrutura

```
tokencontroller/
  plan_usage.py   leitura do arquivo do Claude Desktop + cálculo de reset, consumo/h, ritmo
  code_logs.py    leitura incremental dos logs do Claude Code + agregações
  service.py      junta as duas fontes num "snapshot"
  report.py       relatório texto/JSON
  config.py       config.json (com valores padrão)
  paths.py        caminhos por sistema operacional
  fmt.py          formatação pt-BR
  gui/
    app.py        painel principal (thread de leitura + Tk)
    details.py    janela de gráficos (Canvas puro, sem matplotlib)
    settings.py   janela de configurações
    alerts.py     avisos no canto da tela
    theme.py      cores e fontes
tests/test_core.py
```

## Ideias para evoluir

- Estimativa de custo em US$ por modelo (adicionar uma tabela de preços editável no `config.json`).
- Ícone na bandeja do sistema (exigiria `pystray`, uma dependência externa).
- Exportar o histórico para CSV.

## Licença

MIT - veja `LICENSE`. Projeto não oficial, sem vínculo com a Anthropic.
