# Native Test Studio — v0.3 MVP

Editor Python/Tkinter de projetos nativos Katalon, com motor Android independente, JVM Groovy e Cucumber-JVM. **Não precisa de KRE, API key nem da aplicação Katalon para as APIs suportadas.** Os testes permanecem em Groovy/Gherkin e não são traduzidos. A camada `com.kms.katalon.*` é uma implementação própria de um subconjunto, não as bibliotecas Katalon. Nunca copiar `runtime/src` para o projeto Katalon: isso criaria conflitos de classes. O Katalon continua a utilizar as bibliotecas originais quando abre os mesmos ficheiros.

## Fedora

```bash
sudo dnf install android-tools python3 python3-pip python3-tkinter java-devel maven unzip
cd katalon_native_studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
java -version
javac -version
mvn -version
adb devices
```

JDK 17+ (testado Java 21); se `java-devel` não resolver, escolhe o pacote OpenJDK devel disponível para a tua versão (`dnf search openjdk-devel`). O Maven resolve Groovy 4.0.33, Cucumber Java 7.20.1 e Selenium API 4.27.0 no primeiro run. Requer rede para obter JARs se não estiverem em `~/.m2`. Não requer servidor Appium. Podes usar `--classpath` com todos os JARs e dependências locais, separados por `:`.

## Primeiro teste, sem telefone

```bash
python demo.py ~/Desktop/native-demo
python runner.py --project ~/Desktop/native-demo --target 'Test Suites/Smoke.ts'
```

Cria um projeto novo com dois casos (Groovy puro e Cucumber). Espera dois PASS, mas consulta os logs: a execução Groovy/Cucumber com os JARs reais não foi testada no ambiente de entrega por indisponibilidade de Maven/rede. `TC03_Android` está fora da suite e só funciona com SmartPantry aberto no estado adequado e os IDs do exemplo presentes.

## Abrir ou criar projeto

```bash
python studio.py ~/Desktop/projetos/TAES/tests
# Ou clonar antes de experimentar (recomendado):
python studio.py --new ~/Desktop/projetos/TAES/tests-native --template ~/Desktop/projetos/TAES/tests --clone
python studio.py ~/Desktop/projetos/TAES/tests-native
```

A criação sem `--clone` usa apenas configurações/perfis do template. O editor guarda diretamente os `.groovy`, `.feature`, `.tc`, `.ts`, `.rs`. A compilação do motor ocorre num diretório temporário externo, não em `bin` do projeto. Relatórios novos ficam em `Reports/Native_*`.

## Run, Debug e Stop

Seleciona na árvore um `.tc`, `.ts`, `.feature` ou `.groovy` e pressiona **Run (F5)** ou botão direito → Run. O editor guarda o ficheiro atual antes de arrancar. A seleção na árvore prevalece sobre o ficheiro aberto. `Scripts/.../Script*.groovy` resolve para o `.tc` associado; `Test Suites/*.groovy` resolve para a suite. Para classes de steps sem `main`, executa o `.feature` ou o `.tc` que o referencia, não a classe isolada. Para script Groovy independente, usa um script com instruções no nível superior ou uma classe com `static void main(String[] args)` com o mesmo nome do ficheiro.

Escolhe o dispositivo autorizado no inspector. Um teste sem keywords Android pode correr sem dispositivo. A consola mostra compilação, keywords e resultado. O botão Stop envia SIGTERM ao grupo de processos (Linux), incluindo a JVM e os subprocessos Python/ADB. Não desfaz ações já realizadas no telefone. O inspector suspende atualização automática durante a execução; podes pedir uma captura manual quando a JVM estiver parada num breakpoint. Não executes ações manuais durante o teste.

### CLI

```bash
python runner.py --project ~/Desktop/native-demo --target 'Test Cases/TC01_Groovy.tc'
python runner.py --project ~/Desktop/native-demo --target 'Include/features/Smoke.feature'
python runner.py --project ~/Desktop/native-demo --target 'Test Suites/Smoke.ts'
python runner.py --project ~/Desktop/native-demo --target 'Test Cases/TC03_Android.tc' --serial SERIAL
```

