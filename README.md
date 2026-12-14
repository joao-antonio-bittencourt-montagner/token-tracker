# Tokanner

[![testes](https://github.com/joao-antonio-bittencourt-montagner/token-tracker/actions/workflows/testes.yml/badge.svg)](https://github.com/joao-antonio-bittencourt-montagner/token-tracker/actions/workflows/testes.yml)

Painel pequeno, sempre no topo, que mostra **quanto do seu limite do Claude você já usou**
(sessão de 5h e semana) e **quantos tokens o Claude Code está gastando**. Também mostra o
**Codex do ChatGPT** (limites do plano e tokens), para quem usa um, o outro ou os dois. Código aberto (MIT).

<p>
  <img src="docs/painel.png" alt="Painel completo" width="340">
  &nbsp;
  <img src="docs/painel-so-codex.png" alt="Painel só com o Codex" width="340">
</p>
<p>
  <img src="docs/painel-compacto.png" alt="Painel compacto" width="420">
</p>

<sub>Prints com dados de demonstração (gerados por <code>tools/gerar_prints.py</code>).
Novidades de cada versão em <a href="CHANGELOG.md">CHANGELOG.md</a>.</sub>

## Por que confiar

- **Uma única conexão de rede, só para a Anthropic.** No modo servidor (padrão) o programa consulta
  `https://api.anthropic.com/api/oauth/usage` a cada ~2 min. Nada vai para mais ninguém.
  Todo o código de rede está em `tokanner/sources/api.py`.
- **Não pede login nem senha.** Usa o login que o **Claude Code** já tem na sua máquina
  (`~/.claude/.credentials.json`). O token é só lido: nunca é copiado, salvo, exibido ou renovado
  pelo programa. Quando vence, basta abrir o Claude Code, que ele mesmo renova.
- **User-Agent honesto** (`Tokanner/...`): o programa não finge ser o Claude Code.
- **Uma dependência só:** PySide6 (a interface). A rede usa a biblioteca padrão do Python.
- **Não lê o conteúdo das conversas.** Dos logs do Claude Code ele extrai apenas horário,
  modelo, projeto e contadores de tokens (`sources/code_logs.py`, função `parse_line`; no Codex,
  `sources/codex_logs.py`, que só olha as linhas de contagem e o modelo/pasta da sessão).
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
| Codex (ChatGPT): % da sessão 5h e semana (30 dias no plano grátis), plano, tokens | `~/.codex/sessions/**/*.jsonl` (ou `$CODEX_HOME`), gravado pelo próprio Codex | exato na última resposta do Codex; só muda quando o Codex é usado. O ChatGPT do site/app não grava nada local e não aparece |

### Usa só o ChatGPT/Codex?

Funciona do mesmo jeito. O painel mostra **uma IA por vez**: na primeira abertura, a que estiver
instalada. Para trocar, use o botão **⇄** do painel (ou botão direito → **IA exibida**). Em
**⇄ → Mostrar juntas** dá para marcar várias: cada uma vira uma linha, com o nome na frente.
Também em ⚙ → **IAs no painel** (ou `"ais": ["claude", "codex"]` no config.json).
Sem o Claude exibido, **o programa não faz nenhuma conexão de rede**: o Codex é lido direto dos
arquivos que ele mesmo grava.

## Instalar (Windows, sem Python)

1. Baixe o `Tokanner.exe` na página de **Releases** do repositório.
2. Coloque numa pasta sua (ex.: `C:\Programas\Tokanner\`) e dê duplo clique.
3. Na primeira vez o Windows pode mostrar **"O Windows protegeu o computador"**: o executável não é
   assinado digitalmente (assinatura custa caro para projeto pessoal). Clique em **Mais informações →
   Executar assim mesmo**. Se preferir, gere o seu a partir do código (abaixo).
4. Para abrir junto com o Windows: ⚙ → **Abrir junto com o Windows**.

Para gerar o `.exe` a partir do código: `scripts\gerar_exe.bat` (cria um ambiente isolado em `.venv\`
e grava `dist\Tokanner.exe`; a receita está em `Tokanner.spec`).

## Rodar a partir do código

Requisito: **Python 3.9+** do [python.org](https://www.python.org/downloads/) (já vem com tkinter).
Dependências (PySide6) estão no `pyproject.toml`: rode `scripts\instalar_dependencias.bat`
(ou `python -m pip install -e .`).

```bash
python -m tokanner                 # abre o painel
python -m tokanner report          # relatório no terminal
python -m tokanner report --json   # mesmo relatório em JSON
python -m tokanner report --watch 30
python -m tokanner config          # mostra onde fica o config.json
python -m tokanner diagnostico     # onde procurou cada coisa + testa o servidor
```

Depois do `pip install -e .` também dá para digitar só `tokanner report`.

No Windows (scripts na pasta `scripts\`):
- rode **`criar_atalho.bat`** uma vez: cria o atalho **Tokanner** (com ícone próprio) na
  área de trabalho e no menu Iniciar (dá para fixar na barra de tarefas pelo menu Iniciar);
- rode `iniciar_com_windows.bat` se quiser que ele abra junto com o PC;
- `diagnostico.bat` mostra onde o programa procurou os arquivos;
- algo estranho? O log fica em `%APPDATA%\Tokanner\tokanner.log` (ou bandeja → **Abrir log**).
  Registra início/fim, erros, falhas do servidor e cópias substituídas; nunca o token nem suas mensagens;
- ou dê duplo clique em `Tokanner.pyw` na raiz (abre sem janela de console).

O ícone fica em `tokanner/resources/icone.ico` e é gerado por `tools/gerar_icone.py`
(desenhado com o próprio PySide6, um desenho para cada tamanho; `--comparar` mostra as opções de estilo).

### Usando o painel

- **Anéis:** % usado da sessão (5h) e da semana, com o horário do reset embaixo. A cor muda ao passar
  do nível de aviso (padrão 70%) e do crítico (90%).
- **Ponto branco no anel da semana:** onde você "deveria" estar se gastasse por igual na semana.
  "11 pts abaixo do ritmo" = 11 pontos percentuais abaixo disso.
- **Aviso laranja** ("Nesse ritmo a sessão chega a 100% em ~1h 23min"): aparece quando, no consumo
  da última hora, o limite acaba **antes** do reset. A contagem anda com o relógio; se o servidor
  ficar mais de 10 min sem responder, o aviso fica apagado e mostra a idade dos dados.
- **Botões:** ⟳ atualizar · gráfico = **detalhes** (visão geral, histórico do plano, tokens do
  Claude Code por dia/modelo/projeto, fontes de dados) · ⚙ configurações · — modo compacto (no compacto, ▭ volta ao completo) ·
  × esconder (continua na bandeja; clique no ícone da bandeja para reabrir).
- **Mover e redimensionar:** arraste o painel; arraste as bordas ou use **Ctrl + roda do mouse**
  para mudar o tamanho (ou botão direito → Tamanho). Ao soltar, ele se encaixa na área útil da tela,
  sem ficar atrás da barra de tarefas. Posição, tamanho e modo são salvos.
- **Botão direito:** atualizar, detalhes, configurações, modo compacto/completo, tamanho, esconder, sair.
- **Bandeja:** o ícone mostra o % da sessão. Notificações ao passar do aviso/crítico e quando a
  janela renova.
- **Uma cópia só:** abrir o programa de novo fecha a cópia que estava aberta e abre uma nova.

## Abrir no IntelliJ IDEA

1. Instale o plugin **Python** (Settings → Plugins → "Python"). No PyCharm já vem pronto.
2. **File → Open** e escolha a pasta `Tokanner`.
3. **File → Project Structure → SDK**: escolha seu Python 3.
4. Já existem duas configurações prontas em `.run/`: **Tokanner (painel)** e
   **Tokanner (relatório no terminal)**. É só escolher e clicar em Run.

Testes: `python -m unittest discover -s tests -v` (ou botão direito na pasta `tests` → Run).

## Estrutura

```
Tokanner/
├── pyproject.toml          nome, versão, dependências e comandos (equivale ao package.json)
├── Tokanner.spec    receita do PyInstaller para gerar o .exe
├── Tokanner.pyw     clique duplo abre o painel
├── scripts/                .bat/.ps1 do Windows (gerar .exe, atalho, iniciar com Windows, dependências, diagnóstico)
├── tools/                  ferramentas de desenvolvimento (gerar_icone.py, gerar_prints.py)
├── docs/                   imagens do README
├── tests/                  testes (unittest)
└── tokanner/        o pacote
    ├── __main__.py         permite "python -m tokanner"
    ├── cli.py              comandos: gui, report, config, diagnostico
    ├── service.py          junta as fontes num "snapshot" (não depende de interface)
    ├── report.py           relatório texto/JSON
    ├── core/               base, sem interface e sem rede
    │   ├── config.py       config.json (com valores padrão)
    │   ├── paths.py        caminhos por sistema operacional + recursos do pacote
    │   ├── fmt.py          formatação pt-BR
    │   ├── log.py          log em arquivo (%APPDATA%\Tokanner\tokanner.log)
    │   └── timeutil.py     datas (início do dia etc.)
    ├── sources/            de onde vêm os dados
    │   ├── api.py          servidor da Anthropic (exato, fonte principal; única rede do programa)
    │   ├── desktop.py      histórico do Claude Desktop (estimado, reserva) + reset, consumo/h, ritmo
    │   ├── code_logs.py    logs do Claude Code (leitura incremental + agregações)
    │   └── codex_logs.py   sessões do Codex (ChatGPT): limites do plano + tokens
    ├── resources/          ícones usados em tempo de execução
    └── ui/
        ├── qt/             interface principal (PySide6): panel, app, details, settings, widgets, theme
        └── tk/             interface reserva (tkinter), usada se o PySide6 não estiver instalado
```

Regra de dependência: `core` não importa nada do projeto → `sources` usa só `core` →
`service` junta `sources` → `ui` e `cli` usam `service`. Nada abaixo importa algo de cima.

## Ideias para evoluir

- Estimativa de custo em US$ por modelo (adicionar uma tabela de preços editável no `config.json`).
- Exportar o histórico para CSV.

## Licença

MIT - veja `LICENSE`. Projeto não oficial, sem vínculo com a Anthropic.


## FUTURAS ADIÇÕES
1. Esconder o painel quando houver um app em tela cheia (vídeo, jogo, apresentação). Hoje ele fica "sempre no topo" por cima de tudo.
2. Atalho global de teclado (ex.: Ctrl+Alt+T) para mostrar ou esconder o painel sem procurar o ícone da bandeja.
3. Custo estimado em US$ por modelo na janela de detalhes. Os tokens por modelo já estão lidos, falta a tabela de preços (editável no config).
4. Remover a interface tkinter: com o .exe, o PySide6 vai sempre junto. São ~860 linhas a menos de código duplicado.
5. Tema claro, ou seguir o tema do Windows. O tema já está centralizado em theme.py, então a mudança fica bem contida.
6. Exportar CSV do histórico de uso e dos tokens.
7. README em inglês (ou bilíngue).
8. Adicionar mais modelos de IA na cotação de TOKEN.

[//]: # (8. Aviso de nova versão, consultando as Releases do GitHub. Isso contraria uma decisão sua: "a única rede é api.anthropic.com". Só faria sentido como opção desligada por padrão, se você quiser.)