# Native Test Studio — v0.4 MVP

Editor Python/Tkinter inspirado no IntelliJ. Trabalha diretamente nos ficheiros do projeto Katalon, mantendo a execução Android independente (Groovy JVM + Cucumber + ADB/XPath). Não requer KRE. As APIs ainda não suportadas não simulam sucessos. Esta versão não é uma substituição integral do runtime Katalon.

## Fedora

```bash
sudo dnf install android-tools python3 python3-pip python3-tkinter java-devel maven nodejs unzip
cd ~/Downloads
unzip -o katalon_native_studio_v04.zip -d native-v04
cd native-v04/katalon_native_studio
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python studio.py ~/Desktop/projetos/TAES/tests
```

A sincronização React utiliza o TypeScript instalado nas dependências do projeto React Native (não instala nem altera essas dependências). A execução Groovy utiliza a cache Maven da versão anterior. Pode reutilizar um ambiente virtual existente, desde que `Pillow` e `lxml` estejam instalados. Use `adb devices` para autorizar o telefone. Se houver apenas um dispositivo autorizado, o runner seleciona-o; vários dispositivos exigem seleção na UI ou `--serial`.

## Interface

- Projeto: abrir, novo, clonar, guardar, configurar React e gerar aliases sem React.
- Árvore: clique direito numa pasta → New → Directory, File, Groovy File, Gherkin Feature, Test Case ou Test Suite (consoante a pasta). Duplo clique num ficheiro abre o próprio ficheiro; `.tc` abre o XML, `Scripts/.../Script*.groovy` abre o código. Criar um Test Case gera o `.tc` e o script associado. Separadores permitem voltar a ficheiros abertos; há confirmação de gravação ao trocar de ficheiro com alterações.
- Toolbar: Run, Debug e Stop, sem comandos duplicados de projeto. F5 Run, F6 Debug. Ctrl+S guardar, Ctrl+F procurar, Ctrl+G linha. O runner verifica o alvo, estrutura necessária e compilação antes de executar; não é necessário um botão de validação. O inspector apresenta correspondências XPath na última captura automaticamente.
- Debug: clicar na margem do Groovy adiciona um breakpoint. Debug inicia uma JVM local com JDWP, liga automaticamente o JDB e envia os breakpoints. Resume/F9 continua, F7 Step Into, F8 Step Over, Locals mostra variáveis, Stack mostra a pilha. Comandos técnicos ficam na consola Debug. Duplo clique em linha de stack trace com nome Groovy único navega para a origem. O mapeamento de breakpoint usa a primeira classe declarada (ou o nome do script); classes internas/múltiplas classes no mesmo ficheiro podem exigir ajuste futuro. Breakpoints em linhas sem bytecode executável não são garantidos.
- Android Inspector: captura e hierarquia UIAutomator, hover, selecionar, copiar XPath, guardar `.rs`, ver alias quando resolvido, testar ações. A visualização não é streaming contínuo.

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

`python -m unittest discover -v` executa os testes Python/Java, incluindo parser TSX quando o TypeScript está disponível no ambiente de teste. Foram validados: resolução recursiva e ambiguidade em JVM, geração de nomes/aliases, preservação dos `.rs`, filtros e modo estrito, parser TSX real, UI em Xvfb e attach automático do debugger a Java com breakpoint/locais/resume. Não foi possível executar os Groovy gerados no Katalon 11.5 nem testar o telefone físico neste ambiente. A classe Groovy gerada usa APIs nativas documentadas, mas a retrocompatibilidade de execução deve ser confirmada localmente.
