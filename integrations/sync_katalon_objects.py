#!/usr/bin/env python3
"""React Native TSX -> Katalon Mobile Object Repository + relatório.

Uso:
 python3 sync_katalon_objects.py --react ~/Desktop/projetos/TAES/code/mobile --katalon ~/Desktop/projetos/TAES/tests
 python3 sync_katalon_objects.py --react ... --katalon ... --write
 python3 sync_katalon_objects.py --react ... --katalon ... --write --ui-xml hierarchy.xml

Requer Node.js e TypeScript no node_modules do projeto React Native; não altera o React.
Por omissão faz PREVIEW e escreve apenas relatórios. --write cria objetos novos em AutoReact.
"""
import argparse
import collections
import csv
import datetime as dt
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import unicodedata
import uuid
import xml.etree.ElementTree as ET

from common_steps_codegen import generate as generate_common_steps

FOLDER = 'AutoReact'
INTERACTIVE = {'button', 'textbox', 'checkbox', 'slider'}


def slug(s):
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'[^a-zA-Z0-9_-]+', '-', s).strip('-_')
    return s[:100] or 'element'


def xlit(s):
    s = str(s)
    if "'" not in s:
        return "'" + s + "'"
    if '"' not in s:
        return '"' + s + '"'
    chunks = s.split("'")
    pieces = []
    for i, chunk in enumerate(chunks):
        if i:
            pieces.append('"\'"')
        if chunk:
            pieces.append("'" + chunk + "'")
    return 'concat(' + ', '.join(pieces) + ')'



def locator(kind, attrs, text, variant=None):
    ident = variant if variant is not None else attrs.get('testID', {}).get('value')
    if ident and (variant is not None or attrs.get('testID', {}).get('type') == 'static'):
        return f'//*[@resource-id={xlit(ident)}]', 'testID', 'alto'
    label = attrs.get('accessibilityLabel', {})
    if label.get('type') == 'static' and label.get('value'):
        return f'//*[@content-desc={xlit(label["value"])}]', 'accessibilityLabel', 'alto'
    if kind == 'text' and text and not re.search(r'\{[^}]+\}', text):
        return f'//*[@text={xlit(text)}]', 'texto', 'médio'
    hint = attrs.get('placeholder', {})
    if kind == 'textbox' and hint.get('type') == 'static' and hint.get('value'):
        return f'//*[@text={xlit(hint["value"])}]', 'placeholder', 'baixo'
    return '', 'sem_identificador', 'nenhum'


def make_mobile_rs(name, xpath, description):
    root = ET.Element('MobileElementEntity')
    ET.SubElement(root,'description').text = description
    ET.SubElement(root,'name').text = name
    ET.SubElement(root,'tag')
    ET.SubElement(root,'elementGuidId').text = str(uuid.uuid5(uuid.NAMESPACE_URL, FOLDER+'/'+name+':'+xpath))
    ET.SubElement(root,'locator').text = xpath
    ET.SubElement(root,'locatorStrategy').text = 'XPATH'
    ET.indent(root, space='  ')
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding='unicode') + '\n'


def inventory_from_ts(react, helper):
    proc = subprocess.run(['node',str(helper),str(react)], text=True, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f'Falhou o parser TypeScript (código {proc.returncode})')
    return json.loads(proc.stdout)


def find_refs(katalon):
    refs=[]
    regex=re.compile(r'findTestObject\(\s*[\'\"]([^\'\"]+)[\'\"]')
    for file in list(katalon.rglob('*.groovy')):
        if any(p in {'bin','Reports','build'} for p in file.parts):continue
        try: content=file.read_text(encoding='utf-8')
        except UnicodeError:continue
        for line,txt in enumerate(content.splitlines(),1):
            for match in regex.finditer(txt):
                refs.append({'referencia':match.group(1), 'ficheiro':str(file.relative_to(katalon)), 'linha':line})
    # Também identifica caminhos literais declarados em mapas BUTTONS (CommonSteps).
    for file in katalon.rglob('*.groovy'):
        if any(p in {'bin','Reports','build'} for p in file.parts): continue
        try: content=file.read_text(encoding='utf-8')
        except UnicodeError:continue
        for line,txt in enumerate(content.splitlines(),1):
            if txt.lstrip().startswith('//'): continue
            match=re.match(r'''\s*['\"]([^'\"]+)['\"]\s*:\s*['\"]([^'\"]+)['\"]''',txt)
            if match and ('BUTTONS' in content or 'OBJECTS' in content):
                refs.append({'referencia':match.group(2),'ficheiro':str(file.relative_to(katalon)),'linha':line,'origem_mapa':match.group(1)})
    return refs


