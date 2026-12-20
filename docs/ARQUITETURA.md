# Arquitetura do OptiDesk

Este documento descreve o comportamento do código atual. Itens explicitamente marcados como pendentes não devem ser interpretados como funcionalidades disponíveis na interface.

## Componentes

| Módulo | Responsabilidade |
|---|---|
| `src/main.py` | Prepara o caminho de importação, solicita elevação UAC no Windows quando necessário e inicia a janela. |
| `src/ui/app.py` | Interface CustomTkinter, seleção de perfil/tarefas, apresentação de diagnóstico e logs, despacho de operações para threads e validação pós-reinício sob demanda. |
| `src/core/tasks.py` | Contrato `Tarefa`, catálogo e filtro de tarefas por perfil. |
| `src/core/runner.py` | Execução PowerShell via `Popen`, Dry-Run, timeouts e decodificação de saída. |
| `src/core/backup.py` | Tentativa de Ponto de Restauração, exportação de chaves `.reg`, captura e persistência de estado, além de helpers de restauração. |
| `src/core/diagnostics.py` | Coleta somente leitura via CIM/WMI, cmdlets e saída JSON, incluindo atividade/fila de disco e processos por CPU acumulada; análise DISM do Component Store sob demanda. |
| `src/core/benchmark.py` | Snapshots, amostragem de CPU, consulta de evento de boot e persistência/consulta do estado de sessão. |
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
  -> captura do estado real de todas as propriedades de Registro e do plano de energia selecionados
  -> execução das tarefas por PowerShellRunner (ou apenas registro em Dry-Run)
  -> em execução real: grava state_backup JSON
  -> snapshot after_immediate
  -> session_state = pending_reboot_check + timestamp de boot baseline + status das tarefas
  -> report.json + report.html com métricas imediatas pendentes
  -> logs enviados à fila da UI e gravados em logs/
```

Após reiniciar e aguardar a inicialização estabilizar:
  -> usuário aciona "Validar pós-reinício" na aba Logs
  -> OptiDesk confirma que o evento de boot mudou
  -> grava after_reboot.json, atualiza report.json/report.html e encerra o estado pendente

### Detalhes do despacho

1. A UI seleciona tarefas pelo perfil. Tarefas sem `perfis` configurado são comuns a todos os perfis; todas as caixas iniciam desmarcadas e a execução requer seleção explícita.
2. Sem Administrador, tarefas com escopo `SISTEMA` ou `HKLM` são removidas da seleção. Se `CurrentProcessUser` e `InteractiveUser` divergirem, tarefas `HKCU` também são puladas.
3. A UI cria um identificador com data e hora, inicializa um arquivo `logs/execution_<sessão>.log` e inicia uma thread.
4. O baseline é coletado antes da execução. Na simulação, o diagnóstico continua sendo real e somente leitura; os comandos de alteração não são executados.
5. Antes das tarefas, a captura JSON guarda cada propriedade de Registro declarada em `Tarefa.propriedades_registro` (incluindo todas as propriedades de tarefas compostas) e, ao selecionar o plano de energia, o GUID ativo anterior. Falha de leitura aborta antes das alterações. Duas chaves HKCU fixas também são exportadas para `.reg`.
6. Se não for Dry-Run, a UI coleta `after_immediate`, grava o estado `pending_reboot_check` com o timestamp de boot inicial e resultados individuais das tarefas, e cria os relatórios.
7. Depois de reiniciar, o usuário aciona **Validar pós-reinício**. A UI escolhe a sessão pendente mais recente e só continua se o timestamp do evento 100 for diferente do baseline. Se validado, coleta `after_reboot`, salva `after_reboot.json`, atualiza o relatório com os resultados das tarefas e marca a sessão como concluída. A validação é manual e requer que o log de eventos disponibilize um novo evento 100.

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

No fluxo de UI, cada tarefa declara as propriedades modificadas em `Tarefa.propriedades_registro`; o worker captura todas antes de executar a tarefa. Tarefas com mais de uma propriedade são salvas como `registry_group`, mantendo um item de estado real (`existed`, `value`, `type`) por propriedade. A tarefa de energia salva o GUID ativo anterior e o helper de restauração usa `powercfg /setactive`.

Para propriedades do Registro, a captura mantém `existed` e, quando a propriedade existia, seu valor e tipo. Falhas de leitura ou JSON inválido geram erro e não são convertidas em `existed: false`. O helper `restore_registry_entry()` trata o caso inexistente removendo a propriedade, se a chave existir:

```powershell
if (Test-Path $p) {
    Remove-ItemProperty -Path $p -Name $n -ErrorAction Stop
}
```

Quando a propriedade existia, o helper recria/atualiza a propriedade com o tipo capturado. `restore_task_state()` restaura uma propriedade, um grupo de propriedades ou um plano de energia; `restore_saved_states()` percorre o JSON de uma sessão. Essas APIs exigem execução com os privilégios apropriados. Ainda não há botão/fluxo guiado de restauração na interface.

Os campos `comando_verificar` e `comando_reverter` fazem parte do contrato `Tarefa`, mas o worker atual executa `comando_aplicar` e não orquestra genericamente os dois outros campos.

## Sessões e relatórios

Uma sessão é criada em `sessions/<id>/`. O formato atual do ID usa data, hora, segundos e frações de segundo.

| Arquivo | Estado atual |
|---|---|
| `baseline.json` | Snapshot coletado antes das tarefas; criado também em Dry-Run. |
| `after_immediate.json` | Snapshot após as tarefas numa execução real; suas classificações ficam pendentes por poder refletir atividade das próprias tarefas. |
| `session_state.json` | Guarda `pending_reboot_check`, timestamp do boot baseline e resultado por tarefa; após validação, passa a `reboot_check_completed`. |
| `after_reboot.json` | Snapshot criado pela ação manual da aba Logs quando um novo evento de boot é confirmado. |
| `report.json` / `report.html` | Gerados na execução real e atualizados após a validação pós-reinício. Incluem status das tarefas e as limitações da medição. |

`BenchmarkManager` consulta o Event ID 100 no log Diagnostics-Performance, lê o XML do evento e amostra `Win32_Processor.LoadPercentage` em um único processo PowerShell. O uso de `winsat` é opcional no método, mas a UI não o solicita atualmente.

O diagnóstico também consulta `Win32_PerfFormattedData_PerfDisk_PhysicalDisk` para atividade, fila e taxa de bytes. Esses contadores são uma leitura pontual e não substituem o monitoramento durante a ocorrência do travamento.

No snapshot `after_immediate`, valores são preservados, mas classificados como `pending`; a execução de DISM/SFC e outros comandos pode alterar CPU/RAM. A validação pós-reinício só compara `boot_time_sec` quando os timestamps de evento de boot são diferentes. Depois do reinício, CPU/RAM continuam sujeitos a diferenças de carga de trabalho.

O relatório compara:

- `boot_time_sec`: deadzone de 5% ou 1 segundo;
- `cpu_usage_percent`: deadzone de 10% ou 2 pontos percentuais;
- `ram_free_gb`: deadzone de 5% ou 0,25 GB;
- métricas manuais, quando fornecidas diretamente ao gerador.

Quando uma das métricas necessárias está ausente, a classificação é `unavailable`, não `stable`. Os status `pending` e `unavailable` têm significados distintos: validação não concluída versus dado não coletado.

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
    propriedades_registro: tuple[tuple[str, str], ...] = ()
```