`--fail-fast` interrompe a suite após o primeiro caso falhado; por omissão continua. `--glue repo,outro.pacote` permite escolher pacotes de steps, por omissão são inferidos dos packages de `Include/scripts/groovy` e `Keywords`. `--adb /caminho/adb` seleciona outro executável. Exit code 0 = PASS, 1 = FAIL, 130 = ABORTED (quando a interrupção é tratada pelo runner). `summary.json` contém resultado de cada caso, e Cucumber produz JSON próprio. Em falha de caso Android, tenta capturar PNG. Esses relatórios podem conter dados do ecrã; ficam locais.

### Debug JVM

1. Abre o `.groovy` e marca a linha de breakpoint clicando na margem; confirma o nome qualificado (`repo.US3` ou o nome `Script...` para script sem package).
2. Seleciona o `.tc` ou `.feature`, carrega **Debug (F6)** e indica 5005. A JVM arranca suspensa na porta loopback, após compilação.
3. Quando aparecer `Listening for transport dt_socket`, carrega JDB, indica 5005. No menu Executar/Debug escolhe Enviar breakpoints locais e Continuar.
4. Usa `next`, `step`, `locals`, `where`, `cont` no menu ou na consola com alvo JDB. O Groovy é dinâmico: pode entrar em código gerado pelo compilador; `locals` depende das tabelas de debug emitidas. Esta integração JDWP para Groovy precisa de validação local.

Equivalente em terminais separados:

```bash
python runner.py --project ~/Desktop/native-demo --target 'Test Cases/TC02_Cucumber.tc' --debug
jdb -attach 127.0.0.1:5005
# no jdb:
stop at repo.Smoke:8
cont
locals
next
```

Debug multi-caso ainda não suportado. Não expor a porta JDWP fora de localhost.

## Compatibilidade do MVP

- `Mobile.tap`, `tapAndHold`, `setText`, `clearText`, `getText`, `getAttribute`, `verifyElementVisible`, `verifyElementNotVisible`, `verifyElementExist`, `verifyElementNotExist`, `waitForElementPresent`, `waitForElementVisible`, `swipe`, `pressBack`, `hideKeyboard`, `getDeviceHeight/Width`, `delay`, `startExistingApplication`, `closeApplication` (a app iniciada por este processo).
- `MobileTestObject` com XPath, ID, accessibility e class; `findTestObject` lê `.rs` com `<locator>` e `<locatorStrategy>`; aceita parâmetros simples `${nome}` no XML. O XPath é avaliado no Python/lxml contra a árvore UIAutomator. `tap` calcula o centro; um XPath ambíguo falha.
- `KeywordUtil.logInfo`, `markWarning`, `markPassed`, `markFailed`, `markFailedAndStop`; `FailureHandling.STOP_ON_FAILURE`, `CONTINUE_ON_FAILURE`, `OPTIONAL`. `CONTINUE_ON_FAILURE` marca o processo como falhado mas continua o script. `OPTIONAL` devolve false nas verificações e regista aviso.
- `CucumberBuiltinKeywords.runFeatureFile` usa Cucumber JVM, incluindo Background, parâmetros `{string}`/`{int}`, Scenario Outline e hooks Cucumber suportados pelo motor original. Não é um parser improvisado. Compila as classes de `Include/scripts/groovy` e `Keywords`; código de outros testes com imports não suportados pode bloquear a compilação. Passos definidos mas vazios continuam a contar como executados, como no Cucumber original: escreve asserções reais.
- Suites `.ts` com `testCaseLink` e `isRun`; execução sequencial em processos JVM separados. Hooks de suite executáveis, reruns, data binding, driver reuse e listeners não suportados são recusados em vez de ignorados. Hooks vazios convencionais são aceites. Test case variables e `GlobalVariable`/execution profiles não são implementados. APIs WebUI, WS, Windows, MobileDriverFactory.getDriver(), Appium direto, iOS e CustomKeywords dinâmicos não são implementadas. Imports não suportados geram erros de compilação; não são removidos do código. 
- ADB não é Appium: visibilidade/existência são aproximadas pela árvore com bounds válidos; não distingue todos os estados offscreen. UIAutomator pode demorar segundos ou falhar em telas dinâmicas. Input text ASCII apenas; limpeza de texto e teclado dependem do dispositivo/IME, e `setText` verifica o resultado para evitar sucesso silencioso. Não garante equivalência de timing, lifecycle, erros e todos os overloads. Sem compatibilidade integral certificada.

