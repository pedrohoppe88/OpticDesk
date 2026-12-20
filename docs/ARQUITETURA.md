# Arquitetura do OptiDesk

Este documento descreve o comportamento do código atual. Itens explicitamente marcados como pendentes não devem ser interpretados como funcionalidades disponíveis na interface.

## Componentes

| Módulo | Responsabilidade |
|---|---|
| `src/main.py` | Prepara o caminho de importação, solicita elevação UAC no Windows quando necessário e inicia a janela. |
| `src/ui/app.py` | Interface CustomTkinter, seleção de perfil/tarefas, apresentação de diagnóstico e logs, despacho de operações para threads. |
| `src/core/tasks.py` | Contrato `Tarefa`, catálogo e filtro de tarefas por perfil. |
| `src/core/runner.py` | Execução PowerShell via `Popen`, Dry-Run, timeouts e decodificação de saída. |
| `src/core/backup.py` | Tentativa de Ponto de Restauração, exportação de chaves `.reg`, captura e persistência de estado, além de helpers de restauração. |
| `src/core/diagnostics.py` | Coleta somente leitura via CIM/WMI, cmdlets e saída JSON. |
| `src/core/benchmark.py` | Snapshots, amostragem de CPU, consulta de evento de boot e persistência de estado de sessão. |
| `src/core/reporter.py` | Comparação de métricas com deadzones e geração de JSON/HTML. |
| `src/core/logger.py` | Log diário, log individual por execução e encaminhamento de mensagens para a fila da UI. |
| `src/utils/admin.py` | UAC e comparação entre usuário do processo e usuário interativo. |
| `src/utils/paths.py` | Caminhos de recursos empacotados e diretórios graváveis. |

## Fluxo de execução atual

```text
Usuário seleciona tarefas na UI
  -> validação de UAC e discrepância de usuário HKCU
  -> criação do diretório de sessão e log individual
  -> thread de trabalho (UI permanece responsiva)
  -> snapshot baseline (diagnóstico + CPU + evento de boot)
  -> tentativa de Ponto de Restauração e exportação das chaves HKCU
  -> captura dos estados HKCU conhecidos das tarefas selecionadas
  -> execução das tarefas por PowerShellRunner (ou apenas registro em Dry-Run)
  -> em execução real: grava state_backup JSON
  -> snapshot after_immediate
  -> session_state = pending_reboot_check
  -> report.json + report.html
  -> logs enviados à fila da UI e gravados em logs/
```

### Detalhes do despacho

1. A UI seleciona tarefas pelo perfil. Tarefas sem `perfis` configurado são comuns a todos os perfis; perfil não significa execução automática de um preset.
2. Sem Administrador, tarefas com escopo `SISTEMA` ou `HKLM` são removidas da seleção. Se `CurrentProcessUser` e `InteractiveUser` divergirem, tarefas `HKCU` também são puladas.
3. A UI cria um identificador com data e hora, inicializa um arquivo `logs/execution_<sessão>.log` e inicia uma thread.
4. O baseline é coletado antes da execução. Na simulação, o diagnóstico continua sendo real e somente leitura; os comandos de alteração não são executados.
5. Em execução real, os helpers de backup são chamados antes das tarefas. A captura JSON no fluxo visual atual cobre as propriedades de Registro conhecidas de animações, transparência e sugestões. Duas chaves HKCU fixas também são exportadas para `.reg`.
6. Se a execução não for Dry-Run, a UI coleta `after_immediate`, grava o estado `pending_reboot_check` e cria os relatórios.

O worker atual não implementa retomada de sessão após reinício. Embora exista um método genérico para salvar um snapshot com outro nome, a UI não grava `after_reboot.json` nem atualiza a sessão pendente após reinicialização.

## Runner e concorrência

`PowerShellRunner.run()` invoca:

```text
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command <script>
```

O script recebe o prefixo de encoding UTF-8 e `$ProgressPreference = 'SilentlyContinue'`. O processo usa `stdout=PIPE`, `stderr=STDOUT` e `creationflags=0x08000000`; a thread leitora consome saída em bytes enquanto o worker aguarda o processo. A UI não chama operações demoradas diretamente no loop gráfico. Logs são entregues por `queue.Queue`.

O Dry-Run registra o comando e retorna um resultado simulado sem iniciar PowerShell. A coleta de diagnóstico/baseline não é simulada, pois é somente leitura.

**Trade-off de status:** o `ExecutionResult.success` considera o código de saída do processo PowerShell igual a zero e ausência de timeout. A saída de erro é capturada junto com stdout, mas erros não terminantes de cmdlets e códigos de saída de executáveis nativos podem exigir interpretação adicional. Portanto, `rc=0` isoladamente não é prova de que cada operação teve o efeito esperado; confira a saída e o estado observado.

## Backup, estado real e reversão

`BackupManager` oferece:

- tentativa de `Checkpoint-Computer`; falha é registrada como aviso e não interrompe o fluxo;
- exportação `.reg` de `HKCU\Control Panel\Desktop` e `HKCU\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced`;
- captura de propriedades do Registro, serviços e plano de energia;
- persistência de dicionários de estado em `backups/state_backup_<sessão>.json`;
- helpers para restaurar propriedade de Registro e estado de serviço.

