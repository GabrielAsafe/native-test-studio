"""Native Katalon project operations; never translate existing source files."""
from pathlib import Path
import os, re, shutil, tempfile, time, uuid, xml.etree.ElementTree as ET, sys
from android import xpath_literal, groovy_string, StudioError
from lxml import etree

DIRS = ('Checkpoints','Data Files','Drivers','Include/config','Include/features','Include/scripts/groovy','Keywords','Libs/internal','Object Repository/AutoReact','Plugins','Profiles','Reports','Scripts','settings/external','settings/internal','settings/web-recorder','Test Cases','Test Listeners','Test Suites','bin/groovy','bin/keyword','bin/lib','bin/listener')
GENERATED = {'bin','Reports','.cache','Libs','.git','.metadata','appium.log'}

def xml(root):
    ET.indent(root, space='  ')
    return '<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(root, encoding='unicode')+'\n'

def fields(root, values):
    for key,value in values.items(): ET.SubElement(root,key).text=str(value)
    return root

def atomic(path, content):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.native-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(content if isinstance(content,bytes) else content.encode('utf-8'))
        if path.exists(): shutil.copymode(path,tmp)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def inside(root, relative):
    root=Path(root).resolve(); p=(root/relative).resolve()
    if not p.is_relative_to(root): raise StudioError('Caminho fora do projeto.')
    return p

def descriptor(root):
    files=sorted(Path(root).glob('*.prj'))
    if len(files)!=1: raise StudioError('Seleciona a raiz com exatamente um ficheiro .prj.')
    return files[0]

def namepath(value):
    value=value.strip().replace('\\','/')
    parts=value.split('/')
    if not value or any(not p or p in ('.','..') or re.search(r'[<>:"|?*\x00-\x1f]',p) for p in parts): raise StudioError('Nome ou caminho inválido.')
    return Path(*parts)

def new_project(dest, template=None, copy_tests=False):
    dest=Path(dest).expanduser().resolve()
    if dest.exists(): raise StudioError('Escolhe um diretório novo, que ainda não exista.')
    src=Path(template).resolve() if template else None
    if src and dest.is_relative_to(src): raise StudioError('O novo projeto não pode estar dentro do template.')
    if src: old=descriptor(src); root=ET.parse(old).getroot()
    else:
        root=fields(ET.Element('Project'),{'description':'','name':dest.name,'tag':'','UUID':uuid.uuid4(),'freeLicense':'false','migratedVersion':'5.9.0','pageLoadTimeout':'0','projectFileLocation':'','timeStampInProperties':'true','type':'WEBUI'})
        content=ET.SubElement(root,'sourceContent'); sl=ET.SubElement(content,'sourceFolderList'); fields(ET.SubElement(sl,'sourceFolderConfiguration'),{'url':'Include/scripts/groovy'})
        sy=ET.SubElement(content,'systemFolderList')
        for p in ('Include/scripts/groovy','Include/features','Include/config'): fields(ET.SubElement(sy,'systemFolderConfiguration'),{'url':p})
    dest.mkdir(parents=True)
    try:
        if src:
            if copy_tests:
                for p in src.iterdir():
                    if p.name in GENERATED or p.suffix=='.prj' or p.is_symlink(): continue
                    if p.is_dir(): shutil.copytree(p,dest/p.name,ignore=shutil.ignore_patterns('.git','__pycache__'),symlinks=True)
                    elif p.is_file(): shutil.copy2(p,dest/p.name)
            else:
                for rel in ('settings','Profiles','Include/config','Drivers','Plugins'):
                    p=src/rel
                    if p.is_dir(): shutil.copytree(p,dest/rel,symlinks=True)
                for rel in ('console.properties','.gitignore'):
                    if (src/rel).is_file(): shutil.copy2(src/rel,dest/rel)
        for d in DIRS: (dest/d).mkdir(parents=True,exist_ok=True)
        for key,val in {'name':dest.name,'UUID':str(uuid.uuid4()),'projectFileLocation':str(dest/(dest.name+'.prj'))}.items():
            el=root.find(key)
            if el is None: el=ET.SubElement(root,key)
            el.text=val
        atomic(dest/(dest.name+'.prj'),xml(root))
        p=dest/'Profiles/default.glbl'
        if not p.exists(): atomic(p,xml(fields(ET.Element('GlobalVariableEntities'),{'description':'','name':'default','tag':'','defaultProfile':'true'})))
        if not (dest/'console.properties').exists(): atomic(dest/'console.properties','katalon.execute.console=true\n')
    except Exception:
        # Never delete a partially created directory that may now contain user data.
        raise
    return dest

def create_case(root, case, feature=None):
    rel=namepath(case); tc=inside(root,Path('Test Cases')/rel.parent/(rel.name+'.tc')); folder=inside(root,Path('Scripts')/rel)
    if tc.exists() or folder.exists(): raise StudioError('Já existe um test case ou script com esse nome.')
    if feature:
        feature=inside(root,feature).relative_to(Path(root).resolve()).as_posix()
        if not feature.startswith('Include/features/') or not feature.endswith('.feature') or not (Path(root)/feature).is_file(): raise StudioError('Seleciona um .feature existente em Include/features.')
    content=('// Escreve o teu código Groovy aqui.\nassert false : "Test case ainda não implementado"\n')
    if feature: content='import com.kms.katalon.core.cucumber.keyword.CucumberBuiltinKeywords as CucumberKW\n\nCucumberKW.runFeatureFile('+groovy_string(feature)+')\n'
    script=folder/f'Script{time.time_ns()//1000000}.groovy'
    atomic(script,content)
    try: atomic(tc,xml(fields(ET.Element('TestCaseEntity'),{'description':'','name':rel.name,'tag':'','comment':'','testCaseGuid':uuid.uuid4()})))
    except Exception: script.unlink(missing_ok=True); raise
    return script

