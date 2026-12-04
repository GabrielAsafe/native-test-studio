# Native Test Studio — v0.6.0 (MVP)

IDE para desenvolver, executar e depurar testes Android de projetos Katalon nativos, sem depender da interface do Katalon nem de uma licença Katalon Runtime Engine (KRE) para as funcionalidades implementadas no motor independente. A interface em Python/Tkinter é inspirada no IntelliJ. O projeto usa Groovy e Cucumber reais na JVM e comunica com o Android através de ADB e XPath.

**Objetivo:** escrever os mesmos ficheiros `.groovy`, `.feature`, `.tc`, `.ts` e `.rs` no Native Test Studio e executá-los também no Katalon Studio. Os testes SmartPantry experimentados pelo utilizador passaram nos dois motores; isto não é uma certificação de compatibilidade integral. A versão v0.6 acrescenta docking e análise de código, sem alterar intencionalmente a execução da v0.5.4. APIs ainda não suportadas não devem simular sucesso.

## Índice

- [Instalação no Fedora](#1-instalação-no-fedora)
- [Primeira execução sem telefone](#2-primeira-execução-sem-telefone)
- [Abrir ou criar um projeto](#3-abrir-ou-criar-um-projeto)
- [Configurar o Android](#4-configurar-o-android)
- [Criar e executar testes](#5-criar-e-executar-testes)
- [Interface](#interface) e [workspace dockável](#workspace-dockável-06)
- [Análise de código](#análise-de-código-06)
- [Pipeline de debug](#pipeline-de-debug--test-case--feature--groovy--android)
- [Object Repository e aliases](#object-repository-e-aliases)
- [Sincronização automática](#sincronização-automática-opcional)
- [Execução pela linha de comandos](#execução-pela-linha-de-comandos)
- [Validação](#validação) e [diagnóstico de taps](#diagnóstico-de-taps-054)
- [Compatibilidade e limitações](#compatibilidade-e-limitações)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Git e desenvolvimento](#git-e-desenvolvimento)

## 1. Instalação no Fedora

### Dependências

| Dependência | Finalidade |
| --- | --- |
| Python 3 (3.10+ recomendado) | Interface, inspector e runner |
| Tkinter | Interface gráfica |
| Pillow e lxml | Captura do ecrã e pesquisa XPath |
| JDK 17 ou superior, com `javac` e `jdk.jdi` | Execução, compilação e debugger |
| Maven | Descarregar dependências JVM |
| ADB (`android-tools`) | Comunicação com o Android |
| Node.js + TypeScript do projeto React | Sincronização React Native (opcional) |
| Git | Controlo de versões |

```bash
sudo dnf install git python3 python3-pip python3-tkinter java-devel maven android-tools unzip
# Só necessário para a sincronização React Native:
sudo dnf install nodejs npm
```

Não é necessário instalar Appium, Groovy globalmente, JDB separado ou o KRE. `java-devel` deve fornecer um JDK completo, e não apenas um JRE. O código Java é compilado com `--release 17`; um JDK moderno compatível serve. Confirma que `java` e `javac` usam instalações coerentes. O Maven descarrega Groovy 4.0.33, Cucumber JVM 7.20.1 e Selenium API 4.27.0, conforme `runtime/pom.xml`. Na primeira execução é necessário acesso ao Maven Central (ou classpath local alternativo); os JARs são guardados em `~/.m2/repository`.

### Obter o código

Se recebeste o repositório Git em formato bundle, guarda o ficheiro em `~/Downloads` e executa:

```bash
mkdir -p ~/Desktop/projetos
cd ~/Desktop/projetos
git clone ~/Downloads/native-test-studio.bundle native-test-studio
cd native-test-studio
git log --oneline --graph --decorate
git status
```

O bundle contém o histórico e as tags, não apenas os ficheiros da última versão. Se já clonaste um repositório remoto, entra na pasta do clone em vez de executar o comando acima. Se só tens o ZIP da v0.6, extrai-o e entra na pasta que contém `studio.py` e `requirements.txt`; não cries um segundo diretório com o mesmo nome desnecessariamente. Para preservar o histórico Git, prefere o bundle.

### Ambiente Python

Na raiz do código da ferramenta, e não na raiz do projeto de testes:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Valida as ferramentas:

```bash
python --version
python -c "import tkinter, PIL, lxml; print('Python OK')"
java -version
javac -version
java --list-modules | grep '^jdk.jdi@'
mvn -version
adb version
git --version
```

Para confirmar Tkinter graficamente, `python -m tkinter` abre uma pequena janela. No Fedora não é preciso `python3-venv` nem `apt`. Nas sessões seguintes basta entrar na pasta da ferramenta e executar `source .venv/bin/activate`. Não é necessário atualizar o pip só porque existe um aviso de nova versão.

## 2. Primeira execução sem telefone

O projeto de demonstração permite confirmar a instalação sem depender de ADB, do Katalon ou da SmartPantry. Escolhe uma pasta de destino que ainda não exista.

```bash
python demo.py ~/Desktop/native-demo
python runner.py --project ~/Desktop/native-demo --target 'Test Suites/Smoke.ts'
```

O primeiro caso testa uma soma Groovy e o segundo testa Cucumber com três steps. A suite Smoke contém apenas esses dois casos. O caso `TC03_Android.tc` é um exemplo separado específico da SmartPantry, não faz parte da suite Smoke e exige a aplicação instalada e o estado de ecrã correto.

O runner deverá mostrar `=== PASS ... ===` para ambos os casos, um relatório `PASS` e código de saída 0. Se o Maven falhar, verifica a rede/cache e `mvn -version` antes de tentar os testes reais.

Abre a interface:

```bash
python studio.py ~/Desktop/native-demo
```

Para testar o debugger, segue [Smoke de debug sem telefone](#smoke-de-debug-sem-telefone).

## 3. Abrir ou criar um projeto

A ferramenta fica **fora** do projeto Katalon. O repositório Git deste Studio é independente do repositório dos testes. Não movas os teus Test Cases para dentro da pasta do Studio.

### Abrir projeto existente

```bash
python studio.py ~/Desktop/projetos/TAES/tests
```

Ou executa `python studio.py` e usa Projeto → Abrir projeto. Seleciona o diretório que contém exatamente um `.prj`. **As alterações são guardadas nos ficheiros originais**. Faz backup/commit dos testes antes de ativar a sincronização automática ou editar.

### Criar a partir de um template (recomendado para Katalon)

```bash
python studio.py --new ~/Desktop/projetos/TAES/tests-native \
    --template ~/Desktop/projetos/TAES/tests
python studio.py ~/Desktop/projetos/TAES/tests-native
```

O comando herda configurações, perfis, drivers, plugins e `Include/config` do template; gera outro `.prj` com nome/UUID/localização atualizados. O destino deve ser novo. Para criar uma cópia dos testes existentes, acrescenta `--clone` ao comando com um destino que ainda não exista:

```bash
python studio.py --new ~/Desktop/projetos/TAES/tests-native-clone \
    --template ~/Desktop/projetos/TAES/tests --clone
```

O clone não copia `.git`, `Reports`, `bin`, `Libs`, caches e outros artefactos gerados; verifica dependências personalizadas que possam estar nesses diretórios. Os links simbólicos internos são preservados; links de topo são excluídos. Configurações e perfis copiados podem conter credenciais, revê-os antes de publicar. Para um projeto novo sem template usa `python studio.py --new ~/Desktop/native-empty`; os metadados mínimos não estão certificados para todas as versões do Katalon. As mesmas opções estão no menu Projeto.

### Estrutura nativa

```text
tests/
├── tests.prj
├── Include/
│   ├── config/
│   ├── features/US3.feature
│   └── scripts/groovy/repo/US3.groovy
├── Keywords/
├── Object Repository/AutoReact/
├── Profiles/default.glbl
├── Scripts/TC18_US3/Script<timestamp>.groovy
├── Test Cases/TC18_US3.tc
├── Test Suites/
├── Test Listeners/
├── Reports/
└── settings/
```

É a estrutura normal do Katalon; existem outras pastas de dados e configuração. O runner lê esta estrutura. Validação estrutural opcional via CLI: `python studio.py ~/Desktop/projetos/TAES/tests --validate`.

## 4. Configurar o Android

1. No telefone Android, ativa as opções de programador e a depuração USB. Liga por cabo USB de dados, desbloqueia o ecrã e aceita a autorização RSA do computador.
2. No terminal executa `adb devices -l`. O telefone deve aparecer com estado `device`. Se aparecer `unauthorized`, aceita a autorização no telefone; se não aparecer, verifica cabo, modo USB e permissões/udev do Fedora. Não executes o Studio como root.
3. Se necessário, reinicia o servidor com `adb kill-server` e `adb start-server` e volta a executar `adb devices -l`. Isto interrompe outras sessões ADB ativas.
4. Instala a aplicação de teste no telefone pelo processo habitual do teu projeto. O Studio não compila o APK React Native. Para verificar um package instalado: `adb shell pm path com.simpdabelle.smartpantry` (substitui o package pela tua aplicação).
5. No painel Android, seleciona o dispositivo e liga a captura. Com um único dispositivo autorizado, o runner seleciona-o automaticamente; com vários, escolhe-o na UI ou passa `--serial ID_DO_DISPOSITIVO` na CLI. A captura acompanha o dispositivo efetivo usado pelo runner.

O inspector funciona também sem acesso ao código React Native. Node/TypeScript são necessários apenas para a sincronização de fontes. Se quiseres instalar um APK de teste que possuas, `adb install -r /caminho/app-debug.apk` instala/atualiza a app; verifica o dispositivo selecionado e a assinatura antes. Não é uma etapa obrigatória se a app já estiver instalada.

## 5. Criar e executar testes

### Criar um teste BDD

1. Clique direito em `Include/features` → New → Gherkin Feature. Guarda o cenário, por exemplo `Smoke.feature`.
2. Clique direito em `Include/scripts/groovy/repo` (cria a pasta se necessário) → New → Groovy File. Implementa os steps com `io.cucumber.java.en.Given`, `When`, `Then`, etc.
3. Clique direito em `Test Cases` → New → Test Case. Dá um nome sem extensão (por exemplo `TC01_Smoke`) e associa o `.feature`. A ferramenta gera o `.tc` e `Scripts/TC01_Smoke/Script<timestamp>.groovy`, com `CucumberKW.runFeatureFile(...)`.
4. Para criar uma suite, clique direito em `Test Suites` → New → Test Suite; seleciona os casos. São criados o `.ts` e o script de hooks. Revê a ordem no XML se necessário.
5. Seleciona o Test Case na configuração Run/Debug superior. Guarda com Ctrl+S e executa F5. Para debug, abre os steps Groovy, marca uma linha executável e usa F6 mantendo a configuração `.tc`.

Um Test Case sem feature associada começa com uma asserção que falha até ser implementado, para evitar um PASS vazio. Uma classe de steps não é um script autónomo; o Cucumber chama os seus métodos. Para um script Groovy autónomo, usa o menu de contexto Run, com dependências explícitas quando necessário. O script associado a um `.tc` é resolvido automaticamente ao executar. Abrir um `.tc` no editor mostra o XML, não muda o seu conteúdo.

### Executar no Katalon Studio

Guarda os ficheiros e abre o mesmo `.prj` no Katalon, ou atualiza/reabre o projeto se já estiver aberto. Seleciona o Test Case ou Suite e corre em Android com o mesmo dispositivo. Não há exportação/conversão obrigatória. Os aliases portáteis utilizam APIs originais do Katalon. Mantém as classes Java de compatibilidade do Studio fora do projeto Katalon para não colidirem com as bibliotecas originais. A execução no Katalon serve para validar paridade com o seu runtime real.

## Interface

- Projeto: abrir, novo, clonar, guardar, configurar React e gerar aliases sem React.
- Árvore: clique direito numa pasta → New → Directory, File, Groovy File, Gherkin Feature, Test Case ou Test Suite (consoante a pasta). Duplo clique num ficheiro abre o próprio ficheiro; `.tc` abre o XML, `Scripts/.../Script*.groovy` abre o código. Criar um Test Case gera o `.tc` e o script associado. Separadores permitem voltar a ficheiros abertos; há confirmação de gravação ao trocar de ficheiro com alterações.
- Toolbar: seletor Configuração Run/Debug com caminho relativo completo do Test Case, Suite ou Feature, Run, Debug e Stop, sem comandos duplicados de projeto. F5 Run, F6 Debug. Os botões incluem os atalhos e a barra e consola identificam explicitamente o modo RUN ou DEBUG. RUN ignora os breakpoints, mesmo se guardados. O runner regista o modo e guarda-o no summary.json. Ctrl+S guardar, Ctrl+F procurar, Ctrl+G linha. O runner verifica o alvo, estrutura necessária e compilação antes de executar; não é necessário um botão de validação. O inspector apresenta correspondências XPath na última captura automaticamente.
- Debug: clicar na margem do Groovy adiciona um breakpoint. Debug do Test Case inicia uma JVM local com JDWP e liga automaticamente o novo controlador JDI (`runtime/debug/DebugController.java`). Não é necessário iniciar JDB. O controlador regista breakpoints antes de retomar a JVM e emite eventos estruturados ao editor. Quando para, o editor navega para o ficheiro Groovy e marca a linha atual. Os separadores Variables e Frames mostram variáveis locais/campos acessíveis e pilha. Objetos são identificados por tipo e referência, sem executar `toString()` do teste. O mapeamento usa o package e os metadados SourceFile da JVM, incluindo classes/closures geradas, em vez de inferir o nome pela primeira declaração class. Os breakpoints são guardados por projeto em ~/.config/native-test-studio/breakpoints (ou XDG_CONFIG_HOME). Debug sem breakpoints não arranca. A JVM só é retomada após confirmar o número de registos. Breakpoints guardam números de linha; revê-os após alterar o código. Breakpoints sem bytecode são avisados quando não ligados; uma linha ligada pode não ser atingida. O código fica em modo leitura durante a execução para manter a correspondência entre fonte e bytecode.
- Android Inspector: captura e hierarquia UIAutomator, hover com tooltip do testID/resource-id, seleção, cópia XPath, alias e criação `.rs`. Durante Run/Debug usa o mesmo dispositivo do runtime e atualiza o ecrã automaticamente. Durante um breakpoint, tenta capturar imagem e hierarquia coerentes e fixa essa captura para inspeção. Capturar permite atualizar manualmente; Resume/Step reativam a captura. Imagem e hierarquia são obtidas por ADB, não por streaming de vídeo.

## Workspace dockável (0.6)

- A disposição inicial mantém o telefone no painel direito, com altura independente da consola inferior. Redimensionar a consola por meio da divisória central não altera o tamanho da captura. Se moveres o Android para o mesmo grupo vertical da consola, ambos passam naturalmente a partilhar o espaço desse grupo.
- Projeto, Editor, Android, Elementos, Console, Variables, Frames e Problems são painéis em separadores. Arrasta um separador para outro grupo de separadores, ou para a margem esquerda/direita/superior/inferior ou centro. Também podes clicar com o botão direito sobre um separador → **Ancorar em** e escolher uma das cinco zonas. As divisórias entre zonas permitem redimensioná-las.
- Duplo clique no separador maximiza ou restaura o grupo. Botão direito → Recolher painel esconde o painel; o menu **View** volta a mostrá-lo. View → Repor disposição restaura o layout de origem.
- A disposição é guardada quando fechas ou trocas de projeto, em `~/.config/native-test-studio/layouts` (ou `XDG_CONFIG_HOME`), sem alterar ficheiros do projeto. Os ficheiros de código continuam em separadores dentro do painel Editor. Não existem janelas flutuantes fora da janela principal nem divisões arbitrariamente aninhadas nesta versão.
- A imagem e o hover estão no painel Android. XPath, ID, alias, guardar `.rs` e Testar ação estão no painel Elementos, que podes ancorar onde quiseres.

## Análise de código (0.6)

Por omissão, a análise é agendada aproximadamente 900 ms após a última edição. Utiliza uma cópia temporária do editor, incluindo alterações não guardadas, e corre em segundo plano; as fontes no disco não são alteradas. A análise pode demorar conforme a dimensão do projeto. A compilação normal de Run/Debug permanece igual à da v0.5.4. O painel Problems lista erros e avisos com ficheiro e linha; duplo clique navega até à linha. As linhas são também sublinhadas no editor. Abre o painel com View → Problems ou **Code → Verificar código (Ctrl+Alt+I)**. Code → Análise automática e Code → Verificar tipos Groovy (avisos) permitem desligar os respetivos passos.

- Java: `javac --release 17 -proc:none` verifica sintaxe, tipos, argumentos e retornos. Os `.java` das pastas de fontes habituais são incluídos, assim como os da pasta do ficheiro Java atual. O classpath inclui o JDK, a API de compatibilidade e as dependências Maven quando previamente carregadas pela análise Groovy ou configuradas através de `NATIVE_ANALYSIS_CLASSPATH`. Não é um importador de projetos Maven/Gradle Java completos; a compilação conjunta Java/Groovy não está implementada.
- Groovy: o compilador Groovy normal verifica sintaxe e resolução. O segundo passo utiliza `TypeChecked` só numa compilação de análise, sem modificar os testes ou forçar compilação estática durante a execução. Um visitante AST procura chamadas resolvíveis a métodos `void` usadas em condições, atribuições, argumentos ou retornos. Avisos de tipagem são consultivos: Groovy permite chamadas dinâmicas que um verificador estático não consegue resolver. Não são uma garantia de segurança de tipos em todos os caminhos de execução.
- A análise Groovy utiliza os JARs já descarregados pelo runner através do Maven offline. Se ainda não existirem, corre um teste normal primeiro. Sem os JARs ou se a análise falhar, Problems apresenta o estado de indisponibilidade, em vez de apresentar sucesso. É possível fornecer um classpath com `NATIVE_ANALYSIS_CLASSPATH`.
- Validação no Fedora (sem dispositivo): `NATIVE_GROOVY_TEST=1 python -m unittest -v test_docking_analysis.CompilerTests.test_real_groovy_type_and_void_advisory`. O teste exercita o compilador real, incluindo `if (tap())` quando `tap` devolve `void` e um argumento incompatível. As verificações Java, de interface e do parser de diagnósticos não precisam dos JARs Groovy.
- CLI de diagnóstico: `python analysis_engine.py --project ~/Desktop/projetos/TAES/tests --file Include/scripts/groovy/repo/US3.groovy`. Produz JSON com os diagnósticos; `--no-types` desativa a verificação de tipos adicional.

## Pipeline de debug — Test Case → Feature → Groovy → Android

1. Liga o telefone por USB com depuração USB autorizada (`adb devices`). Um único dispositivo é ligado automaticamente; com vários, seleciona o dispositivo na lista. O runtime comunica à UI o dispositivo efetivo para evitar inspecionar outro telefone.
2. Abre `Include/scripts/groovy/repo/US3.groovy` e coloca um breakpoint na margem de uma linha executável, por exemplo `tap('add-product-button')`. Guarda. Não é necessário executar diretamente a classe de steps.
3. Escolhe `Test Cases/TC18_US3.tc` no seletor Configuração Run/Debug e pressiona F6 (ou clique direito no `.tc` → Debug). A configuração fica independente do separador aberto: podes voltar ao Groovy e pressionar F6 sem perder o alvo. A seleção de um `.tc`/`.ts` na árvore com rato ou teclado também escolhe essa configuração; abrir outros ficheiros não muda o alvo. Para um Groovy autónomo, usa Run/Debug no menu de contexto. Classes de steps reconhecidas pelas anotações Cucumber não podem ser selecionadas como scripts autónomos. O runner compila os Groovy partilhados e o script do Test Case; o Cucumber chama os steps normalmente. O debugger liga à JVM antes de ela executar o script, regista os breakpoints e continua automaticamente.
4. Quando a JVM atingir um breakpoint, o ficheiro original é aberto, a linha atual fica azul e a barra indica `Pausado`. A linha marcada representa a próxima instrução/posição de bytecode, não uma ação já executada. A captura continua a ser atualizada até obter a imagem/hierarquia do estado pausado.
5. Passa o rato sobre o ecrã Android: o contorno verde e o tooltip mostram o `resource-id` real (normalmente o testID React Native no Android). Clica para fixar os atributos, XPath e alias do elemento. O inspector não envia taps manuais durante Run/Debug, mesmo se o modo de controlo estava ativo. O telefone físico continua independente da JVM; evita interagir com ele enquanto depuras para não modificar o estado esperado.
6. F8 (Step Over) executa a linha/chamada e para na próxima linha disponível no código do utilizador. F7 (Step Into) entra numa função do utilizador. Shift+F8 (Step Out) sai do método. F9 (Resume) continua até ao próximo breakpoint ou fim. A captura tenta estabilizar até 8 segundos, mas Step/Resume não espera pela hierarquia e nunca fica bloqueado por ela. Se o hover ainda não estiver disponível, aguarda pela captura ou usa Capturar antes de avançar. Os botões de debug ficam desativados enquanto a JVM corre. Os separadores Variables e Frames são preenchidos automaticamente a cada pausa. Stop termina a sessão.

A captura de ecrã é feita independentemente da hierarquia, por polling ADB (intervalo alvo de 450 ms, sujeito à velocidade do dispositivo). A hierarquia é mais lenta. O inspector tenta obtê-la periodicamente quando não há uma ação Mobile em curso; Linux usa lock entre processos por dispositivo para evitar dumps concorrentes. Antes/depois do dump são comparados dois screenshots; se mudarem, o hover fica indisponível e tenta novamente. Ao obter uma captura estável num breakpoint, fixa imagem e XML. Em ecrãs com animações permanentes, teclado a piscar ou overlays, o hover pode ficar temporariamente indisponível — não apresentamos IDs de uma captura antiga como se fossem atuais. Capturar força nova leitura. A igualdade de imagens não prova que o estado interno da aplicação seja o mesmo. O contorno laranja identifica a ação Mobile em curso apenas quando o XPath corresponde univocamente à hierarquia atual. A barra mostra a última ação e o resultado; ações muito rápidas podem acontecer entre dois frames.

O controlador JDI está separado do runtime; não altera `.groovy`, `.feature`, `.tc` nem `.ts` e não altera as bibliotecas do Katalon. O stepping segue linhas executáveis na JVM, podendo saltar linhas em branco ou várias instruções na mesma linha, e exclui bibliotecas internas para privilegiar código do utilizador. O debug atual suporta um único Test Case/feature/script por sessão; suites com vários cases continuam disponíveis em Run.

### Smoke de debug sem telefone

```bash
python demo.py ~/Desktop/native-debug-demo
python studio.py ~/Desktop/native-debug-demo
```

Abre `Include/scripts/groovy/repo/Smoke.groovy`, coloca um breakpoint na linha `total += value` e depura `Test Cases/TC02_Cucumber.tc`. Quando parar, F8 deve executar a soma; Variables deve permitir observar `value` e `this.total`. Este smoke usa Groovy/Cucumber reais no Fedora; é independente de ADB. Para a US3, segue o fluxo anterior com o telefone conectado. Se não parar, consulta as mensagens `[Debug] Breakpoint registado`, `Breakpoint confirmado`, `Breakpoint confirmado mas não atingido` ou `Aviso: breakpoint não atingível`. Registado significa que o controlador recebeu a intenção; confirmado significa que encontrou bytecode para a linha. Só `breakpoint · ...` demonstra que o teste parou. Os avisos React completos ficam no relatório e durante Run/Debug é impressa apenas a síntese, salvo bloqueio por modo estrito.

## Object Repository e aliases

O runner lê `.rs` em qualquer profundidade, com caminho canónico, prefixo `Object Repository/` e extensão `.rs` opcionais. Um nome curto só faz fallback para procura recursiva quando o caminho direto não existe; mais de uma correspondência dá erro com os caminhos candidatos. A consola mostra o caminho e XPath efetivos. Não muda o significado de um XPath fornecido. `locator`/`locatorStrategy` e `mobileLocator`/`mobileLocatorStrategy` são reconhecidos; outros formatos de objeto/estratégias não são automaticamente suportados.

Para código portátil use a classe Groovy gerada, **não** a extensão nativa de `findTestObject` por nome curto:

```groovy
import static nativeobjects.Objects.obj
import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords as Mobile

Mobile.tap(obj('button_adicionar_produto'), 10)
Mobile.verifyElementVisible(obj('text_a_minha_despensa'), 10)
```

Os nomes acima são exemplos; consulte os aliases efetivamente gerados. O método `obj()` resolve o alias e chama `findTestObject(caminhoCompleto, params)` do Katalon. Não precisa do Python ao executar no Katalon. Inclua no controlo de versões `Include/scripts/groovy/nativeobjects/Objects.groovy`, `Include/config/native-object-aliases.json` e os `.rs` relevantes. Não edite manualmente o ficheiro Groovy marcado como gerado. Nomes repetidos são ambíguos, nunca escolhidos arbitrariamente; use `obj('inventory_screen/button_guardar')` quando único ou o caminho completo. `obj('Object Repository/caminho/objeto')` é explícito. Clique direito num `.rs` → Copy Groovy alias copia a expressão qualificada. O menu Projeto → Gerar aliases do repositório não requer React.

## Sincronização automática (opcional)

Ao abrir um projeto com `../code/mobile`, o Studio propõe configurar React automaticamente. Para outros layouts, Projeto → Configurar React / avisos. Se ativada, a sincronização acontece ao abrir, ao detetar alterações de fontes/objetos (sondagem de 5 s quando não há edição suja/execução) e antes de Run/Debug. O runner CLI também usa a configuração. Desative-a para trabalhar exclusivamente com os `.rs` existentes. O package Android pode ser explícito ou inferido de `app.json` ou Gradle estático. Configuração local em `.native-studio.json` (pode conter caminhos absolutos; não é necessária ao Katalon).

O gerador novo `object_sync.py` usa a AST TypeScript: `Text` → `text_a_minha_despensa`, `Pressable`/`Button`/handlers clicáveis → `button_adicionar_produto`, `TextInput` → `input_nome_do_produto`. Nome baseado no label, título, texto, placeholder, testID ou tag, por esta ordem. Prefere `resource-id` quando existe testID estático; sem ID, usa accessibilityLabel quando disponível, texto para Text e placeholder para input. Sem um locator adequado não inventa um. Os nomes semânticos tornam-se também aliases; testIDs originais continuam disponíveis como aliases se forem únicos. Objetos novos em `Object Repository/AutoReact/<ecrã>/<nome>.rs`. Quando um locator equivalente e único já existe no ecrã, reutiliza-o e acrescenta um alias; não renomeia nem apaga objetos antigos. Colisões recebem aviso e, quando possível, sufixo determinístico. Não altera TSX nem gera código de negócio. O sincronizador original está preservado em `integrations/sync_katalon_objects.py`; o gerador novo não precisa dos auxiliares ausentes. Para complementar variantes estáticas do parser original, selecione `tsx_inventory.cjs` em Configurar React (opcional). A associação é por fonte, linha e tag inequívocas; componentes dinâmicos continuam a exigir revisão.

Warnings: `CLICKABLE_MISSING_TESTID`, `CLICKABLE_DYNAMIC_TESTID`, `NAME_COLLISION`, `AMBIGUOUS_XPATH` (captura opcional). `PARSE_ERROR` bloqueia a geração. Filtre por glob de ficheiro (ex. `src/components/legacy/**`) e/ou código. Filtros suprimem apenas avisos, não excluem objetos nem escondem erros de parser. Modo estrito bloqueia escrita quando há avisos não filtrados; no modo normal os avisos não bloqueiam. O relatório JSON conserva avisos filtrados e ativos com ficheiro e linha. A análise estática não consegue inferir todos os componentes personalizados, spreads, traduções ou valores em runtime. IDs dinâmicos não resolvidos são avisados, não adivinhados. XPaths só ficam comprovados para os estados do telefone efetivamente inspecionados.

CLI independente:

```bash
python object_sync.py --project ~/Desktop/projetos/TAES/tests --react ~/Desktop/projetos/TAES/code/mobile --preview
python object_sync.py --project ~/Desktop/projetos/TAES/tests --react ~/Desktop/projetos/TAES/code/mobile --package com.simpdabelle.smartpantry --exclude 'src/components/legacy/**' --ignore CLICKABLE_DYNAMIC_TESTID
python object_sync.py --project ~/Desktop/projetos/TAES/tests --aliases-only
```

Opções adicionais: `--strict`, `--ui-xml /tmp/hierarchy.xml` (repetível), `--tsx-parser /path/tsx_inventory.cjs`. A captura com zero resultados não prova que o objeto não exista noutro ecrã. Relatório: `Reports/NativeStudio/react-sync.json`.

## Execução pela linha de comandos

```bash
python runner.py --project ~/Desktop/projetos/TAES/tests --target 'Test Cases/TC18_US3.tc'
python runner.py --project ~/Desktop/projetos/TAES/tests --target 'Test Suites/NomeDaSuite.ts' # substitui pelo nome real
```

Para fontes explícitas: `--source Include/scripts/groovy/repo/US3.groovy` (repetível). A classe de aliases é acrescentada automaticamente quando existe. Ficheiros Groovy que só definem classes Cucumber devem ser executados via `.feature` ou `.tc` associado, não como scripts main. Os limites do runtime permanecem: não suporta todos os keywords, perfis, listeners, hooks executáveis de suite ou data binding. Alguns steps vazios podem passar pelo comportamento normal do Cucumber; o resultado não demonstra que o teste tenha sido implementado. Consulta [README-v0.3.2.md](README-v0.3.2.md) para a arquitetura anterior.

## Validação

```bash
python -m unittest discover -v
# Teste da UI em Linux sem desktop (opcional):
sudo dnf install xorg-x11-server-Xvfb xorg-x11-xauth
xvfb-run -a python -m unittest test_studio_ui -v
```

Os testes abrangem a API de compatibilidade anterior, o parser e aliases, a seleção do Test Case, a associação de fonte, a captura coerente e rejeição de hierarquias antigas. Um teste de integração usa uma JVM Java real com JDWP + JDI, breakpoint antes de `Mobile.tap`, bridge Python/ADB simulado, Step Over, nova imagem e novo testID, Step Into, Step Out e variáveis. A UI é testada separadamente com um dispositivo e eventos simulados. A compilação completa Groovy/Cucumber não foi possível neste ambiente por falta dos JARs e acesso ao Maven Central. O teste de integração Java não substitui a validação real da US3 no Fedora; o smoke Groovy/Cucumber e o telefone físico devem ser validados localmente. As limitações de compatibilidade do Katalon permanecem documentadas em README-v0.3.2.md e README-v0.4.md.

### Smoke opcional com Groovy e Cucumber reais

No Fedora, depois de instalar dependências e executar pelo menos uma vez o Maven:

```bash
NATIVE_GROOVY_TEST=1 python -m unittest -v test_groovy_debug
```

Este teste cria um projeto temporário, executa o `.tc` que chama a feature, regista um breakpoint em `Smoke.groovy` e confirma a pausa antes de retomar. Não seleciona nem controla um dispositivo real. Requer Maven/JDK e os JARs Groovy/Cucumber; alternativamente definir `NATIVE_TEST_CLASSPATH`. Este teste é opt-in e não foi executado no ambiente de desenvolvimento desta correção (JARs não disponíveis). Os testes com JVM Java real continuam a ser executados normalmente.

## Diagnóstico de taps (0.5.4)

F8 executa a instrução atual mesmo quando a captura ainda está a atualizar; a consola informa se a hierarquia está pendente. Um breakpoint para antes da linha. `[Mobile] tap` significa entrada no keyword, `[TAP]` identifica o resultado da pesquisa, `[ADB TAP] Enviar` indica a tentativa de envio e `[ADB TAP] Comando concluído` confirma apenas o retorno do comando ADB, não a reação da aplicação. Um XPath inexistente ou ambíguo nunca gera um tap. O relatório guarda a hierarquia efetivamente pesquisada em `lookup-*/hierarchy.xml`, `lookup.json` e, quando possível, uma captura posterior `screen.png` (pode já ter mudado). Estes ficheiros podem conter dados do ecrã; não partilhar sem rever. O projeto Katalon não necessita de alterações.

## Compatibilidade e limitações

| Área | Estado da v0.6 |
| --- | --- |
| Groovy e Cucumber | JVM real; execução de scripts, Test Cases, features e suites simples |
| Mobile | `tap`, `tapAndHold`, `setText`, `clearText`, `getText`, `getAttribute`, `verifyElementVisible/NotVisible`, `verifyElementExist/NotExist`, `waitForElementPresent/Visible`, `swipe`, `pressBack`, `hideKeyboard`, `getDeviceHeight/Width`, `delay`, `startExistingApplication`, `closeApplication` |
| TestObject | XPath e estratégias suportadas pela implementação; locators novos/legados, `.rs` em subpastas, parâmetros simples, aliases |
| FailureHandling | `STOP_ON_FAILURE`, `CONTINUE_ON_FAILURE`, `OPTIONAL`; `CONTINUE_ON_FAILURE` marca falha e permite continuar |
| Test Suites | Sequenciais; JVM separada por caso; aceita templates Katalon com hooks vazios (`@SetupTestCase`, `@SetUp`, `@TearDown`, `@TearDownTestCase`); sem hooks executáveis, reruns, data binding ou driver reuse |
| Debug | JDI/JDWP em localhost; um caso/feature/script por sessão; breakpoints em Groovy |
| Análise | Java real, análise Groovy adicional consultiva; sem importação completa de build Java/Groovy Maven/Gradle |
| APIs não suportadas | WebUI, WS, Windows, LLM, TestNG, TestData, checkpoints, execução de TestCaseFactory, perfis/GlobalVariable, listeners, CustomKeywords dinâmicos, Appium direto e iOS; alguns imports são apenas classes de compatibilidade |

A existência de um import não significa que todos os seus métodos funcionam. Os testes de Android são implementados com ADB/UIAutomator e não Appium: existência/visibilidade são aproximações baseadas no XML e bounds; o input de texto limita-se a ASCII imprimível e depende do IME. Os locators duplicados são recusados para evitar ações arbitrárias. Não se garante equivalência de todos os overloads, tempos, estados de lifecycle ou tratamento de erros. O debugger de Java usa código compilado, não um interpretador linha a linha; a captura Android usa polling, não vídeo fluido. A cobertura de TypeScript estático é limitada por valores dinâmicos.

O teste real da US3 no Fedora foi confirmado pelo utilizador na versão anterior à v0.6. O verificador Groovy real e a regressão completa com telefone na v0.6 devem ser repetidos localmente. Não interpretes um step vazio que passou como validação funcional.

## Resolução de problemas

| Sintoma | O que verificar |
| --- | --- |
| `requirements.txt` não encontrado | `pwd` e `ls`; entra na pasta que contém `studio.py` e `requirements.txt`. |
| `ModuleNotFoundError` | Ativa `.venv` e usa `python -m pip install -r requirements.txt`. |
| `mvn`/`javac` inexistente | Instala `maven` e `java-devel` com dnf, verifica PATH e versões. |
| Maven não resolve dependências | Confirma rede, cache Maven e proxy; corre Smoke; usa `--classpath` se tiveres um classpath completo local. |
| `unable to resolve class` | Import não implementado ou dependência em falta. Não apagues imports para esconder incompatibilidades; usa o log e fontes explícitas se necessário. |
| `Classe sem main(String[])` | Estás a tentar correr uma classe de steps diretamente. Seleciona o `.tc` ou `.feature`. |
| Breakpoint não atingido | Confirma modo DEBUG, alvo correto, linha executável e mensagens registado/confirmado/pausado. |
| F8 não responde | O debugger precisa de estar pausado; verifica consola. A captura pendente não bloqueia F8 na v0.6. |
| Zero correspondências XPath | Confirma o ecrã e os atributos reais no inspector; analisa `lookup-*/hierarchy.xml`. |
| XPath ambíguo | Restringe a expressão ou adiciona testID estável na app. Nenhum tap deve ser enviado. |
| ADB sem dispositivo | Autoriza USB, verifica `adb devices -l` e seleciona o serial correto. |
| Hover indisponível | Aguarda por uma hierarquia coerente ou carrega em Capturar. Animações podem impedir a estabilização. |
| Sync React falha | Confirma raiz React e `node -p "require.resolve('typescript')"` executado nessa raiz. Usa o gestor de pacotes habitual da app para instalar dependências; não é necessário para executar Groovy. |
| Problems indica análise Groovy indisponível | Corre o Smoke primeiro para preencher a cache Maven ou configura `NATIVE_ANALYSIS_CLASSPATH`. |

## Estrutura do repositório

```text
native-test-studio/
├── studio.py              # Interface gráfica e integração do debugger
├── docking.py             # Workspace dockável e persistência de layout
├── analysis_engine.py     # Diagnósticos Java/Groovy
├── android.py             # ADB, XPath, screenshot e hierarquia
├── capture.py             # Consistência da captura
├── debug_protocol.py      # Protocolo e associação de breakpoints
├── runner.py              # Compilação e execução nativa
├── execution.py           # Seleção e resolução dos artefactos
├── project.py             # Operações sobre projetos Katalon
├── object_sync.py         # Gerador semântico, warnings e aliases
├── demo.py                # Projeto de demonstração
├── runtime/
│   ├── pom.xml            # Dependências JVM
│   ├── bridge.py          # Java → Python → ADB
│   ├── inspect_types.groovy
│   ├── debug/DebugController.java
│   └── src/               # API de compatibilidade Java + runner JVM
├── integrations/
│   ├── tsx_scan.cjs
│   └── sync_katalon_objects.py  # Sincronizador original preservado
├── test_*.py              # Testes de regressão
├── requirements.txt
├── README.md
├── CHANGELOG.md
└── .gitignore
```

Fluxo de execução: `.tc` → `Scripts/.../Script*.groovy` → Cucumber → steps Groovy → camada Java compatível → bridge Python → ADB → Android. Em Debug, JDI comunica os eventos de pausa e stepping à UI. A análise estática trabalha em cópias temporárias e não modifica a semântica de execução.

Relatórios dos testes são guardados na raiz do projeto Katalon, em `Reports/Native_*` (`summary.json`, imagens de falha e diagnósticos XPath). A sincronização escreve `Reports/NativeStudio/react-sync.json`. As capturas e XML podem conter dados do telefone; revê antes de partilhar. Os layouts e breakpoints são guardados localmente em `~/.config/native-test-studio/` ou `XDG_CONFIG_HOME`. Não é necessário versioná-los. A configuração `.native-studio.json` pode conter caminhos locais e deve ser revista antes de partilhar.

## Git e desenvolvimento

O histórico foi reconstruído a partir dos pacotes distribuídos, por ordem de versão. Os commits têm a data de importação, não datas históricas fictícias. Consulta [CHANGELOG.md](CHANGELOG.md) e `git tag --list`. A v0.6.0 identifica o snapshot original; o commit seguinte contém a documentação consolidada, sem mudanças funcionais. O bundle é um repositório Git transportável, não um ZIP de trabalho.

```bash
git log --oneline --graph --decorate --all
git status
git tag --list
```

Configura a tua identidade para os próximos commits (substitui pelos teus valores):

```bash
git config user.name "O teu nome"
git config user.email "O teu email"
```

Ciclo de desenvolvimento:

```bash
git switch -c feat/nova-funcionalidade
# Edita o código e corre os testes de regressão
python -m unittest discover -v
git status
git diff
git add studio.py # exemplo; seleciona os ficheiros realmente alterados
git diff --cached
git commit -m "feat: descreve a alteração"
```

Após revisão, integra a branch em `main` pelo processo habitual do repositório. As versões ficam marcadas com tags (por exemplo, `v0.6.1` para uma futura correção, quando existir). Para consultar uma versão sem alterar a tua árvore de trabalho atual: `git show v0.5.4:README.md`.

### Publicar num remoto (GitHub ou outro)

O bundle não foi publicado nem associado a uma conta remota. Cria um repositório vazio, de preferência privado até reveres o conteúdo e os direitos de distribuição. Não inicializes o remoto com README ou licença, porque já existe histórico local. Depois, na pasta clonada:

```bash
# O clone de um bundle normalmente cria origin a apontar para o bundle.
git remote -v
git remote set-url origin https://github.com/UTILIZADOR/native-test-studio.git
# Se não existir origin, usa git remote add origin URL em vez de set-url.
git push -u origin main
git push origin --tags
```

Substitui o URL pelo endereço real do repositório que criaste. Autentica-te pelo mecanismo habitual do fornecedor Git; não guardes tokens no código. Não uses `--force` para sobrepor históricos. Se o remoto já tem commits, revê o histórico antes de integrar.

### O que versionar

Versiona o código-fonte, documentação, testes e ficheiros de configuração de build necessários. O `.gitignore` exclui ambientes virtuais, caches, binários, relatórios e configuração local. O repo da ferramenta é separado do projeto TAES. No **repositório dos testes** versiona os `.feature`, `.groovy`, `.tc`, `.ts`, `.rs` e os aliases gerados se forem usados no Katalon. Não incluas screenshots, XML de diagnóstico, tokens ou credenciais. Não foi escolhida uma licença de distribuição neste projeto; não assumas licença MIT/GPL nem autorização para distribuir contribuições de terceiros sem a rever.

### Atualizar no futuro

Se já existe um remoto configurado, `git pull --ff-only` na branch `main`; para um novo bundle recebido, importa as alterações com `git fetch /caminho/novo.bundle main` e revê antes de `git merge --ff-only FETCH_HEAD`. Reativa `.venv`, executa `python -m pip install -r requirements.txt` se as dependências mudaram e volta a abrir o projeto de testes. Não substituas o teu projeto Katalon com os ficheiros da ferramenta.

Documentação histórica: [v0.2](README-v0.2.md), [v0.3.2](README-v0.3.2.md) e [v0.4](README-v0.4.md). Estes documentos descrevem versões anteriores; em caso de conflito, este README e o código da versão atual prevalecem.
