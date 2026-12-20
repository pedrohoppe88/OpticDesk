# OptiDesk

O OptiDesk é uma ferramenta desktop para técnicos N1/N2 reunirem diagnósticos, executarem rotinas nativas do Windows e registrarem o que ocorreu.
Ele busca reduzir execuções improvisadas e difíceis de auditar; não promete ganhos automáticos de desempenho nem usa “otimizações mágicas”.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![CustomTkinter](https://img.shields.io/badge/UI-CustomTkinter-1F6AA5)](https://github.com/TomSchimansky/CustomTkinter)
[![PowerShell](https://img.shields.io/badge/Comandos-PowerShell-5391FE?logo=powershell&logoColor=white)](https://learn.microsoft.com/powershell/)
[![pytest](https://img.shields.io/badge/Testes-pytest-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)

## Para técnicos de suporte

### Recursos disponíveis

- **Diagnóstico somente leitura:** discos físicos, atividade/fila de disco reportada pelos contadores do Windows, RAM, processos com maior uso de RAM e CPU acumulada, uptime, estado de TRIM, GUID do plano de energia, gerenciamento automático do pagefile, itens de inicialização e presença de bateria. A análise do Component Store via DISM é separada e sob demanda.
- **Perfis Corporativo, PC Modesto e Gamer:** filtram as tarefas exibidas. Não aplicam um conjunto automaticamente. As tarefas sem perfil associado aparecem em todos os perfis.
- **Simulação (`Dry-Run`):** registra os comandos sem executá-los. A coleta de baseline continua sendo uma operação de diagnóstico real e somente leitura.
- **Backups antes da execução real:** tenta criar um Ponto de Restauração, exporta duas chaves HKCU para `.reg` e salva em JSON os estados reais das propriedades de Registro das tarefas selecionadas e o GUID do plano de energia anterior. Se a leitura do Registro falhar, a execução é interrompida antes das alterações, em vez de tratar o estado como inexistente.
- **Medição e relatório:** em uma execução real, grava `baseline.json`, `after_immediate.json`, `report.json` e `report.html`. A medição imediata fica como pendente, não como ganho confirmado; após reiniciar e aguardar a inicialização estabilizar, **Validar pós-reinício** coleta `after_reboot.json` e atualiza o relatório.
- **Logs:** mantém um log diário do aplicativo e um arquivo `execution_<sessão>.log` por execução. Na aba **Logs**, é possível consultar arquivos anteriores. **Limpar tela** não apaga os arquivos.
- **Tarefas disponíveis:** DISM, SFC, otimização da unidade do sistema com `defrag $env:SystemDrive /O`, limpeza de cache DNS e temporários, ajustes de interface, Modo de Jogo, Game DVR/capturas, apps em segundo plano, Inicialização Rápida e plano de energia. A limpeza de componentes antigos do Windows Update (WinSxS) é opcional, exige seleção explícita como as demais tarefas e é irreversível. As caixas iniciam desmarcadas. A limpeza de temporários registra bytes antes/depois, bytes liberados e falhas parciais no log.

### O que o OptiDesk não faz

O projeto não implementa limpadores de RAM ou de Registro, não usa `-EncodedCommand` nem ofuscação e não desativa Defender, VBS/Integridade da Memória ou pagefile. Também não usa `DISM /ResetBase`, `compact.exe` nem hacks de `bcdedit`/HPET. Essas ações são arriscadas, difíceis de auditar ou podem comprometer segurança, estabilidade e reversibilidade.

O aplicativo não garante aumento de FPS, redução de tempo de boot ou qualquer ganho específico. O resultado depende do hardware, da carga de trabalho e do problema que se pretende resolver.

### Fluxo recomendado

1. Abra **Diagnóstico** e colete o estado atual.
2. Em **Otimização**, escolha um perfil e revise as tarefas apresentadas e seus avisos.
3. Ative **Modo Dry-Run** e confira os comandos na aba **Logs**.
4. Desative o Dry-Run somente depois de revisar a seleção. Execute como Administrador para tarefas `SISTEMA`/`HKLM`; o executável solicita UAC ao abrir, ou pode ser iniciado pelo menu de contexto **Executar como administrador**.
5. Revise o log da execução, os arquivos em `backups/` e o relatório em `sessions/<sessão>/`.
6. Após reiniciar, aguarde a inicialização estabilizar e use **Validar pós-reinício** na aba **Logs**. A sessão só é validada se o evento de boot do Windows for diferente do registrado no baseline.
7. Se precisar reverter, confira o JSON em `backups/` antes de usar a API de restauração do core; não há botão de restauração na interface.

**Limitações do fluxo atual:** a validação pós-reinício é manual e compara métricas que podem variar conforme a carga de trabalho; o uso acumulado de CPU por processo não é uma medida instantânea. O app não mede FPS, GPU ou temperatura e não identifica sozinho a causa de travamentos. A restauração por backup existe no core, mas ainda não há botão/fluxo guiado na interface. O Ponto de Restauração é apenas tentado e pode não estar disponível; confira o log.

Para inspecionar um log salvo, abra a aba **Logs**, selecione o arquivo no histórico e clique em **Exibir selecionado**. Use **Execução atual** para voltar ao log ao vivo. Os logs persistidos ficam em `logs/`; backups em `backups/`; sessões e relatórios em `sessions/`.

## Para recrutadores e tech leads

### Destaques técnicos

| Tema | Implementação atual |
|---|---|
| Arquitetura | Separação entre `src/ui/`, `src/core/` e `src/utils/`; a UI não contém scripts de tarefa embutidos fora do catálogo do core. |
| Concorrência | Operações longas são iniciadas em `threading.Thread`; `PowerShellRunner` usa `subprocess.Popen` e a UI recebe mensagens por `queue.Queue`, evitando bloquear o loop gráfico. |
| Execução PowerShell | Scripts em texto claro, com prefixo de encoding e progresso silencioso; saída mesclada de stdout/stderr lida em bytes. |
| Encoding | Decodificação tenta UTF-8 estrito, fallback CP850 e preserva o tratamento de UTF-16LE usado por saídas como SFC. |
| Windows/PT-BR | Listagens PowerShell são normalizadas para JSON; tempo de boot é extraído do XML do evento Diagnostics-Performance 100, não do texto traduzido do evento. |
| Privilégios e HKCU | O executável é construído com manifesto UAC; em desenvolvimento, `admin.py` pode solicitar elevação. A UI bloqueia tarefas `SISTEMA`/`HKLM` sem elevação e pula tarefas HKCU se o usuário do processo diferir do usuário interativo detectado via `explorer.exe`. |
| Métricas | `reporter.py` classifica `improved`, `stable` e `regressed` com margens absolutas e percentuais por métrica. |
| Testes | Testes `pytest` cobrem runner, backup, catálogo, encoding, diagnósticos, logs e classificação/relatórios. |

### Estrutura versionada

Árvore dos arquivos de código e documentação. `build/`, `dist/`, `logs/`, `backups/` e `sessions/` são diretórios de trabalho locais e são ignorados pelo Git. Executáveis `*.exe` também não devem ser versionados.

```text
OptiDesk/
├── .github/
│   └── copilot-instructions.md
├── .gitignore
├── README.md
├── assets/
│   └── .gitkeep
├── build.ps1
├── docs/
│   ├── ARQUITETURA.md
│   ├── SEGURANCA_E_LIMITACOES.md
│   └── arquitetura_app_otimizacao_ti.md
├── requirements.txt
├── src/
│   ├── __init__.py
│   ├── main.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── backup.py
│   │   ├── benchmark.py
│   │   ├── diagnostics.py
│   │   ├── logger.py
│   │   ├── reporter.py
│   │   ├── runner.py
│   │   └── tasks.py
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── app.py
│   │   └── frames/
│   │       └── __init__.py
│   └── utils/
│       ├── __init__.py
│       ├── admin.py
│       └── paths.py
└── tests/
    ├── __init__.py
    ├── test_diagnostics.py
    ├── test_logger.py
    ├── test_reporter.py
    ├── test_runner_backup.py
    └── test_tasks.py
```

### Desenvolvimento e build

Requisitos: Windows 10/11 e Python 3.11 ou superior. A suíte local é executada neste projeto com:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src\main.py
python -m pytest -q
```

Para gerar o executável:

```powershell
.\build.ps1
```

O script usa PyInstaller `--onefile --windowed --uac-admin` e gera `OptiDesk.exe` na raiz. Se o arquivo estiver aberto, feche o aplicativo antes de recompilar. O ícone `assets/icon.ico` não está presente no repositório; nesse caso, o build prossegue sem ícone customizado.

### Publicação no GitHub e LinkedIn

Antes de enviar o projeto para um repositório público:

- confirme que `logs/`, `backups/`, `sessions/`, `build/`, `dist/` e arquivos `*.exe` não estão versionados;
- não publique logs de execução, backups `.reg`, estados JSON, relatórios HTML ou capturas que mostrem nome de usuário e caminhos locais;
- valide o conteúdo dos exemplos e capturas antes de compartilhar;
- apresente resultados de testes como evidência técnica, sem afirmar ganho automático de FPS, velocidade de inicialização ou desempenho.

### Dados gerados em execução

Uma execução real cria baseline, captura temporária de estado, logs e relatórios. Arquivos em `logs/`, `backups/` e `sessions/` podem conter nomes de processos, comandos, propriedades do Registro e caminhos locais do Windows. O projeto prefere `sys._MEIPASS` para recursos empacotados e diretórios graváveis definidos por `src/utils/paths.py`, usando `%LOCALAPPDATA%\OptiDesk` como fallback.

### Roadmap

**Disponível no código**

- [x] Diagnóstico somente leitura e interface CustomTkinter.
- [x] Catálogo de tarefas e filtro por perfil.
- [x] Dry-Run, logs diários e histórico de logs por execução.
- [x] Tentativa de Ponto de Restauração, exportação `.reg` das chaves configuradas e captura das propriedades HKCU modificadas pela tarefa selecionada em JSON.
- [x] Snapshots baseline e pós-execução imediata; relatório com resultados por tarefa e medições imediatas marcadas como pendentes.
- [x] Validação manual após reinício, com `after_reboot.json` e atualização do relatório da sessão.
- [x] Diagnóstico de atividade/fila de disco por contadores numéricos do Windows.
- [x] Resumo da execução que diferencia tarefas concluídas, parciais, ignoradas e falhas.
- [x] Testes automatizados dos componentes descritos acima.

**Em desenvolvimento**

- [ ] Fluxo de restauração guiada na interface, usando o estado original capturado.
- [ ] Integração do catálogo com os comandos de verificação/reversão e captura genérica de serviços/plano de energia.
- [ ] Desenvolver uma tarefa gamer real, segura e mensurável; o catálogo atual não oferece otimização específica de jogos.
- [ ] Diagnósticos adicionais de CPU, GPU e temperatura, respeitando a disponibilidade variável de sensores e drivers.
- [ ] Validar o pacote em versões suportadas do Windows e Python além do ambiente local.

## Documentação

- [Arquitetura atual](docs/ARQUITETURA.md)
- [Segurança e limitações](docs/SEGURANCA_E_LIMITACOES.md)
- [Blueprint técnico anterior](docs/arquitetura_app_otimizacao_ti.md)
