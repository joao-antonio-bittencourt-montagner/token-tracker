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

- **Uma única conexão de rede, só para a Anthropic.** No modo servidor (padrão) o programa consulta
  `https://api.anthropic.com/api/oauth/usage` a cada ~2 min. Nada vai para mais ninguém.
  Todo o código de rede está em `tokencontroller/sources/api.py`.
- **Não pede login nem senha.** Usa o login que o **Claude Code** já tem na sua máquina
  (`~/.claude/.credentials.json`). O token é só lido: nunca é copiado, salvo, exibido ou renovado
  pelo programa. Quando vence, basta abrir o Claude Code, que ele mesmo renova.
- **User-Agent honesto** (`TokenController/...`): o programa não finge ser o Claude Code.
- **Nenhuma dependência.** Só a biblioteca padrão do Python.
- **Não lê o conteúdo das conversas.** Dos logs do Claude Code ele extrai apenas horário,
  modelo, projeto e contadores de tokens (`code_logs.py`, função `parse_line`).
- Quer zero rede? Em ⚙ escolha **"Só local"** (ou `"data_source": "local"` no config.json).

> O endpoint de uso **não é documentado** pela Anthropic. Se ele mudar ou bloquear a consulta,
> o painel avisa (⚠ no rodapé; passe o mouse para ver o motivo) e volta para o modo local.
> Se o bloqueio for por causa do User-Agent, dá para mudar em `"api_user_agent"` no config.json -
> a decisão fica com você.

## De onde vêm os números

| O quê | Fonte | Precisão |
|---|---|---|
| % da sessão (5h) e % semanal, horário de reset, uso por produto | servidor da Anthropic (modo servidor) | **exato**, igual a Configurações > Uso |
| o mesmo, como reserva | `plan-usage-history.json` do Claude Desktop (`%APPDATA%\Claude\` ou, na versão da Store, `%LOCALAPPDATA%\Claude-Data\claude_<id>\`) | estimado (≈), só atualiza quando o Desktop grava |
| Tokens reais por resposta | `~/.claude/projects/**/*.jsonl` do Claude Code | exato, mas só o Claude Code **desta máquina** |

## Rodar

Requisito: **Python 3.9+** do [python.org](https://www.python.org/downloads/) (já vem com tkinter).
Dependências (PySide6) estão no `pyproject.toml`: rode `scripts\instalar_dependencias.bat`
(ou `python -m pip install -e .`).

```bash
python -m tokencontroller                 # abre o painel
python -m tokencontroller report          # relatório no terminal
python -m tokencontroller report --json   # mesmo relatório em JSON
python -m tokencontroller report --watch 30
python -m tokencontroller config          # mostra onde fica o config.json
python -m tokencontroller diagnostico     # onde procurou cada coisa + testa o servidor
```

Depois do `pip install -e .` também dá para digitar só `tokencontroller report`.

No Windows (scripts na pasta `scripts\`):
- rode **`criar_atalho.bat`** uma vez: cria o atalho **TokenController** (com ícone próprio) na
  área de trabalho e no menu Iniciar (dá para fixar na barra de tarefas pelo menu Iniciar);
- rode `iniciar_com_windows.bat` se quiser que ele abra junto com o PC;
- `diagnostico.bat` mostra onde o programa procurou os arquivos;
- algo estranho? O log fica em `%APPDATA%\TokenController\tokencontroller.log` (ou bandeja → **Abrir log**).
  Registra início/fim, erros, falhas do servidor e cópias substituídas; nunca o token nem suas mensagens;
- ou dê duplo clique em `TokenController.pyw` na raiz (abre sem janela de console).

O ícone fica em `tokencontroller/resources/icone.ico` e é gerado por `tools/gerar_icone.py`
(só esse script usa Pillow: `pip install -e .[icone]`).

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
TokenController/
├── pyproject.toml          nome, versão, dependências e comandos (equivale ao package.json)
├── TokenController.pyw     clique duplo abre o painel
├── scripts/                .bat/.ps1 do Windows (atalho, iniciar com Windows, dependências, diagnóstico)
├── tools/                  ferramentas de desenvolvimento (gerar_icone.py)
├── tests/                  testes (unittest)
└── tokencontroller/        o pacote
    ├── __main__.py         permite "python -m tokencontroller"
    ├── cli.py              comandos: gui, report, config, diagnostico
    ├── service.py          junta as fontes num "snapshot" (não depende de interface)
    ├── report.py           relatório texto/JSON
    ├── core/               base, sem interface e sem rede
    │   ├── config.py       config.json (com valores padrão)
    │   ├── paths.py        caminhos por sistema operacional + recursos do pacote
    │   ├── fmt.py          formatação pt-BR
    │   └── timeutil.py     datas (início do dia etc.)
    ├── sources/            de onde vêm os dados
    │   ├── api.py          servidor da Anthropic (exato, fonte principal; única rede do programa)
    │   ├── desktop.py      histórico do Claude Desktop (estimado, reserva) + reset, consumo/h, ritmo
    │   └── code_logs.py    logs do Claude Code (leitura incremental + agregações)
    ├── resources/          ícones usados em tempo de execução
    └── ui/
        ├── qt/             interface principal (PySide6): panel, app, details, settings, widgets, theme
        └── tk/             interface reserva (tkinter), usada se o PySide6 não estiver instalado
```

Regra de dependência: `core` não importa nada do projeto → `sources` usa só `core` →
`service` junta `sources` → `ui` e `cli` usam `service`. Nada abaixo importa algo de cima.

## Ideias para evoluir

- Estimativa de custo em US$ por modelo (adicionar uma tabela de preços editável no `config.json`).
- Ícone na bandeja do sistema (exigiria `pystray`, uma dependência externa).
- Exportar o histórico para CSV.

## Licença

MIT - veja `LICENSE`. Projeto não oficial, sem vínculo com a Anthropic.