Categorias: `manutencao_segura`, `desempenho`, `privacidade`, `gamer`, `armazenamento`, `atualizacao`. Perfis: `corporativo`, `modesto`, `gamer`. Escopos: `HKLM`, `HKCU`, `SISTEMA`.

`propriedades_registro` vincula os ajustes a seus alvos de backup/reversão. `winsxs_cleanup` não tem perfil associado, requer seleção explícita e é irreversível. A tarefa de plano de energia ignora a troca quando o plano ativo é Desempenho Máximo e registra `already_ultimate_performance`.

## Decisões e trade-offs

- **PowerShell e utilitários nativos:** reutilizam interfaces documentadas do Windows (CIM/WMI, DISM, SFC, `defrag`, Registro), sem depender de scripts baixados ou hacks obscuros. A disponibilidade e os privilégios variam por edição/configuração do Windows.
- **Scripts legíveis, sem `-EncodedCommand`:** facilitam auditoria e reduzem comportamento que pode gerar alertas desnecessários em soluções AV/EDR. Isso não garante aprovação por qualquer política corporativa; o runner também passa `-ExecutionPolicy Bypass`, que pode ser restringido por políticas de domínio.
- **JSON entre PowerShell e Python:** evita depender de mensagens localizadas para a maioria das coletas; coleções são envolvidas em arrays para lidar com respostas unitárias do PowerShell 5.1.
- **XML para evento de boot:** evita extrair dados de `.Message`, cuja linguagem depende da instalação do Windows.
- **Sessões separadas:** preservam baseline, execução e resultados como evidências associadas; o estado atual ainda não reconecta automaticamente a fase pós-reboot.
- **Deadzones:** evitam rotular como melhoria/regressão oscilações pequenas de CPU, memória ou tempo.
- **Arquivos locais:** `logs/`, `backups/` e `sessions/` são dados operacionais gerados pelo usuário e não fazem parte da base versionada.
