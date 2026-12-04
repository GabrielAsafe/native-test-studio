# Android BDD Studio

Editor e inspetor Android em Python. Cria os passos de teste sem abrir Katalon, testa ações por ADB e exporta ficheiros Gherkin e Groovy para um projeto Katalon 11.x. Não precisa de Appium durante a inspeção. O Katalon continua a precisar do seu próprio ambiente mobile para executar os ficheiros exportados.

## Instalar (Linux / Ubuntu / Debian)

```bash
sudo apt install adb python3-venv python3-tk
cd android_bdd_studio
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
adb devices
python studio.py
```

Em Windows: instalar Python com Tcl/Tk, Android SDK Platform Tools no PATH e, se necessário, o driver USB do fabricante. Depois:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe studio.py
```

Em macOS: usar Python com Tk e instalar Android SDK Platform Tools. Usar os comandos Linux de criação do venv sem o `apt`.

Se o ADB não estiver no PATH: `python studio.py --adb /caminho/para/adb`.

Ativar Opções de programador e Depuração USB no telefone, conectar e aceitar o pedido de autorização. `adb devices` deve mostrar `device` (não `unauthorized`). Abrir a aplicação SmartPantry no dispositivo. Não executar uma sessão Appium/Katalon simultaneamente com a inspeção.

## Utilização

1. Abre um `.feature` ou cola o Gherkin no editor e clica **Ler passos**. O exemplo `US3.feature` abre por defeito.
2. Escolhe um dispositivo e clica **Ligar**. A captura e a hierarquia são renovadas periodicamente quando **Auto** está ligado. Se precisares de uma imagem estática, desliga **Auto** e usa **Atualizar ecrã**.
3. Passa o rato sobre o ecrã para ver o retângulo e os atributos `resource-id`, `text`, `content-desc` e classe. Clica para selecionar o elemento e preencher o XPath. Se o elemento clicável estiver por trás de um filho, usa o botão direito ou **Elemento pai** para alternar pelos elementos sobrepostos (ordenados pelo tamanho/profundidade). O primeiro elemento nem sempre é o botão.
4. Seleciona o passo Gherkin. Escolhe uma ação: `tap`, `set text`, `verify visible`, `verify absent`, `long press`, `scroll and tap`, `scroll down`, `scroll up`, `back`, `wait` ou `launch`. Para `launch`, o valor vazio usa o campo App ID. Para `wait`, introduz segundos. Para procurar texto, introduz o texto no campo Valor e clica **XPath por texto**. O XPath é editável.
5. **Adicionar** associa a ação ao passo sem a executar. **Gravar + executar** associa a ação e executa-a no dispositivo; a ação fica gravada mesmo se falhar, para poderes corrigir. **Executar ação** não grava. **Controlar por clique** permite clicar no telefone pela imagem, sem gravação automática. Se uma captura estiver em curso, espera que termine ou desativa Auto antes de executar a próxima ação.
6. Podes adicionar várias ações por passo, reordenar, remover ou substituir. **Testar passo** e **Testar cenário selecionado (ADB)** executam as ações já associadas, a partir do estado atual do telefone. Se houver Background, é executado antes do cenário (seleciona um passo de cenário, não de Background). Não existe reset automático nem isolamento dos dados.
7. Guarda o projeto em JSON. Os textos introduzidos ficam guardados em claro; não uses credenciais reais. **Abrir projeto** recupera associações. Passos com texto exatamente igual partilham a mesma implementação, tal como uma definição Cucumber. Se precisarem de ações diferentes, usa frases diferentes no Gherkin. Alterar a frase requer reconfigurar o passo.
8. Escolhe **Exportar Katalon** e uma pasta vazia. A exportação recusa passos sem ações, nomes inválidos e sobrescrita dos três ficheiros de saída.

### Exemplo SmartPantry

O ficheiro `US3.feature` contém o primeiro cenário da conversa. `US3-example.json` é uma configuração inicial baseada nos IDs fornecidos, **não validada no telefone**. Abre-a com **Abrir projeto**. O Given verifica `add-product-button` depois de abrir o app; se aparecer o seletor de perfil, adapta o Given (ou deixa o perfil selecionado antes de executar). Os locators do exemplo aceitam ID simples ou prefixado pelo package. O nome `produto1` deve ser substituído por um nome que não exista previamente; a inserção pode exigir campos adicionais. O Then verifica texto visível, não a persistência na base de dados.

## Exportação Katalon

```
Include/
  features/US3Generated.feature
  scripts/groovy/repo/US3Generated.groovy
