# OptiDesk

O OptiDesk é uma aplicação desktop para técnicos de suporte reunirem diagnóstico, manutenção e registros de execução em um único ambiente no Windows.

O projeto foi criado para tornar operações administrativas mais previsíveis e auditáveis: antes de alterar o sistema, ele coleta o estado atual, registra os comandos selecionados e mantém arquivos locais com baseline, resultado das tarefas e backups.

## Objetivo

Reduzir a execução improvisada de comandos no Windows e oferecer uma interface organizada para:

- diagnosticar hardware e estado geral do sistema;
- selecionar tarefas por perfil;
- revisar os comandos antes da execução;
- executar em modo Dry-Run;
- registrar o resultado de cada tarefa;
- preservar o estado necessário para auditoria e reversão parcial;
- medir o estado imediato e, após reinício, confirmar uma nova medição.

O OptiDesk não promete melhoria automática de FPS, tempo de inicialização ou desempenho. Os ganhos dependem do hardware, da carga atual e da causa real do problema.

## Recursos

### Diagnóstico

O aplicativo coleta informações somente leitura, incluindo:

- discos físicos e estado de integridade;
- atividade e fila de disco;
- memória disponível e processos com maior uso de RAM;
- uso acumulado de CPU por processo;
- uptime e tempo registrado pelo evento de inicialização;
- TRIM, plano de energia e gerenciamento automático do pagefile;
- itens de inicialização e presença de bateria;
- análise do Component Store via DISM sob demanda.

### Execução de tarefas

Os perfis Corporativo, PC Modesto e Gamer filtram as tarefas exibidas, mas não aplicam alterações automaticamente. Todas as caixas começam desmarcadas.

<<<<<<< HEAD
Entre as tarefas disponíveis estão:
=======
## Fixa técnica
>>>>>>> 68c76ca34261a82e2e86af6f499a4b52e5f2b08c

- reparo da imagem do Windows com DISM;
- verificação dos arquivos protegidos com SFC;
- otimização da unidade do sistema;
- limpeza segura do cache DNS e temporários;
- ajustes de interface;
- Modo de Jogo e captura em segundo plano;
- aplicativos em segundo plano;
- Inicialização Rápida;
- plano de energia;
- limpeza de componentes antigos do Windows Update, separada e expressamente selecionável.

### Segurança operacional

- modo Dry-Run antes da execução real;
- solicitação UAC para operações elevadas;
- bloqueio de tarefas `SISTEMA`/`HKLM` sem privilégio administrativo;
- proteção adicional contra alteração de HKCU em usuário de processo diferente do usuário interativo;
- backup de estado antes das alterações;
- exportação das principais chaves HKCU;
- registro individual de tarefas concluídas, parciais, ignoradas e falhas;
- scripts em texto claro, sem `-EncodedCommand` ou ofuscação;
- armazenamento separado dos arquivos de diagnóstico, execução e backup.

### Logs e relatórios

Uma execução cria uma sessão própria com:

- `baseline.json`;
- `after_immediate.json`;
- `after_reboot.json`, quando a validação pós-reinício é realizada;
- `report.json`;
- `report.html`;
- `session_state.json`;
- log diário em `logs/`;
- log específico da execução.

Os valores imediatos não são classificados como ganho confirmado. A validação pós-reinício é manual e exige um novo evento de inicialização do Windows.

## O que o OptiDesk não faz

- não implementa limpador de RAM ou limpador de Registro;
- não desativa Defender, VBS/Integridade da Memória ou pagefile;
- não usa `DISM /ResetBase`, `compact.exe` ou alterações de `bcdedit`/HPET;
- não mede FPS, GPU, temperatura ou VRAM de forma contínua;
- não identifica sozinho a causa de travamentos;
- não garante ganho de desempenho;
- não possui, na interface atual, fluxo guiado de restauração completa;
- não interpreta código zero de todo comando nativo como confirmação isolada do resultado.

Essas limitações são aplicadas deliberadamente para evitar ações irreversíveis, difíceis de auditar ou sem relação direta com a causa do problema.

## Como utilizar

1. Abra a opção **Diagnóstico** e registre o estado atual.
2. Na aba **Otimização**, escolha o perfil e revise os avisos e tarefas disponíveis.
3. Ative o modo **Dry-Run** e confira os comandos na aba **Logs**.
4. Execute apenas as tarefas necessárias em execução real e como Administrador quando solicitado.
5. Confira o resumo, o log da sessão e os arquivos em `backups/`.
6. Reinicie o computador quando houver tarefas que exigem reinício.
7. Aguarde a inicialização estabilizar e use **Validar pós-reinício** na aba **Logs**.

A restauração pelo core existe, mas ainda não possui botão ou fluxo completo na interface. Antes de restaurar, revise o arquivo JSON do backup e execute com os privilégios necessários.

## Ficha técnica

| Tema | Implementação |
|---|---|
| Linguagem | Python 3.11+ |
| Interface | CustomTkinter |
| Sistema operacional | Windows 10/11 |
| Execução administrativa | PowerShell com UAC |
| Concorrência | `threading.Thread`, `subprocess.Popen` e `queue.Queue` |
| Empacotamento | PyInstaller |
| Testes | pytest |
| Arquitetura | separação entre `src/ui`, `src/core` e `src/utils` |
| Dados locais | logs, backups e sessões em diretórios graváveis |

Principais módulos:

- `src/ui/app.py`: interface, seleção de tarefas e apresentação de resultados;
- `src/core/tasks.py`: catálogo e contrato das tarefas;
- `src/core/runner.py`: execução, Dry-Run, timeout e decodificação;
- `src/core/diagnostics.py`: coleta técnica somente leitura;
- `src/core/backup.py`: backup e APIs de restauração;
- `src/core/benchmark.py`: snapshots e validação pós-reinício;
- `src/core/reporter.py`: comparação e geração de relatórios;
- `src/core/logger.py`: histórico e logs por execução;
- `src/utils/admin.py`: UAC e identificação do usuário interativo;
- `src/utils/paths.py`: recursos empacotados e diretórios graváveis.

## Desenvolvimento

Requisitos:

- Windows 10/11;
- Python 3.11 ou superior;
- PowerShell;
- dependências de `requirements.txt`.

Criar o ambiente local:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Executar a aplicação:

```powershell
python src\main.py
```

Executar os testes:

```powershell
python -m pytest -q
```

Gerar o executável:

```powershell
.\build.ps1
```

O script gera `OptiDesk.exe` na raiz do projeto como aplicativo único, com interface sem console e manifesto UAC.

## Dados locais

O aplicativo grava dados operacionais em:

- `logs/`;
- `backups/`;
- `sessions/`.

Esses arquivos podem conter nomes de processos, comandos, caminhos locais e estado do Windows. Se as pastas do projeto não forem graváveis, `src/utils/paths.py` usa `%LOCALAPPDATA%\OptiDesk` como fallback.

Diretórios de trabalho, artefatos de build e executáveis devem permanecer fora do controle de versão.

## Documentação

- [Arquitetura](docs/ARQUITETURA.md)
- [Segurança e limitações](docs/SEGURANCA_E_LIMITACOES.md)
