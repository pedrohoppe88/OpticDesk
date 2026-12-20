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

- **Diagnóstico somente leitura:** discos físicos, atividade/fila de disco reportada pelos contadores do Windows, RAM, processos com maior uso de RAM, uptime, estado de TRIM, GUID do plano de energia, gerenciamento automático do pagefile, itens de inicialização e presença de bateria.
- **Perfis Corporativo, PC Modesto e Gamer:** filtram as tarefas exibidas. Não aplicam um conjunto automaticamente. As tarefas sem perfil associado aparecem em todos os perfis.
- **Simulação (`Dry-Run`):** registra os comandos sem executá-los. A coleta de baseline continua sendo uma operação de diagnóstico real e somente leitura.
- **Backups antes da execução real:** tenta criar um Ponto de Restauração, exporta duas chaves HKCU para `.reg` e tenta salvar em JSON os estados das propriedades de Registro selecionadas. A captura cobre somente as tarefas HKCU conhecidas no fluxo atual.
- **Medição e relatório:** em uma execução real, grava `baseline.json`, `after_immediate.json`, `report.json` e `report.html`. A medição imediata fica como pendente, não como ganho confirmado; após reiniciar e aguardar a inicialização estabilizar, **Validar pós-reinício** coleta `after_reboot.json` e atualiza o relatório.
- **Logs:** mantém um log diário do aplicativo e um arquivo `execution_<sessão>.log` por execução. Na aba **Logs**, é possível consultar arquivos anteriores. **Limpar tela** não apaga os arquivos.
- **Tarefas disponíveis:** DISM, SFC, otimização da unidade do sistema com `defrag $env:SystemDrive /O`, limpeza de cache DNS, temporários do usuário, lixeira e alguns ajustes HKCU de interface/sugestões. A limpeza de temporários registra bytes antes/depois, bytes liberados e falhas parciais no log.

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
7. Se precisar reverter, use os recursos apropriados do Windows e os backups somente após verificar o que foi capturado. A restauração guiada pelo OptiDesk ainda está em desenvolvimento.

**Limitações do fluxo atual:** a validação pós-reinício é manual e compara métricas que podem variar conforme a carga de trabalho; não mede FPS, GPU ou temperatura e não identifica sozinha a causa de travamentos. Não há botão de reversão na interface. Uma falha ao ler estado de Registro atualmente pode ser registrada como `existed: false`; por isso, esse campo não deve ser interpretado isoladamente como confirmação de inexistência. O Ponto de Restauração é apenas tentado e pode não estar disponível; não considere que ele foi criado sem conferir o log. Os arquivos `.reg` e JSON são evidência/backup, mas o aplicativo ainda não oferece uma experiência completa de restauração guiada.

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

Árvore dos arquivos do projeto, incluindo os documentos adicionados neste conjunto. `build/`, `logs/`, `backups/` e `sessions/` são diretórios de trabalho gerados localmente e ignorados pelo Git.

```text
OptiDesk/
├── .github/
│   └── copilot-instructions.md
├── .gitignore
├── OptiDesk-atualizado.exe
├── OptiDesk-historico.exe
├── OptiDesk.exe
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

O script usa PyInstaller `--onefile --windowed --uac-admin` e gera `OptiDesk-historico.exe` na raiz. Se o arquivo estiver aberto, feche o aplicativo antes de recompilar. O ícone `assets/icon.ico` não está presente no repositório; nesse caso, o build prossegue sem ícone customizado.

### Roadmap

**Disponível no código**

- [x] Diagnóstico somente leitura e interface CustomTkinter.
- [x] Catálogo de tarefas e filtro por perfil.
- [x] Dry-Run, logs diários e histórico de logs por execução.
- [x] Tentativa de Ponto de Restauração, exportação `.reg` das chaves configuradas e captura de algumas propriedades HKCU em JSON.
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