KATALON_TEST_CASE.txt
```

Copia as duas pastas para a raiz do projeto Katalon. Cria um Test Case e cola o conteúdo de `KATALON_TEST_CASE.txt` no separador Script. Escolhe a execução Android com o dispositivo ligado. O primeiro passo deve incluir `launch` (ou uma sessão mobile deve já estar iniciada). Em cenários independentes, configura a inicialização em cada cenário ou em Background. Os passos usam `io.cucumber.java.en.*` e objetos `MobileTestObject` dinâmicos com XPath, sem Object Repository. As expressões regulares ancoradas tratam as frases literalmente, incluindo aspas e números. Se já existirem definições Cucumber com as mesmas frases (por exemplo US3.groovy), remove/move as antigas para fora do glue ou usa um projeto separado para evitar definições duplicadas/ambíguas. A classe gerada não sobrescreve a tua antiga por defeito.

## Limites desta versão

- Android apenas. A imagem é uma captura ADB, não streaming a 60 FPS. UIAutomator pode demorar vários segundos por hierarquia; animações podem causar dessincronização. Desliga Auto e atualiza quando a interface estabilizar.
- `testID` só pode ser obtido se estiver exposto na árvore de acessibilidade Android. O identificador mostrado é o `resource-id` real; um elemento sem ID pode ter texto/descrição ou nenhum locator estável. Não é possível obter IDs internos que a app não publica. Locators por índice são frágeis; confirma-os no ambiente de execução. Elementos WebView/Canvas/Unity podem não expor nós. Ecrãs protegidos podem aparecer pretos.
- O leitor Gherkin é um subconjunto: Feature, Scenario, Background, Given/When/Then/And/But, tags preservadas e variantes portuguesas comuns (inclui `# language: pt` no ficheiro). Não expande Scenario Outline, Examples, Rule, doc strings nem tabelas. Não gera automaticamente ações a partir do inglês: associa-as visualmente. Não há parâmetros reutilizáveis, condições ou lógica complexa no editor.
- A pré-execução ADB verifica nós presentes na hierarquia, não a visibilidade física perfeita; diferenças face a Appium/Katalon são possíveis. `verify absent` exporta `verifyElementNotExist`. A inserção de texto local é limitada a ASCII imprimível e depende da implementação do campo (limpeza tentativa via teclas). Unicode é suportado na geração Groovy; não na pré-execução ADB. Para campos difíceis usa o teclado do telefone e configura a ação para exportação.
- Não existe reset automático, gestão de credenciais, tratamento condicional de ecrãs, relatório Cucumber local nem execução simultânea de dispositivos. As ações alteram a app real; usa dados de teste.
- Capturas/XML são processados localmente e não são enviados para serviços externos. O XML temporário é removido do dispositivo após leitura, sempre que possível.
- O gerador usa APIs documentadas do Katalon; não foi compilado/executado dentro do Katalon neste ambiente. Testa o primeiro cenário antes de migrar o resto.

## Testes

```bash
python -m unittest -v
```

Testes unitários da seleção por coordenadas, geração de locators, parser, exportação, ações e dispositivo simulado. A interface Tk também foi inicializada num ecrã virtual. Não foi possível testar um telefone real nem Katalon neste ambiente.

Referências: https://developer.android.com/tools/adb e https://api-docs.katalon.com/com/kms/katalon/core/testobject/MobileTestObject.html
