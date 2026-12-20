# Segurança e limitações

## Privilégios e UAC

- O executável é construído com `--uac-admin` e solicita elevação ao iniciar.
- Em desenvolvimento, `src/main.py` chama `IsUserAnAdmin()` e solicita UAC por `ShellExecuteW(..., "runas", ...)` no Windows.
- A interface bloqueia tarefas de escopo `SISTEMA` e `HKLM` se o processo não estiver elevado.
- Um Ponto de Restauração depende das configurações e políticas de Proteção do Sistema. A falha é avisada e não interrompe a execução; não presuma que o ponto foi criado sem conferir o log.

## HKCU e usuário interativo

Executar elevado com outra conta pode fazer `HKCU` apontar para o perfil da conta administrativa, não para o usuário da sessão desktop. O OptiDesk compara `CurrentProcessUser` com o usuário obtido de `explorer.exe`; se forem diferentes, pula as tarefas `HKCU` selecionadas. Se o usuário interativo não puder ser detectado, a comparação não confirma uma divergência — revise a identidade da sessão antes de executar mudanças de perfil.

## Antivírus, EDR e políticas corporativas

- Os comandos PowerShell são passados em texto claro; o projeto não usa `-EncodedCommand`, ofuscação nem download remoto de scripts.
- O runner passa `-ExecutionPolicy Bypass`. Isso não contorna necessariamente políticas de Grupo, WDAC, AppLocker ou controles de EDR; eles podem bloquear ou registrar ações.
- Execute somente em máquinas sob sua responsabilidade e siga as políticas da organização. O projeto não oferece garantia de aprovação por antivírus/EDR.

## Limitações funcionais e operacionais

- **Reversão na UI:** não implementada. Existem backups e helpers de restauração no core, mas não há fluxo guiado para restaurar uma sessão inteira.
- **Estado do Registro:** falha de leitura/decodificação em `capture_registry_property()` pode ser representada como `existed: false`. Como a restauração remove a propriedade nesse caso, não interprete o campo como prova de inexistência sem validar a captura.
- **Pós-reinício:** a validação é manual pela aba Logs e exige um novo evento 100; CPU/RAM ainda variam conforme a carga de trabalho e não são uma comparação controlada.
- **Limpeza de temporários:** pastas de runtime `.net` e `_MEI*` são preservadas; itens bloqueados ou inacessíveis são reportados como parciais. O volume medido pode variar enquanto outros processos escrevem no mesmo diretório.
- **Escopo do backup:** o fluxo atual captura um conjunto limitado de propriedades HKCU e exporta duas chaves `.reg`. Não há tarefa atual que altere serviços ou plano de energia; a captura genérica desses estados não está integrada ao fluxo visual.
- **Ponto de Restauração:** tentativa não-bloqueante; pode falhar por falta de elevação, configuração desativada ou restrição do Windows.
- **Dry-Run:** não inicia comandos de tarefa, mas realiza a coleta somente leitura do baseline. Não cria backup real nem relatório final.
- **Confirmação de sucesso:** cada tarefa aparece no resumo com status concluído, parcial, ignorado, falhou ou simulada. Código zero ainda não garante que todo erro sem término do PowerShell ou de um executável nativo seja detectado; confira a saída e o estado final.
- **Desempenho/FPS:** há leitura pontual da atividade/fila dos discos, mas não monitoramento contínuo, medição de FPS, GPU, temperatura ou VRAM. Os perfis não garantem aumento de desempenho e não há uma tarefa gamer específica atualmente.
- **Compatibilidade:** o alvo documentado é Windows 10/11 e Python 3.11+. O funcionamento de cmdlets depende da edição/versão do Windows e de políticas locais. O build atual não inclui `assets/icon.ico`, pois esse arquivo não está no repositório.

## Dados locais

O aplicativo grava logs em `logs/`, backups em `backups/` e sessões/relatórios em `sessions/` ao lado do projeto ou executável, se a pasta for gravável. Caso contrário, `src/utils/paths.py` usa `%LOCALAPPDATA%\OptiDesk`. Esses arquivos podem conter nomes de processos, comandos e estado local do sistema; proteja-os conforme as regras de privacidade da organização.
