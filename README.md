# OptiDesk (TI-Optimizer)

Aplicativo desktop portável para Windows 10/11 voltado a técnicos de suporte de TI (N1/N2), projetado para padronizar, acelerar e comprovar com métricas reais rotinas seguras de diagnóstico, manutenção e otimização.

## Proposta e Objetivos

Muitas ferramentas de "otimização" de Windows aplicam scripts opacos, fazem alterações irreversíveis ou usam técnicas perigosas (limpadores de RAM, remoção de componentes essenciais, desativação de segurança). O **OptiDesk** resolve isso com cinco pilares:

1. **Zero otimizações mágicas:** apenas rotinas nativas, documentadas e seguras do Windows (`DISM`, `sfc`, `defrag /O`, `powercfg`, ajustes documentados de registro/serviços).
2. **Auditável:** toda execução gera log com timestamp, saída em tempo real e código de retorno em `logs/`.
3. **Reversível com estado real:** antes de alterar registro, serviços ou plano de energia, o app lê e salva os valores originais daquela máquina em `backups/state_backup_<sessao>.json` (além de exportar chaves `HKCU` em `.reg`).
4. **Mensurável (Antes e Depois):** cada sessão persiste snapshots (`baseline.json`, `after_immediate.json` e `after_reboot.json`), valida tempo real de boot via XML do `Event ID 100` e classifica variações usando margens de ruído (deadzones) em um `report.html` autocontido.
5. **Compatível com Antivírus/EDR e Dry-Run:** sem `-EncodedCommand`, sem ofuscação e sem download remoto. O modo **Simulação (Dry-Run)** permite pré-visualizar todos os comandos antes de aplicá-los.

## Estrutura do Projeto

```text
OptiDesk/
├── .github/
│   └── copilot-instructions.md       # Regras de arquitetura e segurança para IA
├── docs/
│   └── arquitetura_app_otimizacao_ti.md  # Blueprint técnico completo (v2)
├── src/
│   ├── main.py                       # Ponto de entrada (UAC + inicialização da UI)
│   ├── core/                         # Motor PowerShell, backup, diagnóstico, benchmark e relatórios
│   ├── ui/                           # Interface CustomTkinter desacoplada do PowerShell
│   │   └── frames/
│   └── utils/                        # Verificação UAC/HKCU e resolução de caminhos
├── tests/                            # Testes unitários (pytest)
├── assets/                           # Ícone e recursos empacotados
└── requirements.txt
```

## Requisitos e Execução (Desenvolvimento)

- Windows 10 ou 11
- Python 3.11+

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

## Executar pelo executável

Na raiz do projeto, execute `OptiDesk-historico.exe` com duplo clique.

O aplicativo solicitará elevação UAC antes de iniciar. Tarefas `SISTEMA` e `HKLM`
necessitam dessa elevação; o modo Dry-Run pode ser usado sem alterações reais.

Na aba **Logs**, cada execução fica salva em `logs/execution_<sessao>.log`.
O histórico permite carregar execuções anteriores; **Limpar tela** afeta somente
a visualização e não apaga os arquivos de log.

Para gerar novamente o executável:

```powershell
.\build.ps1
```

## Roadmap de Implementação

- [x] Documentação, proposta e regras do projeto
- [x] Estrutura inicial de pastas, `paths.py`, `admin.py` e `logger.py`
- [x] Motor de execução (`runner.py`) e backup real (`backup.py`)
- [x] Diagnóstico somente leitura (`diagnostics.py`)
- [x] Catálogo de tarefas (`tasks.py`)
- [x] Benchmark Antes/Depois e gerador de relatórios (`benchmark.py`, `reporter.py`, `tests/test_reporter.py`)
- [x] Interface CustomTkinter (`src/ui/`) e script de build (`build.ps1`)