No fluxo de UI atual, a captura JSON seleciona somente propriedades associadas às tarefas HKCU conhecidas. A captura genérica de serviços/plano de energia não está conectada a tarefas que os alterem, e não há comando/botão de restauração na UI.

Para propriedades do Registro, a captura mantém `existed` e, quando a propriedade existia, seu valor e tipo. O helper `restore_registry_entry()` trata o caso inexistente removendo a propriedade, se a chave existir:

```powershell
if (Test-Path $p) {
    Remove-ItemProperty -Path $p -Name $n -ErrorAction SilentlyContinue
}
```

Quando a propriedade existia, o helper tenta repor o valor e tipo capturados. Há uma limitação importante: se a leitura ou a decodificação do estado falhar, `capture_registry_property()` também pode retornar `existed: false`, sem diferenciar falha de leitura de inexistência confirmada. Como a restauração remove a propriedade nesse caso, o estado precisa ser validado antes de usar o helper; esta ambiguidade deve ser corrigida antes de oferecer restauração automática. O helper não representa por si só um fluxo completo de restauração: é necessário carregar o backup, selecionar as entradas e executar a reversão com privilégios adequados. Esse fluxo ainda não está exposto ao usuário.

Os campos `comando_verificar` e `comando_reverter` fazem parte do contrato `Tarefa`, mas o worker atual executa `comando_aplicar` e não orquestra genericamente os dois outros campos.

## Sessões e relatórios

Uma sessão é criada em `sessions/<id>/`. O formato atual do ID usa data, hora, segundos e frações de segundo.

| Arquivo | Estado atual |
|---|---|
| `baseline.json` | Snapshot coletado antes das tarefas; criado também em Dry-Run. |
| `after_immediate.json` | Snapshot após as tarefas numa execução real. |
| `session_state.json` | Marca `pending_reboot_check`; não há retomada automática implementada. |
| `after_reboot.json` | Previsto, mas não criado pelo fluxo atual. |
| `report.json` / `report.html` | Criados na execução real usando baseline e snapshot imediato. |

`BenchmarkManager` consulta o Event ID 100 no log Diagnostics-Performance, lê o XML do evento e amostra `Win32_Processor.LoadPercentage` em um único processo PowerShell. O uso de `winsat` é opcional no método, mas a UI não o solicita atualmente.

O relatório compara:

- `boot_time_sec`: deadzone de 5% ou 1 segundo;
- `cpu_usage_percent`: deadzone de 10% ou 2 pontos percentuais;
- `ram_free_gb`: deadzone de 5% ou 0,25 GB;
- métricas manuais, quando fornecidas diretamente ao gerador.

Como a UI não faz a coleta pós-reinício, valores de boot do relatório imediato não demonstram uma melhoria de boot causada pelas tarefas. A coleta pós-reboot e a comparação da mesma sessão são trabalho pendente.

## Contrato de dados `Tarefa`

`src/core/tasks.py` define:

```python
@dataclass
class Tarefa:
    id: str
    nome: str
    descricao: str
    categoria: Categoria
    escopo: Escopo
    comando_aplicar: str
    perfis: list[Perfil] = field(default_factory=list)
    comando_verificar: str | None = None
    comando_reverter: str | None = None
    requer_reinicio: bool = False
    apenas_ssd: bool = False
    apenas_hd: bool = False
    apenas_desktop: bool = False
    aviso: str | None = None
    risco: Literal["baixo", "medio"] = "baixo"
```

Categorias: `manutencao_segura`, `desempenho`, `privacidade`, `gamer`, `armazenamento`, `atualizacao`. Perfis: `corporativo`, `modesto`, `gamer`. Escopos: `HKLM`, `HKCU`, `SISTEMA`.

O catálogo atual não implementa todas as categorias nem todos os campos opcionais. Por exemplo, `servicos_jogos` é um placeholder: seu comando somente emite um objeto JSON e não ajusta serviços nem jogos.

## Decisões e trade-offs

- **PowerShell e utilitários nativos:** reutilizam interfaces documentadas do Windows (CIM/WMI, DISM, SFC, `defrag`, Registro), sem depender de scripts baixados ou hacks obscuros. A disponibilidade e os privilégios variam por edição/configuração do Windows.
- **Scripts legíveis, sem `-EncodedCommand`:** facilitam auditoria e reduzem comportamento que pode gerar alertas desnecessários em soluções AV/EDR. Isso não garante aprovação por qualquer política corporativa; o runner também passa `-ExecutionPolicy Bypass`, que pode ser restringido por políticas de domínio.
- **JSON entre PowerShell e Python:** evita depender de mensagens localizadas para a maioria das coletas; coleções são envolvidas em arrays para lidar com respostas unitárias do PowerShell 5.1.
- **XML para evento de boot:** evita extrair dados de `.Message`, cuja linguagem depende da instalação do Windows.
- **Sessões separadas:** preservam baseline, execução e resultados como evidências associadas; o estado atual ainda não reconecta automaticamente a fase pós-reboot.
- **Deadzones:** evitam rotular como melhoria/regressão oscilações pequenas de CPU, memória ou tempo.
