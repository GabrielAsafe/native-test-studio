# Native Test Studio — v0.2

Editor de projetos Katalon nativos, em Python. Não é uma conversão Groovy → Python e não é um formato de projeto alternativo. Os ficheiros que editas são os mesmos que o Katalon abre. A interface funciona sem o Katalon instalado; a execução dos seus próprios keywords continua a precisar do runtime Katalon. Esta é uma versão de desenvolvimento, não uma certificação de retrocompatibilidade total.

## Linux (Ubuntu/Debian)

```bash
sudo apt install adb python3-venv python3-tk default-jdk
cd katalon_native_studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python studio.py
```

O JDK é necessário apenas para JDB. O parser TSX do teu sincronizador precisa de Node.js e TypeScript no `node_modules` do projeto React Native. Não é necessário Appium para a inspeção ADB. Para Windows instala Python com Tk, Android Platform Tools no PATH e um JDK se fores usar JDB.

## Criar o novo projeto

**Recomendado:** usa o `tests` atual como template para herdar os metadados e configurações da tua versão Katalon. Cria outro diretório, não o original:

```bash
python studio.py --new ~/Desktop/projetos/TAES/tests-native \
  --template ~/Desktop/projetos/TAES/tests
python studio.py ~/Desktop/projetos/TAES/tests-native
```

Isto cria um projeto vazio de testes com um `.prj` novo, a estrutura de pastas, configurações, perfis, drivers, plugins e `Include/config` do template. O nome, UUID e localização do `.prj` são atualizados. Revê os perfis, configurações, plugins e ligações a serviços externos; podem transportar configurações e credenciais do projeto de origem. Nada é enviado pela ferramenta. Configurações com referências a testes antigos podem precisar de ajuste.

Para copiar os teus testes existentes juntamente com os ficheiros nativos, acrescenta `--clone` ao comando de criação (usa um destino que ainda não exista). O clone copia a árvore de fontes sem converter os ficheiros, incluindo os `.feature`, `.groovy`, `.tc`, `.rs` e `.ts`. Exclui `Reports`, `bin`, `Libs`, caches, `.git` e `appium.log`, que são saídas/estado do projeto. Links simbólicos de topo são excluídos; links internos são preservados. JARs ou ficheiros personalizados que tenhas guardado em pastas normalmente geradas devem ser revistos e copiados manualmente se necessários. Não abre nem altera o projeto de origem.

Também podes abrir o projeto original diretamente:

```bash
python studio.py ~/Desktop/projetos/TAES/tests
```

Nesse caso **Guardar altera o projeto original**. Faz commit/backup antes. O menu Projeto tem as mesmas opções: Novo projeto vazio, Novo a partir de template, Clonar projeto existente, Abrir projeto. A opção sem template cria metadados mínimos com base no formato público do Katalon; é menos segura para versões específicas, por isso recomenda-se o template real de 11.5.

## Estrutura de trabalho

```
tests-native/
├── tests-native.prj
├── Checkpoints/
├── Data Files/
├── Drivers/
├── Include/
│   ├── config/
│   ├── features/
│   └── scripts/groovy/
├── Keywords/
├── Libs/internal/
├── Object Repository/AutoReact/
├── Plugins/
├── Profiles/default.glbl
├── Reports/
├── Scripts/
├── settings/{external,internal,web-recorder}/
├── Test Cases/
├── Test Listeners/
├── Test Suites/
├── bin/{groovy,keyword,lib,listener}/
└── console.properties
```

O código da ferramenta fica fora do projeto. Não há ficheiros JSON intermediários obrigatórios, e não existe um interpretador Gherkin próprio. Gherkin e Groovy são editados como texto, sem impor restrições a Scenario Outline, Examples, Hooks, tags, condições ou loops. É o runtime Cucumber da tua versão do Katalon que interpreta os testes.

## Editor

