# Histórico de versões

Este histórico foi recuperado dos 12 ZIPs distribuídos durante o desenvolvimento. Cada tag aponta para o snapshot importado da versão, acrescido de `.gitignore`. Não representa os commits intermédios originais, que não existiam como histórico Git disponível. As datas de commit são as datas de importação.

| Tag | Desenvolvimento |
| --- | --- |
| `v0.1.0` | Protótipo Android BDD Studio: ADB, hover, Gherkin e exportação Groovy. |
| `v0.2.0` | Editor Native Test Studio e estrutura nativa Katalon, criação/clonagem de projetos e objetos. |
| `v0.3.0` | Motor independente Java/Groovy/Cucumber com bridge Python e execução de Test Cases/Suites. |
| `v0.3.1` | Locators antigos, propriedades de objetos, imports compatíveis e seleção explícita de fontes. |
| `v0.3.2` | Imports automáticos LLM, TestNG e Windows reconhecidos; não implementa essas APIs. |
| `v0.4.0` | Separadores, menus de contexto, aliases Groovy, resolução recursiva de objetos, nomes semânticos e avisos React. |
| `v0.5.0` | Debugger JDI e Android Inspector sincronizado durante execução e pausas. |
| `v0.5.1` | Persistência, registo e confirmação de breakpoints. |
| `v0.5.2` | Configuração de execução independente do ficheiro aberto. |
| `v0.5.3` | Distinção explícita entre Run e Debug. |
| `v0.5.4` | Step Over independente da captura, diagnóstico de taps e XML de falha. |
| `v0.6.0` | Workspace dockável, layout persistente, diagnóstico Java/Groovy e painel Problems. |

## Documentação após v0.6.0

README consolidado, instruções Fedora e Git, histórico reconstruído e exclusões de artefactos locais. Nenhum código funcional alterado nesta etapa. Os testes SmartPantry anteriormente executados pelo utilizador passaram nos dois motores; a verificação de paridade continua a ser necessária para futuras alterações.

## Correção em desenvolvimento (feat/test-suite-lifecycle)

- Reconhece a anotação nativa `@SetupTestCase` em templates de suite com hooks vazios, mantendo a grafia `@SetUpTestCase` anteriormente aceite.
- Testes de regressão para os quatro hooks vazios, ordem dos casos e rejeição de hooks executáveis. Hooks com corpo continuam não suportados.