def rs_paths(katalon):
    root=katalon/'Object Repository'
    return {p.relative_to(root).with_suffix('').as_posix() for p in root.rglob('*.rs')} if root.exists() else set()


def read_ui_xml(p):
    try:
        from lxml import etree
    except ImportError as exc:
        raise RuntimeError('Para --ui-xml instala lxml: python3 -m pip install lxml') from exc
    try:return etree.parse(str(p))
    except etree.XMLSyntaxError as exc:raise RuntimeError(f'XML Appium inválido em {p}: {exc}') from exc


def main():
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--react',required=True,type=Path,help='raiz do projeto Expo/React Native (inclui src e node_modules)')
    ap.add_argument('--katalon',required=True,type=Path,help='raiz do projeto Katalon (inclui Object Repository)')
    ap.add_argument('--write',action='store_true',help='gerar/atualizar apenas objetos da pasta AutoReact')
    ap.add_argument('--ui-xml',action='append',type=Path,default=[],help='hierarquia XML obtida de Appium ou uiautomator; pode repetir')
    ap.add_argument('--report',type=Path,default=None,help='pasta para relatórios (default: <katalon>/Reports/ReactObjects)')
    ap.add_argument('--log',type=Path,default=None,help='log de execução Katalon para diagnóstico adicional')
    ap.add_argument('--aliases',type=Path,default=None,help='JSON com aliases Gherkin -> testID/label/screen (por omissão common_aliases.json no pacote)')
    ap.add_argument('--write-common',action='store_true',help='escrever CommonSteps.groovy com os objetos AutoReact; requer --write')
    ap.add_argument('--common-out',type=Path,default=None,help='destino explícito para CommonSteps.groovy (se omitido deteta a classe existente)')
    args=ap.parse_args()
    if args.write_common and not args.write:
        ap.error('--write-common requer --write para garantir que os objetos referenciados são realmente criados')
    react=args.react.expanduser().resolve()
    katalon=args.katalon.expanduser().resolve()
    if not (react/'src').exists():ap.error(f'Não existe {react}/src')
    if not (katalon/'Object Repository').exists():ap.error(f'Não existe {katalon}/Object Repository')
    helper=Path(__file__).with_name('tsx_inventory.cjs')
    if not helper.is_file():ap.error(f'Coloca tsx_inventory.cjs ao lado deste script: {helper}')
    invent=inventory_from_ts(react,helper)
    pages=[(p,read_ui_xml(p.expanduser().resolve())) for p in args.ui_xml]
    report=(args.report or katalon/'Reports'/'ReactObjects').expanduser().resolve()
    report.mkdir(parents=True,exist_ok=True)
    targetroot=katalon/'Object Repository'/FOLDER
    initial=rs_paths(katalon)
    generated=[]; rows=[]; collisions=collections.defaultdict(list)
    for el in invent['elements']:
        kind=el['kind']; attrs=el['attrs']
        variants=el.get('variants') or [None]
        # Uma tag com um testID variável num map de opções gera um objeto por opção.
        for var in variants:
            is_variant=var is not None
            testid=var['value'] if is_variant else attrs.get('testID',{}).get('value','')
            xp, basis, confidence=locator(kind,attrs,el['text'],testid if is_variant else None)
            idtype=attrs.get('testID',{}).get('type')
            if not is_variant and idtype in ('template','dynamic'):
                xp=''; basis='testID_dinamico'; confidence='rever'
            label_source=(testid if xp and basis=='testID' else attrs.get('accessibilityLabel',{}).get('value') if basis=='accessibilityLabel' else el['text'] if basis=='texto' else attrs.get('placeholder',{}).get('value') if basis=='placeholder' else '')
            name=slug(label_source) if label_source and re.search(r'[\w]',unicodedata.normalize('NFKD',str(label_source)),re.UNICODE) else slug(el['tag']+'-L'+str(el['line']))
            screen=slug(el['screen']); relative=f'{FOLDER}/{screen}/{name}'; collisions[relative].append(el['source']+':'+str(el['line']))
            entry={'screen':el['screen'],'source':el['source'],'line':el['line'],'tag':el['tag'],'type':kind,'testID':testid or '', 'label':attrs.get('accessibilityLabel',{}).get('value',''), 'text':el['text'],'xpath':xp,'basis':basis,'confidence':confidence,'path':relative if xp else '', 'status':'preview' if xp else 'PENDENTE_TESTID', 'ui_check':'não_verificado','notes':''}
            if idtype in ('template','dynamic') and not is_variant:
                entry['notes']='testID dinâmico sem conjunto de valores conhecido; necessita locator parametrizado ou testID fixo'
            if el.get('hasSpread'):entry['notes']+='; componente recebe spread props'
            if not xp and kind in INTERACTIVE:entry['notes']+='; definir testID estável para automatizar'
            if pages and xp:
                checks=[]
                for filename, page in pages:
                    try: count=len(page.xpath(xp))
                    except Exception as exc:count=-1;entry['notes']+=f'; erro XPath: {exc}'
                    checks.append(f'{filename.name}:{count}')
                entry['ui_check']=' | '.join(checks)
                if any(x.endswith(':-1') for x in checks):entry['status']='XPATH_INVALIDO'
                elif any(int(x.rsplit(':',1)[-1])>1 for x in checks):entry['status']='AMBIGUO_NO_XML'
                elif any(x.endswith(':1') for x in checks):entry['status']='OBSERVADO_NO_XML'
                else:entry['status']='NAO_VISIVEL_NOS_XML'  # NÃO quer dizer ausente na app
            if xp:
                generated.append((relative, name, xp, entry))
            rows.append(entry)
    # Nunca sobrescrever silenciosamente dois elementos distintos com o mesmo caminho.
    dup={k:v for k,v in collisions.items() if len(set(v))>1}
    # Duplicação intencional do mesmo ID em CreateProfileScreen e UpdateProfileScreen fica em screens diferentes.
    seen=set(); created_count=0; updated_count=0; unchanged_count=0
    for rel,name,xp,row in generated:
        if rel in dup:row['status']='COLISAO_NOME';row['notes']+='; colisão no caminho gerado';continue
        if rel in seen:continue
        seen.add(rel)
        dest=katalon/'Object Repository'/(rel+'.rs')
        xml=make_mobile_rs(name,xp,'Gerado de '+row['source']+':'+str(row['line'])+' | '+row['type']+' | '+row['basis'])
        try:ET.fromstring(xml)
        except ET.ParseError as exc:raise RuntimeError(f'XML gerado inválido: {rel}: {exc}')
        if args.write:
            dest.parent.mkdir(parents=True,exist_ok=True)
            if dest.exists() and dest.read_text(encoding='utf-8') == xml:
                row['status']='SEM_ALTERACOES'; unchanged_count+=1
            else:
                if dest.exists():
                    updated_count+=1
                    backups=report/'backups'/dt.datetime.now().strftime('%Y%m%d_%H%M%S')
                    backup=backups/(rel+'.rs');backup.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(dest,backup)
                else:
                    created_count+=1
                dest.write_text(xml,encoding='utf-8')
                if row['status'] in ('preview','NAO_VISIVEL_NOS_XML'):row['status']='CRIADO'
    # Gerar CommonSteps com base nos objetos TSX e nos passos dos .feature.
    aliasfile=(args.aliases.expanduser().resolve() if args.aliases else helper.with_name('common_aliases.json'))
    commoncode, commoninfo=generate_common_steps(rows, katalon, aliasfile if aliasfile.exists() or args.aliases else None,
                                                  args.common_out)
    preview=report/'CommonSteps.preview.groovy'
    preview.write_text(commoncode,encoding='utf-8')
    destination=Path(commoninfo['target'])
    commoninfo['preview']=str(preview)
    commoninfo['written']=False
    commoninfo['unchanged']=False
    if args.write_common:
        destination.parent.mkdir(parents=True,exist_ok=True)
        if destination.exists() and destination.read_text(encoding='utf-8')==commoncode:
            commoninfo['unchanged']=True
        else:
            if destination.exists():
                backup=report/'backups'/dt.datetime.now().strftime('%Y%m%d_%H%M%S')/destination.name
                backup.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(destination,backup)
                commoninfo['backup']=str(backup)
            destination.write_text(commoncode,encoding='utf-8')
            commoninfo['written']=True
    (report/'common_steps_report.json').write_text(json.dumps(commoninfo,ensure_ascii=False,indent=2),encoding='utf-8')
    cs_lines=['# Relatório de geração de CommonSteps', '',
              f'**Destino:** `{commoninfo["target"]}`',
              f'**Escrito no projeto:** {"sim" if args.write_common else "não (apenas preview)"}', '',
              '## Registos de elementos', '']
    cs_lines += [f'- {category}: {count}' for category,count in commoninfo['objects'].items()]
    cs_lines += ['', '## Aliases resolvidos','']
    for cat,mappings in commoninfo['aliases'].items():
        for label, screens in mappings.items():
            cs_lines.append(f'- **{cat} / {label}**: '+', '.join(f'`{screen}` -> `{path}`' for screen,path in screens.items()))
    cs_lines += ['', '## Aliases pendentes', '']
    if commoninfo['unresolved']:
        cs_lines += [f'- **{item["kind"]} / {item["name"]}**: {item["reason"]}' for item in commoninfo['unresolved']]
    else:cs_lines.append('Nenhum.')
    cs_lines += ['', '## Anotações omitidas para evitar Cucumber duplicado', '']
    if commoninfo['skipped_annotations']:
        for kind,items in commoninfo['skipped_annotations'].items():
            for item in items:cs_lines.append(f'- `{kind}`: `{item["annotation"]}` em `{item["file"]}:{item["line"]}`; os métodos auxiliares continuam disponíveis no CommonSteps')
    else:cs_lines.append('Nenhuma.')
    cs_lines += ['', '## Notas', '',
                 '- Nenhum nome de passo Gherkin é alterado; os aliases apontam apenas para objetos presentes no inventário React.',
                 '- Uma expressão de step duplicada noutro ficheiro é omitida deste CommonSteps, mantendo os helpers utilizáveis.',
                 '- Se o mesmo elemento existe em vários ecrãs, define o contexto via `CommonSteps.setCurrentScreen("NomeDoEcra")` ou usa o passo New Profile/Another New Profile para o definir.',
                 '- Aliases pendentes não recebem objetos inventados. Gera um `testID` estável no React ou corrige common_aliases.json.',
                 '- O parser não garante que o XPath exista em todos os estados de execução; usa --ui-xml para verificações pontuais.']
    (report/'common_steps_report.md').write_text('\n'.join(cs_lines)+'\n',encoding='utf-8')
    existing=rs_paths(katalon) if args.write else (initial|set(seen))
    references=find_refs(katalon)
    for ref in references:
        identifier=ref['referencia'].replace('Object Repository/','',1)
        ref['existe']=identifier in initial
        ref['gerado']=identifier in existing and identifier not in initial
        ref['sugestao']=''
        if not ref['existe'] and not ref['gerado']:
            tokens=[x.lower() for x in re.split(r'[^a-zA-Z0-9]+',identifier) if len(x)>3]
            possible=[x['path'] for x in rows if x['path'] and any(t in x['path'].lower() for t in tokens)]
            ref['sugestao']='; '.join(dict.fromkeys(possible[:3]))
    logs=[]
    if args.log:
        logtext=args.log.expanduser().read_text(encoding='utf-8',errors='replace')
        for msg in sorted(set(re.findall(r"Test object with id ['\"]([^'\"]+)['\"] does not exist",logtext))):
            logs.append({'tipo':'objeto_inexistente','detalhe':msg})
        if 'socket hang up' in logtext:logs.append({'tipo':'appium_socket_hang_up','detalhe':'Falha de comunicação Appium/UiAutomator2; não prova XPath incorreto'})
        if 'Groovy:unexpected token: package' in logtext:logs.append({'tipo':'compilacao','detalhe':'package duplicado/fora do topo do ficheiro Groovy'})
    summary={'react':str(react),'katalon':str(katalon),'typescript_files':invent['sources'],'ui_components':len(invent['elements']),'object_variants':len(rows),'objects_with_xpath':sum(bool(r['xpath']) for r in rows),'interactive_missing_id':sum(r['type'] in INTERACTIVE and r['basis'] in ('sem_identificador','testID_dinamico') for r in rows),'script_object_refs_missing':sum(not r['existe'] and not r['gerado'] for r in references),'created_on_disk':created_count,'updated_on_disk':updated_count,'unchanged_on_disk':unchanged_count,'dry_run':not args.write,'ui_xmls':len(pages),'parse_errors':len(invent['parseErrors']),'collisions':len(dup),'log_alerts':len(logs),'common_aliases_resolved':sum(len(v) for v in commoninfo['aliases'].values()),'common_aliases_missing':len(commoninfo['unresolved']),'common_steps_written':bool(args.write_common)}
    data={'summary':summary,'elements':rows,'test_references':references,'tsx_parse_errors':invent['parseErrors'],'collisions':dup,'log_alerts':logs,'common_steps':commoninfo}
    (report/'report.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    with (report/'elements.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else ['screen','xpath']);writer.writeheader();writer.writerows(rows)
    with (report/'missing_references.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['referencia','ficheiro','linha','existe','gerado','sugestao','origem_mapa']
        writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(ref for ref in references if not ref['existe'] and not ref['gerado'])
    out=['# Relatório React Native → Katalon', '', f'**Modo:** {"CRIAR OBJETOS" if args.write else "PREVIEW — sem alterar Object Repository"}', '', '| Métrica | Total |','|---|---:|']
    out += [f'| {k} | {v} |' for k,v in summary.items() if k not in ('react','katalon','dry_run')]
    out+=['','## Objetos identificados','', '| Ecrã | Tipo | testID/label | Estado | XPath |','|---|---|---|---|---|']
    for row in rows:
        ident=row['testID'] or row['label'] or row['text'][:42]
        out.append(f'| {row["screen"]} | {row["type"]} | {str(ident).replace("|","/")} | {row["status"]} | `{row["xpath"]}` |')
    out+=['','## Referências de testes em falta','']
    missing=[r for r in references if not r['existe'] and not r['gerado']]
    if not missing:out.append('Nenhuma referência em falta encontrada nos scripts Groovy.')
    else:
        for r in missing:out.append(f'- `{r["referencia"]}` em `{r["ficheiro"]}:{r["linha"]}`' + (f' — sugestão: `{r["sugestao"]}`' if r['sugestao'] else ''))
    out+=['','## CommonSteps auto-gerado','', f'- Pré-visualização: `{preview}`', f'- Ficheiro definitivo: `{destination}`', f'- Anotações duplicadas evitadas: {sum(len(v) for v in commoninfo["skipped_annotations"].values())}', f'- Aliases pendentes: {len(commoninfo["unresolved"])}', '- Ver `common_steps_report.md` para os aliases resolvidos e pendentes.', '', '## Alertas do log', '']
    out += ([f'- **{item["tipo"]}:** {item["detalhe"]}' for item in logs] if logs else ['Não foi fornecido um log com --log.'])
    out+=['','## Limites importantes','', '- A leitura TSX confirma que o elemento está declarado no código, mas NÃO prova que aparece no ecrã/árvore do Appium.', '- `--ui-xml` verifica apenas os ecrãs presentes nos ficheiros XML fornecidos. Ausente no XML não significa ausente na aplicação.', '- `testID` Android costuma aparecer como `resource-id`; confirma na hierarquia do teu dispositivo.', '- Elementos dinâmicos sem opções estáticas requerem identificação parametrizada; não se gera XPath potencialmente ambíguo.', '- Não são apagados nem alterados objetos manuais fora de `AutoReact`.']
    (report/'report.md').write_text('\n'.join(out)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    print('Relatórios:',report/'report.md', report/'report.json', report/'elements.csv', report/'missing_references.csv',report/'CommonSteps.preview.groovy',report/'common_steps_report.md', sep='\n  ')
    if not args.write:print('\nPREVIEW: para escrever os .rs volta a executar com --write')
    if not args.write_common:print('\nCOMMON STEPS em preview: para escrever no projeto executa com --write --write-common')
    if dup:print('AVISO: existem',len(dup),'colisões de nomes; consulta report.json',file=sys.stderr)
    if invent['parseErrors']:print('AVISO: erros de parsing TSX; consulta report.json',file=sys.stderr)

if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,ValueError) as exc:
        print('ERRO:',exc,file=sys.stderr)
        sys.exit(2)
