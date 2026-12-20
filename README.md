# OptiDesk

Aplicação desktop para diagnósticos, manutenção e registro de ações administrativas no Windows.

O OptiDesk centraliza operações que normalmente seriam executadas em diferentes ferramentas do sistema em uma interface única e auditável. Antes de alterar o ambiente, o aplicativo coleta o estado atual, permite revisar e simular os comandos, cria backups e gera logs e relatórios para acompanhamento.

> O projeto não promete melhorias automáticas de desempenho. Ele fornece diagnóstico, execução controlada e evidências para que o técnico tome decisões com base no estado real da máquina.

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=python)](https://www.python.org/)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![CustomTkinter](https://img.shields.io/badge/UI-CustomTkinter-1F6AA5)](https://github.com/TomSchimansky/CustomTkinter)
[![PowerShell](https://img.shields.io/badge/Comandos-PowerShell-5391FE?logo=powershell&logoColor=white)](https://learn.microsoft.com/powershell/)
[![pytest](https://img.shields.io/badge/Testes-pytest-0A9EDC?logo=pytest&logoColor=pytest)](https://pytest.org/)

---

## Sumário

- [Para que o projeto foi criado](#para-que-o-projeto-foi-criado)
- [Funcionalidades](#funcionalidades)
- [O que o OptiDesk não faz](#o-que-o-optidesk-não-faz)
- [Fluxo de uso](#fluxo-de-uso)
- [Stack tecnológica](#stack-tecnológica)
- [Arquitetura](#arquitetura)
- [Estrutura de pastas](#estrutura-de-pastas)
- [Execução em desenvolvimento](#execução-em-desenvolvimento)
- [Testes](#testes)
- [Gerar o executável](#gerar-o-executável)
- [Dados locais](#dados-locais)
- [Limitações conhecidas](#limitações-conhecidas)
- [Documentação](#documentação)

---

## Para que o projeto foi criado

Tarefas administrativas no Windows podem exigir vários utilitários, parâmetros elevados, registros do Registro do Windows e controle manual de alterações.

O OptiDesk foi desenvolvido para reunir essas operações em um ambiente organizado, com foco em:

- reduzir comandos improvisados;
- tornar a seleção de tarefas explícita;
- registrar o estado antes e depois da execução;
- evitar alterações sem confirmação;
- separar diagnósticos de operações modificadoras;
- preservar informações relevantes para auditoria;
- permitir que o técnico revise o que será executado antes de confirmar.

O público principal são técnicos de suporte N1/N2 e ambientes onde a rastreabilidade das operações é importante.

## Funcionalidades

### Diagnóstico do sistema

O aplicativo coleta informações somente leitura por CIM/WMI e ferramentas nativas do Windows:

- discos físicos e estado de integridade;
- atividade, fila e taxa de bytes dos discos;
- memória disponível e processos com maior uso de RAM;
- CPU acumulada por processo;
- uptime do sistema;
- estado do TRIM;
- plano de energia ativo;
- gerenciamento automático do pagefile;
- itens de inicialização;
- presença de bateria;
- tempo de inicialização registrado pelo evento 100 do Windows.

A análise completa da Component Store do Windows é separada e executada sob demanda.

### Catálogo de tarefas

As tarefas podem ser filtradas pelos perfis:

- **Corporativo**
- **PC Modesto**
- **Gamer**

Os perfis filtram a interface, mas não aplicam alterações automaticamente. Todas as tarefas começam desmarcadas e exigem seleção explícita.

Exemplos de operações disponíveis:

- reparo da imagem do Windows com DISM;
- verificação dos arquivos protegidos com SFC;
- otimização da unidade do sistema;
- limpeza do cache DNS;
- limpeza de temporários do usuário;
- esvaziamento da lixeira;
- ajustes de animação e transparência;
- Modo de Jogo;
- desativação de Game DVR e captura em segundo plano;
- desativação de aplicativos em segundo plano;
- desativação da Inicialização Rápida;
- ativação do plano de alto desempenho;
- limpeza de componentes antigos do Windows Update.

A limpeza de componentes do Windows Update é uma operação irreversível e permanece separada das demais tarefas.

### Simulação

O modo **Dry-Run** registra a execução que seria feita sem aplicar comandos modificadores.

A coleta de diagnóstico continua real e somente leitura, permitindo revisar o estado do sistema antes da execução.

### Backup e reversão

Antes das alterações reais, o aplicativo tenta:

- criar um Ponto de Restauração do Windows;
- exportar duas chaves HKCU em arquivos `.reg`;
- capturar o estado real das propriedades do Registro alteradas;
- capturar o plano de energia ativo;
- salvar o estado em JSON.

O core oferece APIs de restauração para propriedades do Registro, grupos de propriedades e plano de energia.

Na interface atual, a restauração completa ainda não possui um fluxo guiado.

### Logs e relatórios

Cada execução cria uma sessão identificada por data e hora. Os arquivos podem incluir:

- `baseline.json`;
- `after_immediate.json`;
- `after_reboot.json`;
- `report.json`;
- `report.html`;
- `session_state.json`;
- log diário em `logs/`;
- log específico em `execution_<sessão>.log`.

As métricas imediatas são mantidas como pendentes até que haja uma validação adequada. A validação pós-reinício exige um novo evento de inicialização do Windows.

### Proteção operacional

- solicita elevação UAC para operações administrativas;
- bloqueia tarefas `SISTEMA`/`HKLM` sem privilégios administrativos;
- compara o usuário atual com o usuário interativo do Windows antes de tarefas HKCU;
- cria a chave do Registro antes de aplicar uma propriedade;
- salva `existed`, valor e tipo das propriedades existentes;
- usa scripts em texto claro;
- não utiliza `-EncodedCommand` ou ofuscação;
- não implementa limpadores de RAM;
- não desativa proteções do Windows.

## O que o OptiDesk não faz

- não implementa limpador de memória RAM;
- não implementa limpador de Registro;
- não desativa Microsoft Defender;
- não desativa VBS ou Integridade da Memória;
- não desativa o gerenciamento automático do pagefile;
- não usa `DISM /ResetBase`;
- não usa `compact.exe`;
- não aplica ajustes de `bcdedit` ou HPET;
- não mede FPS, GPU, temperatura ou VRAM de forma contínua;
- não identifica automaticamente a causa de travamentos;
- não garante ganho de FPS, redução de boot ou aumento de desempenho;
- não substitui diagnóstico técnico especializado;
- não oferece restauração completa guiada na interface atual.

Os recursos foram limitados deliberadamente para evitar ações arriscadas, difíceis de auditar ou sem relação direta com a causa de um problema.

## Fluxo de uso

1. Abra o OptiDesk e execute a coleta em **Diagnóstico**.
2. Na aba **Otimização**, selecione um perfil e revise as tarefas disponíveis.
3. Confira os avisos e o escopo de cada tarefa.
4. Ative o modo **Dry-Run** e revise os logs.
5. Desative o Dry-Run somente após a revisão.
6. Execute como Administrador quando houver tarefas `SISTEMA` ou `HKLM`.
7. Confira o resumo, o log da sessão e os arquivos em `backups/`.
8. Reinicie o computador quando necessário.
9. Aguarde a inicialização estabilizar e use **Validar pós-reinício** na aba **Logs**.

---

## Stack tecnológica

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=python)](https://www.python.org/)
[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![CustomTkinter](https://img.shields.io/badge/UI-CustomTkinter-1F6AA5)](https://github.com/TomSchimansky/CustomTkinter)
[![PowerShell](https://img.shields.io/badge/Comandos-PowerShell-5391FE?logo=powershell&logoColor=white)](https://learn.microsoft.com/powershell/)
[![pytest](https://img.shields.io/badge/Testes-pytest-0A9EDC?logo=pytest&logoColor=pytest)](https://pytest.org/)

| Tecnologia | Uso no projeto |
|---|---|
| Python 3.11+ | Linguagem principal e processamento dos dados |
| CustomTkinter | Interface gráfica desktop |
| PowerShell 5.1+ | Execução de tarefas e coleta de informações do Windows |
| CIM/WMI | Diagnóstico por dados estruturados |
| DISM e SFC | Reparo e verificação da imagem do Windows |
| PyInstaller | Empacotamento em executável único |
| pytest | Testes automatizados |
| threading | Execução assíncrona sem bloquear a interface |
| subprocess.Popen | Processo do PowerShell em thread separada |
| queue.Queue | Comunicação entre execução e interface |

---

## Arquitetura

O projeto separa interface, execução administrativa, diagnóstico, persistência e utilitários.

```text
Usuário
  │
  ▼
Interface CustomTkinter
  │
  ├── Seleção de perfil e tarefas
  ├── Dry-Run
  └── Diagnóstico e visualização de logs
  │
  ▼
Thread de execução
  │
  ├── Diagnóstico/baseline
  ├── Captura de estado
  ├── Backup
  ├── PowerShellRunner
  ├── Snapshot pós-execução
  └── Geração de relatório
  │
  ▼
Logs, backups e sessões
```

| Módulo | Responsabilidade |
|---|---|
| `src/ui/app.py` | Interface, seleção de tarefas, logs e ações do usuário |
| `src/core/tasks.py` | Catálogo, perfil, escopo e contrato das tarefas |
| `src/core/runner.py` | Execução do PowerShell, timeout, Dry-Run e decodificação |
| `src/core/diagnostics.py` | Diagnóstico somente leitura por CIM/WMI e utilitários |
| `src/core/backup.py` | Ponto de Restauração, estado real e exportação `.reg` |
| `src/core/benchmark.py` | Snapshots, CPU, evento de boot e sessões |
| `src/core/reporter.py` | Comparação de métricas e geração de JSON/HTML |
| `src/core/logger.py` | Logs diário e por execução |
| `src/utils/admin.py` | Elevação UAC e identificação do usuário |
| `src/utils/paths.py` | Recursos empacotados e diretórios graváveis |

---

## Estrutura de pastas

```text
OptiDesk/
├── .github/
│   └── copilot-instructions.md
├── assets/
│   └── recursos visuais da aplicação
├── build/
│   └── arquivos temporários e diretórios gerados pelo PyInstaller
├── docs/
│   ├── ARQUITETURA.md
│   ├── SEGURANCA_E_LIMITACOES.md
│   └── arquitetura_app_otimizacao_ti.md
├── src/
│   ├── main.py
│   ├── core/
│   │   ├── backup.py
│   │   ├── benchmark.py
│   │   ├── diagnostics.py
│   │   ├── logger.py
│   │   ├── reporter.py
│   │   ├── runner.py
│   │   └── tasks.py
│   ├── ui/
│   │   ├── app.py
│   │   └── frames/
│   └── utils/
│       ├── admin.py
│       └── paths.py
├── tests/
│   ├── test_diagnostics.py
│   ├── test_logger.py
│   ├── test_reporter.py
│   ├── test_runner_backup.py
│   └── test_tasks.py
├── .gitignore
├── build.ps1
├── README.md
└── requirements.txt
```

Os diretórios `logs/`, `backups/`, `sessions/` e `build/` são gerados durante o uso ou build e não são utilizados como fonte principal do projeto.

---

## Execução em desenvolvimento

### Requisitos

- Windows 10 ou Windows 11;
- Python 3.11 ou superior;
- PowerShell;
- permissões administrativas para tarefas do sistema.

### Criar o ambiente

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### Executar a aplicação

```powershell
python src\main.py
```

Ao iniciar sem privilégios administrativos, o programa solicitará elevação UAC pelo Windows.

---

## Testes

Execute toda a suíte:

```powershell
python -m pytest -q
```

Os testes cobrem:

- diagnósticos;
- runner e execução;
- backup e estado;
- catálogo de tarefas;
- logging;
- métricas e geração de relatórios.

---

## Gerar o executável

Na raiz do projeto:

```powershell
.\build.ps1
```

O script gera `OptiDesk.exe` na raiz do projeto com:

- executável único;
- interface sem console;
- manifesto UAC;
- nome `OptiDesk`;
- arquivos temporários do PyInstaller em `build/`.

No ambiente atual, o ícone personalizado não é incluído porque `assets/icon.ico` não está presente no repositório.

---

## Dados locais

O aplicativo utiliza os seguintes diretórios:

| Diretório | Conteúdo |
|---|---|
| `logs/` | Log diário e log de cada execução |
| `backups/` | Arquivos `.reg` e estado JSON anterior |
| `sessions/` | Baselines, relatórios e snapshots |

Os caminhos são resolvidos por `src/utils/paths.py`.

Em modo normal, o projeto tenta gravar ao lado do código ou executável. Caso a pasta não tenha permissão de escrita, o fallback é:

```text
%LOCALAPPDATA%\OptiDesk
```

Esses arquivos podem conter nomes de usuário, nomes de processos, comandos e caminhos locais do Windows. Eles não devem ser compartilhados sem revisão.

## Limitações conhecidas

- o Ponto de Restauração pode não estar disponível ou ser bloqueado pelas configurações do Windows;
- a validação pós-reinício é manual;
- CPU e memória podem variar conforme a carga atual;
- temporários em uso por outros processos não podem ser removidos;
- a restauração completa ainda não possui fluxo guiado na interface;
- o resultado de executáveis externos não depende apenas do código de saída;
- a compatibilidade pode variar conforme edição, versão e políticas locais do Windows;
- o projeto não mede FPS, GPU ou temperatura.

Mais detalhes estão disponíveis em [Segurança e limitações](docs/SEGURANCA_E_LIMITACOES.md).

## Documentação

- [Arquitetura atual](docs/ARQUITETURA.md)
- [Segurança e limitações](docs/SEGURANCA_E_LIMITACOES.md)