## Inspector / React

Mantém o editor anterior, hover, screenshot, geração de `.rs`, inserção de Groovy, validação XPath e Sync React. O sincronizador original está em `integrations/sync_katalon_objects.py`. Para executar, seleciona o original no teu repositório, com `tsx_inventory.cjs` e `common_steps_codegen.py` adjacentes; não foram fornecidos. Usa Preview ou `--write`/`--write-common` conforme necessário. Ver `README-v0.2.md` para detalhes da interface anterior (comandos de execução antigos foram substituídos por este README).

## Verificação do MVP

```bash
python -m unittest -v
```

Testes incluem criação/clonagem de projetos, XPath, suite, reports, uma JVM Java real chamando a ponte Python e um ADB simulado. Não substituem a validação de Groovy e Cucumber reais nem de um telefone físico. Testa o demo no Fedora e depois o teu US3, idealmente numa cópia do projeto. Não instales a camada de compatibilidade no classpath do Katalon.

## Atualização 0.3.1 — diagnóstico de imports e seleção de fontes

- Suporta `ConditionType`, `TestObjectProperty`, `TestObject.addProperty()` (condições XPath indicadas abaixo), `MobileTestObject.MobileLocatorStrategy` legado e `@Keyword`.
- `Mobile.tap` e as verificações aceitam também um `TestObject` normal com propriedades ativas. São suportadas EQUALS, NOT_EQUAL, CONTAINS, NOT_CONTAIN, STARTS_WITH e ENDS_WITH; regex e expressões arbitrárias são rejeitadas. O XPath é tratado como um locator próprio, não combinado com outras propriedades.
- `MobileElementCommonHelper`: `tapAtPosition`, `tapAndHold` e `checkElement` têm implementação inicial. Os restantes métodos ainda não estão implementados.
- Os imports legados de Checkpoint, TestData, TestCase, WebUI, WS, DriverFactory, RequestObject, ResponseObject e GlobalVariable são reconhecidos para permitir compilar scripts que apenas os importam. Não constituem implementações dessas APIs. A invocação de métodos ausentes, de factories não suportadas ou o acesso a GlobalVariable inexistente falha explicitamente.
- O Run de um `.groovy` independente compila só o alvo por omissão. Classes de steps Cucumber sem `main` devem ser executadas através do Test Case ou da feature correspondente.
- Test Cases, suites e features continuam a compilar todas as fontes partilhadas por omissão para preservar hooks e steps comuns. Para isolar um teste, usa o menu de contexto **Run com fontes explícitas…** e seleciona os ficheiros Groovy que contêm todos os steps, hooks e dependências desse cenário. Ou usa `--source` repetidamente no CLI. A seleção é uma lista explícita, não uma resolução automática de dependências. Não excluas hooks necessários.
- O runner deixa de imprimir todo o classpath Maven nos logs.

Exemplo (ajusta o nome do ficheiro US3 ao que existe no projeto; adiciona outros `--source` para dependências):

```bash
python runner.py --project ~/Desktop/projetos/TAES/tests \
  --target 'Test Cases/TC18_US3.tc' \
  --source 'Include/scripts/groovy/repo/US3.groovy' \
  --serial SERIAL_DO_ADB
```

Não modifica o Groovy original do projeto. Ainda não foi possível validar Groovy/Cucumber com os JARs Maven nem executar no dispositivo físico neste ambiente. Os 26 testes automatizados locais passaram, incluindo a chamada Java → Python → ADB simulado com locators legados, propriedades e falhas explícitas de factories.

## Atualização 0.3.2 — imports automáticos de Test Case

- Reconhece os imports `LlmKeywords`, `TestNGBuiltinKeywords` e `WindowsBuiltinKeywords` observados no Katalon 11.5.
- São classes de compatibilidade de import, não implementações de LLM, TestNG ou Windows. A instanciação falha explicitamente; não existem keywords fictícios.
- O código Groovy dos testes não é modificado.
- Inclui teste de regressão que compila, carrega e verifica a falha explícita das três classes Java. A execução Groovy/Cucumber com os ficheiros reais do utilizador ainda necessita de validação.
