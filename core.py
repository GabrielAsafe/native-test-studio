"""Android UI inspection, a limited Gherkin reader, and Katalon export."""
from dataclasses import dataclass
from pathlib import Path
import io, re, shlex, subprocess, time, uuid, json
from lxml import etree
from PIL import Image

class StudioError(Exception): pass

@dataclass(frozen=True)
class Step:
    keyword: str
    text: str
    line: int
    scenario: str

KEYWORDS = {'Given':'Given','When':'When','Then':'Then','And':None,'But':None,'*':None,
            'Dado':'Given','Dada':'Given','Dados':'Given','Dadas':'Given','Quando':'When','Então':'Then','Entao':'Then','E':None,'Mas':None}

def parse_feature(source):
    steps=[]; scenario=None; prev=None; feature=False
    for n, raw in enumerate(source.splitlines(),1):
        s=raw.strip()
        if not s or s.startswith(('#','@')): continue
        if re.match(r'^(Feature|Funcionalidade|Característica|Caracteristica):',s):
            if feature: raise StudioError(f'L{n}: apenas uma Feature por ficheiro.')
            feature=True; continue
        if re.match(r'^(Scenario Outline|Scenario Template|Examples|Esquema do Cenário|Esquema do Cenario|Delineação do Cenário|Delineacao do Cenario|Exemplos|Rule|Regra):',s):
            raise StudioError(f'L{n}: esta versão não suporta Rules, Scenario Outline ou Examples.')
        if s.startswith(('|','"""','```')): raise StudioError(f'L{n}: tabelas e doc strings não são suportadas nesta versão.')
        m=re.match(r'^(Scenario|Example|Background|Cenário|Cenario|Exemplo|Contexto|Fundo):\s*(.*)$',s)
        if m:
            if not feature: raise StudioError(f'L{n}: falta Feature.')
            scenario=f'{m[1]}: {m[2]} (L{n})'; prev=None; continue
        m=re.match(r'^(Given|When|Then|And|But|\*|Dado|Dada|Dados|Dadas|Quando|Então|Entao|E|Mas)\s+(.+)$',s)
        if m:
            if scenario is None: raise StudioError(f'L{n}: passo fora de cenário.')
            kw=KEYWORDS[m[1]] or prev
            if not kw: raise StudioError(f'L{n}: passo sem Given/When/Then anterior.')
            steps.append(Step(kw,m[2],n,scenario)); prev=kw
    if not feature or not steps: raise StudioError('É necessário um ficheiro Feature com passos Gherkin.')
    return steps

def xpath_literal(value):
    if "'" not in value: return "'"+value+"'"
    if '"' not in value: return '"'+value+'"'
    return 'concat('+', "\'", '.join("'"+p+"'" for p in value.split("'"))+')'

