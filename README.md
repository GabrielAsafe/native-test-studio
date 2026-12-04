# Native Test Studio — v0.6 MVP

Editor Python/Tkinter inspirado no IntelliJ. Trabalha diretamente nos ficheiros do projeto Katalon, mantendo a execução Android independente (Groovy JVM + Cucumber + ADB/XPath). Não requer KRE. As APIs ainda não suportadas não simulam sucessos. Esta versão não é uma substituição integral do runtime Katalon.

## Fedora

```bash
sudo dnf install android-tools python3 python3-pip python3-tkinter java-devel maven nodejs unzip
cd ~/Downloads
unzip -o katalon_native_studio_v06.zip -d native-v06
cd native-v06/katalon_native_studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python studio.py ~/Desktop/projetos/TAES/tests
```

A sincronização React utiliza o TypeScript instalado nas dependências do projeto React Native (não instala nem altera essas dependências). A execução Groovy utiliza a cache Maven da versão anterior. Pode reutilizar um ambiente virtual existente, desde que `Pillow` e `lxml` estejam instalados. Use `adb devices` para autorizar o telefone. Se houver apenas um dispositivo autorizado, o runner seleciona-o; vários dispositivos exigem seleção na UI ou `--serial`.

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
6. F8 (Step Over) executa a linha/chamada e para na próxima linha disponível no código do utilizador. F7 (Step Into) entra numa função do utilizador. Shift+F8 (Step Out) sai do método. F9 (Resume) continua até ao próximo breakpoint ou fim. Step/Resume espera por uma captura com hierarquia coerente (até 8 segundos). Se não estabilizar, podes continuar ou pedir Capturar. Os botões de debug ficam desativados enquanto a JVM corre. Os separadores Variables e Frames são preenchidos automaticamente a cada pausa. Stop termina a sessão.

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

## Execução

```bash
python runner.py --project ~/Desktop/projetos/TAES/tests --target 'Test Cases/TC18_US3.tc'
python runner.py --project ~/Desktop/projetos/TAES/tests --target 'Test Suites/US3_test_suit.ts'
```

Para fontes explícitas: `--source Include/scripts/groovy/repo/US3.groovy` (repetível). A classe de aliases é acrescentada automaticamente quando existe. Ficheiros Groovy que só definem classes Cucumber devem ser executados via `.feature` ou `.tc` associado, não como scripts main. Os limites do runtime anterior permanecem: não suporta todos os keywords, perfis, listeners, hooks complexos ou data binding. Alguns steps vazios podem passar pelo comportamento normal do Cucumber; o resultado não demonstra que o teste tenha sido implementado. Consulte README-v0.3.2.md para a arquitetura anterior.

## Validação

```bash
python -m unittest discover -v
# Teste da UI em Linux sem desktop (opcional):
sudo dnf install xorg-x11-server-Xvfb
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