- Árvore de ficheiros; duplo clique abre o ficheiro; no caso de `.tc`, abre o `Script*.groovy` correspondente. Projeto → Abrir ficheiro original abre os metadados `.tc`.
- Edição de fontes UTF-8, numeração de linhas, realce sintático básico, pesquisa e navegação por linha. Ctrl+S guarda. Não grava um ficheiro não modificado, deteta alterações externas e preserva BOM e finais CRLF usuais quando editas. Não faz refatoração automática.
- `+ Ficheiro` cria um `.feature` ou `.groovy` em qualquer caminho relativo do projeto. Ex.: `Include/features/US3.feature`, `Include/scripts/groovy/repo/US3.groovy`.
- `+ Test Case` cria a dupla nativa `Test Cases/TC18_US3.tc` e `Scripts/TC18_US3/Script<timestamp>.groovy`, sem sobrepor testes existentes. Podes associar um `.feature` existente; o script inclui `CucumberKW.runFeatureFile(...)`. Sem feature, o script nasce com uma asserção que falha para impedir um falso PASS de um teste vazio.
- `+ Suite` cria `.ts` e `.groovy` com links para Test Cases existentes (ordem alfabética da lista selecionada; edita o XML para mudar a ordem ou configurar data binding). A criação automática de suites é básica; os ficheiros existentes são editáveis sem conversão.
- `Validar` verifica XML, pares `.tc`/script, referências de suite e sintaxe XPath, não compila Groovy nem valida a semântica Cucumber. CLI: `python studio.py /caminho/projeto --validate`.

## Android Inspector

1. Ativa a depuração USB e autoriza o computador. Confirma `adb devices`.
2. Abre o app no telefone. No painel direito clica ADB, seleciona o dispositivo, e Ligar.
3. Capturar obtém a hierarquia UIAutomator e screenshot. Auto repete quando livre (não é vídeo fluido). Não uses Auto durante uma execução real do Katalon; o editor desativa a atualização automática quando há processo local em curso, mas não consegue saber se o Katalon está a correr noutro programa.
4. Hover destaca os limites e mostra `resource-id`, texto, `content-desc` e classe. Clicar fixa o elemento e preenche o XPath. Se ativares «Clique envia tap», o clique envia toque ao telefone (em vez de fixar o elemento). Voltar e setas executam gestos no dispositivo.
5. Podes introduzir um testID manualmente e Gerar XPath. Para o package SmartPantry, por exemplo, `//*[@resource-id='add-product-button' or @resource-id='com.simpdabelle.smartpantry:id/add-product-button']`. A captura de um elemento real prefere locators únicos e pode usar texto/descrição/índice se não houver ID único. Um índice é frágil.
6. Validar XPath indica 0, 1 ou múltiplos elementos na última captura. `Guardar .rs` cria um `MobileElementEntity` nativo no Object Repository e copia uma expressão `findTestObject(...)` para a área de transferência. Não sobrescreve objetos existentes.
7. Testar ação executa uma ação ADB isolada: tap, set text, verify visible/absent, long press, scroll, back, wait, launch. O resultado aparece na consola e é feita nova captura. `Inserir Groovy` insere explicitamente uma chamada Katalon nativa no cursor para as ações suportadas; não altera os imports nem substitui os teus helpers. Para scroll, usa os teus próprios helpers. O pré-teste ADB não é equivalente à execução Katalon; input ADB tem limitações Unicode e campos especiais.

A hierarquia e a screenshot são capturadas em momentos próximos, não atómicos. Ecrãs animados, rotação e elementos não expostos na acessibilidade podem produzir inspeções incorretas. O teste de unicidade só vale para a captura atual. Não se pode garantir que todos os testIDs React estejam acessíveis no Android; configura o componente React Native para os expor. A verificação de ausência no snapshot ADB não é idêntica ao keyword Katalon `verifyElementNotExist`.

## Sincronização do React Native

O teu `sync_katalon_objects.py` foi incluído sem alteração na pasta `integrations/`. O script depende de **`tsx_inventory.cjs` e `common_steps_codegen.py`**, que não foram enviados; `common_aliases.json` é opcional para aliases. Para correr a integração, seleciona no diálogo `Sync React` o script do teu repositório, onde esses ficheiros já existem (ou copia-os para `integrations/`). Não há substitutos inventados.

