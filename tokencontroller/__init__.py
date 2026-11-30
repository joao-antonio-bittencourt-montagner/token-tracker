"""TokenController - monitor local e auditável do seu uso do Claude.

Fontes de dados (todas LOCAIS, somente leitura):
  * Claude Desktop: plan-usage-history.json  -> % da janela de 5h e % semanal do plano
  * Claude Code:    ~/.claude/projects/**/*.jsonl -> tokens reais de cada resposta

Nenhum dado sai da sua máquina. Não há login, token, cookie ou chamada de rede.
"""

__version__ = "1.0.0"
APP_NAME = "TokenController"
