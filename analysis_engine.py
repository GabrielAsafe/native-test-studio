"""Advisory real compiler diagnostics on temporary copies; no test execution."""
from dataclasses import dataclass, asdict
import argparse, base64, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
import runner

@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    column: int
    severity: str
    message: str
    source: str


def diagnostics(output, mapping, severity, source):
    found=[]
    lines=output.splitlines()
    for i,line in enumerate(lines):
        if line.startswith('@PROBLEM\t'):
            try:
                _,file,ln,col,msg=line.split('\t');file=base64.b64decode(file).decode();msg=base64.b64decode(msg).decode()
                if file in mapping:found.append(Problem(mapping[file],int(ln),int(col),'warning',msg,'Groovy void'))
            except (ValueError,UnicodeError):pass
            continue
        m=re.match(r'^(.*\.(?:groovy|java)):\s*(\d+):\s*(.*)$',line)
        if not m:continue
        file,ln,msg=m.groups();file=str(Path(file).resolve());col=1
        cm=re.search(r'@ line \d+, column (\d+)',msg)
        if cm:col=int(cm[1]);msg=msg[:cm.start()].strip()
        else:
            for follow in lines[i+1:i+4]:
                if re.match(r'^.*\.(?:java|groovy):\s*\d+:',follow) or follow.startswith('@PROBLEM'):break
                cm=re.search(r'@ line \d+, column (\d+)',follow)
                if cm:col=int(cm[1]);break
                if re.fullmatch(r'\s*\^\s*',follow):col=follow.index('^')+1;break
        if file not in mapping:continue
        level='warning' if msg.startswith('warning:') else severity
        msg=re.sub(r'^(?:error|warning):\s*','',msg).strip()
        found.append(Problem(mapping[file],int(ln),col,level,msg,source))
    return list(dict.fromkeys(found))

class Analyzer:
    def __init__(self):self.tmp=None;self.base=None;self.deps=None
    def close(self):
        if self.tmp:self.tmp.cleanup();self.tmp=None;self.base=None;self.deps=None
    def prepare(self):
        if self.base:return self.base
        self.tmp=tempfile.TemporaryDirectory(prefix='native-analysis-runtime-');base=Path(self.tmp.name)/'classes';base.mkdir()
        cmd=['javac','--release','17','-proc:none','-d',str(base),*map(str,sorted((runner.RUNTIME/'src').rglob('*.java'))) ]
        rc,output=self.call(cmd)
        if rc:self.close();raise RuntimeError('Compilação da API de análise falhou: '+output[-1500:])
        self.base=base;return base
    @staticmethod
    def call(cmd,cwd=None):
        p=subprocess.run(cmd,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=90)
        return p.returncode,p.stdout
    def dependency_cp(self):
        if self.deps is not None:return self.deps
        override=os.environ.get('NATIVE_ANALYSIS_CLASSPATH')
        if override:self.deps=os.pathsep.join(str(Path(x).expanduser().resolve()) for x in override.split(os.pathsep));return self.deps
        with tempfile.TemporaryDirectory(prefix='native-analysis-maven-') as tmp:
            out=Path(tmp)/'cp.txt'
            rc,log=self.call(['mvn','-o','-B','-q','-f',str(runner.RUNTIME/'pom.xml'),'org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath','-Dmdep.outputFile='+str(out)])
            if rc or not out.is_file():raise RuntimeError('Classpath Maven ainda não disponível offline. Executa um teste uma vez para descarregar as dependências. '+log[-500:])
            self.deps=out.read_text().strip();return self.deps
    def analyze(self,root,path,text,strict=True):
        root=Path(root).resolve();path=Path(path).resolve();problems=[];notes=[]
        try:
            if path.suffix not in ('.java','.groovy'):return [],'Sem análise para este formato.'
            if not path.is_relative_to(root):raise ValueError('Fonte fora do projeto.')
            with tempfile.TemporaryDirectory(prefix='native-analysis-sources-') as tmp:
                tmp=Path(tmp);classes=tmp/'classes';classes.mkdir();mapping={}
                def copy(src):
                    src=src.resolve();dst=tmp/'sources'/src.relative_to(root);dst.parent.mkdir(parents=True,exist_ok=True)
                    dst.write_text(text if src==path else src.read_text(encoding='utf-8-sig'),encoding='utf-8');mapping[str(dst)]=str(src);return dst
                # The native runtime is built in a separate temporary directory, never in the user's project.
                base=self.prepare();cp=os.pathsep.join([str(classes),str(base)])
                java_sources={x.resolve() for d in ('Include/scripts','Keywords','Scripts') for x in (root/d).rglob('*.java') if x.resolve().is_relative_to(root)}
                if path.suffix=='.java':
                    java_sources.add(path)
                    java_sources.update(x.resolve() for x in path.parent.glob('*.java') if x.resolve().is_relative_to(root))
                if self.deps or os.environ.get('NATIVE_ANALYSIS_CLASSPATH'):cp+=os.pathsep+(self.deps or os.environ['NATIVE_ANALYSIS_CLASSPATH'])
                if java_sources:
                    jfiles=[copy(x) for x in sorted(java_sources)]
                    rc,out=self.call(['javac','--release','17','-encoding','UTF-8','-proc:none','-cp',cp,'-d',str(classes),*map(str,jfiles)],cwd=root)
                    problems+=diagnostics(out,mapping,'error','javac')
                    if rc and not problems:notes.append('javac falhou: '+out[-1000:])
                    if path.suffix=='.java' or rc:return problems,(' '.join(notes) or 'Análise Java concluída.')
                if path.suffix=='.java':return problems,'Análise Java concluída.'
                deps=self.dependency_cp()
                if deps not in cp:cp+=os.pathsep+deps
                sources=set(runner.shared_sources(root));sources.add(path)
                files=[copy(x) for x in sorted(sources)]
                groovy_classes=tmp/'groovy-classes';groovy_classes.mkdir()
                rc,out=self.call(['java','-cp',cp,'org.codehaus.groovy.tools.FileSystemCompiler','-cp',cp,'-d',str(groovy_classes),*map(str,files)],cwd=root)
                problems+=diagnostics(out,mapping,'error','Groovy compiler')
                if rc:
                    return problems, 'Compilação Groovy com erros.' if problems else 'Compilador Groovy falhou: '+out[-1500:]
                if strict:
                    rc,out=self.call(['java','-cp',cp,'groovy.ui.GroovyMain',str(runner.RUNTIME/'inspect_types.groovy'),cp,*map(str,files)],cwd=root)
                    typed=diagnostics(out,mapping,'warning','Groovy TypeChecked');problems+=typed
                    if rc and not any(x.source=='Groovy TypeChecked' for x in typed):notes.append('Verificação de tipos incompleta: '+out[-1200:])
                return list(dict.fromkeys(problems)), ' '.join(notes) or 'Análise concluída (tipos Groovy: '+('ativa' if strict else 'desativada')+').'
        except (OSError,ValueError,RuntimeError,subprocess.TimeoutExpired) as e:return problems,'Análise indisponível: '+str(e)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--project',required=True);ap.add_argument('--file',required=True);ap.add_argument('--no-types',action='store_true');args=ap.parse_args();a=Analyzer()
    try:
        path=Path(args.file);path=path if path.is_absolute() else Path(args.project)/path
        problems,status=a.analyze(args.project,path,path.read_text(encoding='utf-8-sig'),not args.no_types);print(json.dumps({'status':status,'problems':[asdict(x) for x in problems]},ensure_ascii=False,indent=2))
    finally:a.close()