@dataclass
class Node:
    element: object
    bounds: tuple
    depth: int
    @property
    def attrs(self): return self.element.attrib
    @property
    def area(self):
        x,y,X,Y=self.bounds; return (X-x)*(Y-y)
    @property
    def center(self):
        x,y,X,Y=self.bounds; return ((x+X)//2,(y+Y)//2)

class Hierarchy:
    def __init__(self, xml):
        self.root=etree.fromstring(xml, parser=etree.XMLParser(resolve_entities=False,no_network=True))
        self.nodes=[]
        for el in self.root.iter('node'):
            m=re.fullmatch(r'\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]',el.get('bounds',''))
            if m:
                x,y,X,Y=map(int,m.groups())
                if X>x and Y>y and el.get('displayed','true')!='false':
                    self.nodes.append(Node(el,(x,y,X,Y),len(list(el.iterancestors()))))
    def hits(self,x,y):
        return sorted([n for n in self.nodes if n.bounds[0]<=x<n.bounds[2] and n.bounds[1]<=y<n.bounds[3]],key=lambda n:(n.area,-n.depth))
    def matches(self,xpath):
        try: found=self.root.xpath(xpath)
        except etree.XPathError as e: raise StudioError(f'XPath inválido: {e}') from e
        if not isinstance(found,list) or any(not isinstance(e,etree._Element) for e in found): raise StudioError('XPath deve selecionar elementos.')
        return [n for n in self.nodes if n.element in found]
    def locator(self,node):
        # Prefer stable, unique resource IDs, then content descriptions, then visible text.
        clauses=[]
        for attr in ('resource-id','content-desc','text','class'):
            val=node.attrs.get(attr,'')
            if not val: continue
            clause='@'+attr+'='+xpath_literal(val)
            if attr!='class':
                xp='//*['+clause+']'
                if len(self.matches(xp))==1: return xp,'unique '+attr
            clauses.append(clause)
            xp='//*['+' and '.join(clauses)+']'
            if len(self.matches(xp))==1: return xp,'combinação de atributos'
        # Use a wildcard rather than UIAutomator's literal <node> tags, since Appium
        # often exposes class names as XML tags. Index fallback is still fragile.
        xp='//*['+' and '.join(clauses)+']' if clauses else '//*[@bounds]'
        matches=self.root.xpath(xp)
        index=next((i for i,n in enumerate(matches,1) if n is node.element),None)
        if index is None: raise StudioError('Não foi possível gerar um locator.')
        return f'({xp})[{index}]','índice entre elementos semelhantes (frágil)'

def adb_devices(adb='adb'):
    try: result=subprocess.run([adb,'devices'],capture_output=True,text=True,timeout=12,check=True)
    except (OSError,subprocess.SubprocessError) as e: raise StudioError(f'ADB indisponível: {e}') from e
    return [p[0] for line in result.stdout.splitlines() if len(p:=line.split())>=2 and p[1]=='device']

class Device:
    def __init__(self,adb,serial): self.cmd=[adb,'-s',serial]
    def run(self,*args,timeout=20):
        try: return subprocess.run(self.cmd+list(args),capture_output=True,timeout=timeout,check=True).stdout
        except subprocess.CalledProcessError as e: raise StudioError(e.stderr.decode(errors='replace').strip() or f'ADB falhou: {args[0]}') from e
        except (OSError,subprocess.TimeoutExpired) as e: raise StudioError(str(e)) from e
    def tree(self):
        path='/data/local/tmp/bdd_'+uuid.uuid4().hex+'.xml'
        try:
            self.run('shell','uiautomator','dump',path)
            return Hierarchy(self.run('exec-out','cat',path))
        finally:
            try: self.run('shell','rm','-f',path,timeout=5)
            except StudioError: pass
    def snapshot(self):
        tree=self.tree()
        img=Image.open(io.BytesIO(self.run('exec-out','screencap','-p'))).convert('RGB')
        return img,tree
    def tap(self,x,y): self.run('shell','input','tap',str(x),str(y))
    def key(self,key): self.run('shell','input','keyevent',str(key))
    def swipe(self,direction):
        img=Image.open(io.BytesIO(self.run('exec-out','screencap','-p'))); w,h=img.size
        a,b=int(h*.75),int(h*.25)
        if direction=='up': a,b=b,a
        self.run('shell','input','swipe',str(w//2),str(a),str(w//2),str(b),'350')
    def find(self,xpath,timeout=10,absent=False):
        deadline=time.monotonic()+timeout
        while True:
            matches=self.tree().matches(xpath)
            if absent and not matches: return None
            if not absent and len(matches)==1: return matches[0]
            if not absent and len(matches)>1: raise StudioError(f'XPath ambíguo: {len(matches)} elementos.')
            if time.monotonic()>=deadline: raise StudioError('Verificação falhou: '+xpath)
            time.sleep(.25)
    def execute(self,a):
        kind=a['kind']; value=a.get('value',''); xp=a.get('xpath',''); timeout=a.get('timeout',10)
        if kind=='launch':
            if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+',value): raise StudioError('Package Android inválido.')
            out=self.run('shell','monkey','-p',value,'-c','android.intent.category.LAUNCHER','1').decode(errors='replace')
            if 'No activities found' in out or 'aborted' in out.lower(): raise StudioError(out)
        elif kind=='wait': time.sleep(float(value))
        elif kind=='back': self.key(4)
        elif kind=='scroll down': self.swipe('down')
        elif kind=='scroll up': self.swipe('up')
        elif kind=='verify absent': self.find(xp,timeout,True)
        elif kind=='scroll and tap':
            for i in range(11):
                found=self.tree().matches(xp)
                if len(found)>1: raise StudioError('XPath ambíguo.')
                if found: self.tap(*found[0].center); return
                if i<10: self.swipe('down'); time.sleep(.35)
            raise StudioError('Elemento não encontrado após 10 scrolls.')
        else:
            n=self.find(xp,timeout)
            if kind=='tap': self.tap(*n.center)
            elif kind=='long press':
                x,y=map(str,n.center); self.run('shell','input','swipe',x,y,x,y,'2000')
            elif kind=='verify visible': pass
            elif kind=='set text':
                if not value.isascii() or any(ord(c)<32 or ord(c)>126 for c in value) or '%s' in value: raise StudioError('Pré-teste ADB: apenas ASCII imprimível (sem %s). Exportação aceita Unicode.')
                self.tap(*n.center)
                self.key('KEYCODE_MOVE_END')
                # Remove the currently exposed text; Android hints/passwords may require manual clearing.
                old=n.attrs.get('text','')
                if old: self.run('shell','input','keyevent',*(['KEYCODE_DEL']*min(len(old),500)))
                if value: self.run('shell','input','text',shlex.quote(value.replace(' ','%s')))
            else: raise StudioError('Ação desconhecida: '+kind)

ACTIONS=('tap','set text','verify visible','verify absent','long press','scroll and tap','scroll down','scroll up','back','wait','launch')
LOCATOR_ACTIONS=set(ACTIONS[:6]); VALUE_ACTIONS={'set text','wait','launch'}

def groovy_string(s):
    return "'"+str(s).replace('\\','\\\\').replace("'","\\'").replace('\r','\\r').replace('\n','\\n').replace('\t','\\t')+"'"

def regex_exact(s): return '^\\Q'+s.replace('\\E','\\E\\\\E\\Q')+'\\E$'

def validate_action(a):
    k=a.get('kind'); v=a.get('value',''); xp=a.get('xpath','')
    if k not in ACTIONS: raise StudioError('Ação desconhecida.')
    if k in LOCATOR_ACTIONS:
        if not xp: raise StudioError('Escolhe um elemento ou escreve um XPath.')
        try: etree.XPath(xp)
        except etree.XPathError as e: raise StudioError(f'XPath inválido: {e}') from e
    if k=='wait':
        try: seconds=float(v)
        except ValueError: raise StudioError('Espera em segundos (0–60).')
        if not 0<=seconds<=60: raise StudioError('Espera em segundos (0–60).')
    if k=='launch' and not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+',v): raise StudioError('Package inválido.')
    if not isinstance(a.get('timeout',10),int) or not 1<=a.get('timeout',10)<=120: raise StudioError('Timeout deve ser 1–120.')

def groovy_action(a):
    validate_action(a); k=a['kind']; x=groovy_string(a.get('xpath','')); v=groovy_string(a.get('value','')); t=a.get('timeout',10)
    call={'tap':f'Mobile.tap(obj({x}), {t}, FH.STOP_ON_FAILURE)',
          'set text':f'Mobile.setText(obj({x}), {v}, {t}, FH.STOP_ON_FAILURE)',
          'verify visible':f'assert Mobile.verifyElementVisible(obj({x}), {t}, FH.STOP_ON_FAILURE)',
          'verify absent':f'assert Mobile.verifyElementNotExist(obj({x}), {t}, FH.STOP_ON_FAILURE)',
          'long press':f'Mobile.tapAndHold(obj({x}), 2, {t}, FH.STOP_ON_FAILURE)',
          'scroll and tap':f'scrollAndTap({x}, {t})', 'scroll down':'swipe(true)', 'scroll up':'swipe(false)',
          'back':'Mobile.pressBack(FH.STOP_ON_FAILURE)', 'launch':f'Mobile.startExistingApplication({v})'}
    if k=='wait': return f'sleep({int(float(a["value"])*1000)}L)'
    return call[k]

HEADER='''import io.cucumber.java.en.Given
import io.cucumber.java.en.When
import io.cucumber.java.en.Then
import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords as Mobile
import com.kms.katalon.core.testobject.MobileTestObject
import com.kms.katalon.core.enums.mobile.LocatorStrategy
import com.kms.katalon.core.model.FailureHandling as FH

'''
HELPERS='''    private MobileTestObject obj(String xpath) {
        MobileTestObject o = new MobileTestObject(xpath)
        o.setLocatorStrategy(LocatorStrategy.XPATH)
        o.setLocatorValue(LocatorStrategy.XPATH, xpath)
        return o
    }

    private void swipe(boolean down) {
        int x = (int)(Mobile.getDeviceWidth() / 2)
        int h = Mobile.getDeviceHeight()
        int a = (int)(h * 0.75), b = (int)(h * 0.25)
        Mobile.swipe(x, down ? a : b, x, down ? b : a)
    }

    private void scrollAndTap(String xpath, int timeout) {
        for (int i = 0; i <= 10; i++) {
            if (Mobile.verifyElementVisible(obj(xpath), 2, FH.OPTIONAL)) {
                Mobile.tap(obj(xpath), timeout, FH.STOP_ON_FAILURE)
                return
            }
            if (i < 10) swipe(true)
        }
        throw new AssertionError((Object)('Element not found: ' + xpath))
    }
'''

def generate(source,mappings,class_name='US3Generated',package='repo'):
    if not re.fullmatch(r'[A-Za-z_]\w*',class_name,re.ASCII) or not re.fullmatch(r'[A-Za-z_]\w*(\.[A-Za-z_]\w*)*',package,re.ASCII): raise StudioError('Classe ou package Groovy inválidos.')
    steps=parse_feature(source); unique={}
    for s in steps: unique.setdefault(s.text,s)
    missing=[s for s in unique if not mappings.get(s)]
    if missing: raise StudioError('Passos sem ações:\n'+'\n'.join(missing))
    code=f'package {package}\n\n'+HEADER+f'class {class_name} {{\n'+HELPERS
    for i,(text,s) in enumerate(unique.items(),1):
        code+=f'\n    @{s.keyword}({groovy_string(regex_exact(text))})\n    public void step_{i:03d}() {{\n'
        code+=''.join('        '+groovy_action(a)+'\n' for a in mappings[text])+'    }\n'
    return code+'}\n'

def export_project(dest,source,mappings,class_name,package,feature_name):
    if not re.fullmatch(r'[A-Za-z0-9_-]+',feature_name): raise StudioError('Nome da Feature: apenas letras ASCII, números, _ e -.')
    code=generate(source,mappings,class_name,package)
    root=Path(dest); feature=root/'Include'/'features'/f'{feature_name}.feature'; script=root/'Include'/'scripts'/'groovy'/Path(*package.split('.'))/f'{class_name}.groovy'; runner=root/'KATALON_TEST_CASE.txt'
    for p in (feature,script,runner):
        if p.exists(): raise StudioError(f'Não vou sobrescrever: {p}')
    for p,body in ((feature,source),(script,code),(runner,f"import com.kms.katalon.core.cucumber.keyword.CucumberBuiltinKeywords as CucumberKW\nCucumberKW.runFeatureFile('Include/features/{feature_name}.feature')\n")):
        p.parent.mkdir(parents=True,exist_ok=True); p.write_text(body,encoding='utf-8')
    return feature,script,runner