O diálogo permite selecionar a raiz React Native (`~/Desktop/projetos/TAES/code/mobile`), preview ou `--write`, opção `--write-common` e, se quiseres, validação contra a hierarquia atual `--ui-xml`. O comando é executado em subprocesso, sem shell, com saída e código de retorno na consola. Os relatórios são os do teu script, em `Reports/ReactObjects`. O modo preview é a opção se responderes Não a escrever. O teu script só mexe nos objetos AutoReact e cria backups ao atualizar; a geração de CommonSteps é separada e explícita. Não executar enquanto outro programa escreve nesses ficheiros. A hierarquia exportada pode conter texto privado da aplicação; não a incluas num commit sem rever.

## Debug: dois níveis diferentes

**Debug de UI/XPath**: totalmente independente do Katalon. Inspeciona a hierarquia, executa uma ação de cada vez, valida os resultados e ajusta o código.

**Debug de código Groovy/JVM**: a consola integrada suporta processos externos e JDB real. Não reimplementa `Mobile`, `WebUI`, `FailureHandling`, `GlobalVariable`, hooks ou plugins. Para depurar código que usa APIs Katalon, é necessário que a JVM que realmente executa o código Katalon esteja disponível com JDWP e símbolos de linha. Não basta correr `groovy US3.groovy`: os imports Katalon dependem de classes e do contexto de execução.

1. Inicia uma JVM de teste com o agente JDWP, por exemplo com a opção JVM `-agentlib:jdwp=transport=dt_socket,server=y,suspend=y,address=127.0.0.1:5005`. O local onde se passa esta opção depende do launcher/runtime real; não foi validado para Katalon 11.5. Não exponhas JDWP na rede.
2. Executar/Debug → Ligar JDB a JVM JDWP, porta 5005. O editor pode correr simultaneamente um processo externo e o JDB. Se a JVM for lançada externamente, podes ligá-la também.
3. Abre o ficheiro Groovy e clica na margem de uma linha, indicando o nome da classe JVM compilada (ex.: `repo.US3`). Um marcador local vermelho não prova que o breakpoint foi aceito; verifica o resultado na consola JDB. Para enviar marcadores já criados, usa Enviar breakpoints locais. Scripts Groovy gerados ou closures podem ter outros nomes/classes e linhas.
4. Usa `cont`, `next`, `step`, `locals`, `where` nos menus ou consola (destino JDB), além de `print <expressão>` diretamente no JDB. Os resultados vêm da JVM, não de uma simulação Python. Não há painel de variáveis estruturado, resolução automática de nomes de classes ou destaque automático de linha de execução nesta versão. Marcadores locais não persistem entre sessões nem se ajustam automaticamente a edição de linhas; guarda e recompila antes de usar.
5. Para Katalon Runtime Engine, podes colar o comando de consola gerado pelo teu Katalon (pode exigir licença separada). Sem KRE, abre o `.prj` no Katalon Studio e carrega Play. Se estiver aberto ao mesmo tempo, atualiza/reabre o projeto para ler mudanças externas. Não coloques chaves de API na consola se não for necessário.

## Verificação desta versão

`python -m unittest -v` executa 13 testes unitários de estrutura, emparelhamento, preservação de fontes, XPath, criação de objetos, suites e integração do sincronizador (construção do comando/dependências). A interface foi iniciada em Xvfb e testada com uma captura Android simulada, edição/guarda e inserção Groovy. O JDB foi testado contra uma JVM Java local real: breakpoint e inspeção de variável. Não foi testado com JVM Katalon 11.5, telefone físico, nem a execução completa do sincronizador original (faltam os dois auxiliares). Não existe garantia de retrocompatibilidade total até executar os testes originais e os novos na versão do Katalon instalada. A criação com template real e o clone de fontes são a via de menor risco.

Referências para o formato nativo e runtime:
- https://github.com/katalon-studio-samples/skills/blob/main/skills/katalon-studio/SKILL.md
- https://docs.katalon.com/katalon-studio/docs/console-mode-execution.html
- https://docs.katalon.com/docs/katalon-studio/debug-a-test-case/debug-a-test-case-in-katalon-studio/