def case_script(root,tc):
    rel=Path(tc).relative_to(Path(root)/'Test Cases').with_suffix(''); candidates=list(inside(root,Path('Scripts')/rel).glob('Script*.groovy'))
    if len(candidates)!=1: raise StudioError('Esperado exatamente um Script*.groovy para este test case.')
    return candidates[0]

def testid_xpath(value,package='', flexible=True):
    value=value.strip(); package=package.strip()
    if not value: raise StudioError('testID vazio.')
    exact='@resource-id='+xpath_literal(value)
    if flexible and package and re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+',package):
        if value.startswith(package+':id/'):
            exact+=' or @resource-id='+xpath_literal(value.split(':id/',1)[1])
        elif ':id/' not in value: exact+=' or @resource-id='+xpath_literal(package+':id/'+value)
    return '//*['+exact+']'

def make_object(root, relative, xpath, description='Gerado pelo Native Studio'):
    rel=namepath(relative); rel=rel.with_suffix('') if rel.suffix=='.rs' else rel
    path=inside(root,Path('Object Repository')/rel.parent/(rel.name+'.rs'))
    if path.exists(): raise StudioError('Objeto já existe; não foi sobrescrito.')
    try: etree.XPath(xpath)
    except etree.XPathError as e: raise StudioError(str(e)) from e
    atomic(path,xml(fields(ET.Element('MobileElementEntity'),{'description':description,'name':rel.name,'tag':'','elementGuidId':uuid.uuid4(),'locator':xpath,'locatorStrategy':'XPATH'})))
    return path

def sync_command(script,react,root,write=False,common=False,ui_xml=None):
    script=Path(script).expanduser().resolve(); react=Path(react).expanduser().resolve(); root=Path(root).resolve()
    if not script.is_file(): raise StudioError('Script de sincronização inexistente.')
    for filename in ('tsx_inventory.cjs','common_steps_codegen.py'):
        if not script.with_name(filename).is_file(): raise StudioError('Falta '+filename+' ao lado de '+str(script))
    if not (react/'src').is_dir(): raise StudioError('Raiz React Native sem src/.')
    if common and not write: raise StudioError('CommonSteps requer --write.')
    descriptor(root)
    cmd=[sys.executable,str(script),'--react',str(react),'--katalon',str(root)]
    if write: cmd.append('--write')
    if common: cmd.append('--write-common')
    if ui_xml: cmd.extend(['--ui-xml',str(ui_xml)])
    return cmd

def validate(root):
    root=Path(root).resolve(); issues=[]
    descriptor(root)
    for folder,extension in [('Test Cases','.tc'),('Object Repository','.rs'),('Test Suites','.ts'),('Profiles','.glbl')]:
        for p in (root/folder).rglob('*'+extension):
            try:
                tree=ET.parse(p)
                if extension=='.tc': case_script(root,p)
                if extension=='.ts':
                    for el in tree.findall('.//testCaseId'):
                        if el.text and not inside(root,el.text+'.tc').is_file(): issues.append(f'{p.relative_to(root)}: referência em falta {el.text}')
                if extension=='.rs' and tree.findtext('locatorStrategy')=='XPATH': etree.XPath(tree.findtext('locator',''))
            except Exception as e: issues.append(f'{p.relative_to(root)}: {e}')
    return issues

def create_suite(root, suite, cases):
    root=Path(root).resolve(); rel=namepath(suite); path=inside(root,Path('Test Suites')/rel.parent/(rel.name+'.ts')); script=path.with_suffix('.groovy')
    if path.exists() or script.exists(): raise StudioError('Já existe uma suite ou script com esse nome.')
    if not cases: raise StudioError('Seleciona pelo menos um Test Case.')
    entity=fields(ET.Element('TestSuiteEntity'),{'description':'','name':rel.name,'tag':'','isRerun':'false','mailRecipient':'','numberOfRerun':0,'pageLoadTimeout':30,'pageLoadTimeoutDefault':'true','rerunFailedTestCasesOnly':'false','testSuiteGuid':uuid.uuid4()})
    for case in cases:
        tc=inside(root,case)
        if tc.suffix!='.tc' or not tc.is_file() or not tc.is_relative_to(root/'Test Cases'): raise StudioError('Test Case inválido: '+str(case))
        case_script(root,tc)
        fields(ET.SubElement(entity,'testCaseLink'),{'guid':uuid.uuid4(),'isReuseDriver':'false','isRun':'true','testCaseId':tc.relative_to(root).with_suffix('').as_posix()})
    atomic(script,'// Hooks opcionais da Test Suite.\n')
    try: atomic(path,xml(entity))
    except Exception: script.unlink(missing_ok=True); raise
    return path
