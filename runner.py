#!/usr/bin/env python3
"""Independent Android MVP. Native Katalon files are read, never rewritten."""
import argparse, base64, datetime, json, os, re, shutil, subprocess, sys, tempfile, time, uuid, signal
from pathlib import Path
import xml.etree.ElementTree as ET
import project as p
from android import StudioError
from execution import artifact
import object_sync

HOME=Path(__file__).resolve().parent
RUNTIME=HOME/'runtime'

def check(cmd,env=None,cwd=None):
    label=Path(cmd[0]).name
    if label=='java' and 'org.codehaus.groovy.tools.FileSystemCompiler' in cmd: label+=' [Groovy compiler]'
    elif label=='java' and 'nativebridge.RunMain' in cmd: label+=' [runtime] '+cmd[-1]
    else: label+=' '+(' '.join(cmd[1:3]) if len(cmd)>1 else '')
    print('[exec] '+label,flush=True)
    code=subprocess.run(cmd,env=env,cwd=cwd).returncode
    if code: raise StudioError(f'Processo {Path(cmd[0]).name} terminou com código {code}')

def tool(name):
    found=shutil.which(name)
    if not found: raise StudioError(f'Falta {name}. Instala JDK e Maven (sudo dnf install maven java-devel).')
    return found

def classpath(override=None):
    if override:
        return os.pathsep.join(str(Path(x).expanduser().resolve()) for x in override.split(os.pathsep))
    with tempfile.TemporaryDirectory(prefix='native-maven-') as tmp:
        out=Path(tmp)/'cp.txt'
        check([tool('mvn'),'-B','-q','-f',str(RUNTIME/'pom.xml'),'org.apache.maven.plugins:maven-dependency-plugin:3.8.1:build-classpath','-Dmdep.outputFile='+str(out)])
        if not out.is_file(): raise StudioError('Maven não gerou o classpath.')
        return out.read_text().strip()

def suite_cases(root,path):
    doc=ET.parse(path).getroot()
    if doc.tag!='TestSuiteEntity': raise StudioError('XML não é TestSuiteEntity')
    if doc.findtext('isRerun','false').lower()=='true': raise StudioError('Rerun automático não suportado no MVP')
    hook=path.with_suffix('.groovy')
    if hook.exists():
        # Allow comments and imports only; never silently ignore executable hooks.
        text=re.sub(r'/\*.*?\*/|(?m://[^\n]*)','',hook.read_text(encoding='utf-8-sig'),flags=re.S)
        text=re.sub(r'(?m)^\s*(?:import|package)\s+[^\n]+','',text).strip()
        # Katalon's generated empty lifecycle hooks are safe to skip. Any body is rejected.
        # Native suite templates use SetupTestCase (lowercase u); retain the legacy
        # spelling SetUpTestCase for empty templates already accepted by this runtime.
        text=re.sub(r'@(?:SetUp|TearDown|SetupTestCase|SetUpTestCase|TearDownTestCase)\s*(?:\(\s*(?:skipped\s*=\s*(?:true|false))?\s*\))?\s*(?:(?:public|private|protected)\s+)?(?:def|void)\s+\w+\s*\(\s*\)\s*\{\s*\}', '', text).strip()
        if text: raise StudioError('Suite tem hooks Groovy não suportados nesta versão: '+str(hook))
    cases=[]
    for link in doc.findall('testCaseLink'):
        if link.findtext('isRun','true').lower()=='false': continue
        if link.findall('.//variableLink'): raise StudioError('Data binding de Test Suite não suportado')
        if link.findtext('isReuseDriver','false').lower()=='true': raise StudioError('Reutilização de driver de Suite não suportada')
        name=link.findtext('testCaseId','')
        if not name.startswith('Test Cases/'): raise StudioError('testCaseId inválido: '+name)
        tc=p.inside(root,name+'.tc'); p.case_script(root,tc)
        if not tc.is_file(): raise StudioError('Test Case não existe: '+name)
        cases.append(tc)
    if not cases: raise StudioError('Suite sem Test Cases ativos')
    return cases

def package(src):
    m=re.search(r'(?m)^\s*package\s+([\w.]+)',src.read_text(encoding='utf-8-sig')); return m[1] if m else ''

def binary_name(src):
    pkg=package(src); return (pkg+'.' if pkg else '')+src.stem

def shared_sources(root):
    return sorted({x.resolve() for d in ('Include/scripts/groovy','Keywords') for x in (root/d).rglob('*.groovy') if x.resolve().is_relative_to(root)})

def selected_sources(root, kind, target, requested):
    if requested:
        sources=[]
        for item in requested:
            src=p.inside(root,item)
            if not src.is_file() or src.suffix!='.groovy': raise StudioError('Fonte Groovy inválida: '+str(src))
            sources.append(src.resolve())
        alias=root/object_sync.ALIAS_PATH
        if alias.is_file() and alias!=target:sources.append(alias)
        return sorted(set(sources))
    # Direct scripts do not need to compile the entire project's Cucumber glue.
    # A case/feature needs all glue by default, including shared steps and hooks.
    return [root/object_sync.ALIAS_PATH] if kind=='groovy' and (root/object_sync.ALIAS_PATH).is_file() and target!=root/object_sync.ALIAS_PATH else [] if kind=='groovy' else shared_sources(root)

def compile_sources(java,cp,classes,sources,root):
    if sources: check([java,'-cp',cp,'org.codehaus.groovy.tools.FileSystemCompiler','-cp',cp,'-d',str(classes),*map(str,sources)],cwd=root)

def run(args):
    root=Path(args.project).expanduser().resolve(); p.descriptor(root)
    kind,path=artifact(root,Path(args.target).expanduser()); targets=suite_cases(root,path) if kind=='suite' else [path]
    print(f'[Mode] {"DEBUG (JDWP ativo)" if args.debug else "RUN (sem debugger)"}',flush=True)
    if args.debug and len(targets)!=1: raise StudioError('Debug suporta um único Test Case/feature/script por execução.')
    if args.debug and not 1024<=args.port<=65535: raise StudioError('Porta JDWP inválida')
    if any((root/'Test Listeners').rglob('*.groovy')): raise StudioError('Test Listeners existentes não suportados no MVP; não serão ignorados.')
    env=os.environ.copy(); env.update(NATIVE_PROJECT=str(root),NATIVE_PYTHON=sys.executable,NATIVE_BRIDGE=str(RUNTIME/'bridge.py'),NATIVE_SERIAL=args.serial or '',NATIVE_ADB=args.adb,NATIVE_EVENTS='1')
    from android import adb_devices
    if args.serial:
        if args.serial not in adb_devices(args.adb): raise StudioError('Dispositivo não está autorizado/online')
    else:
        try: devices=adb_devices(args.adb)
        except StudioError: devices=[]
        if len(devices)==1:
            args.serial=devices[0];env['NATIVE_SERIAL']=args.serial;print('[Android] Único dispositivo autorizado selecionado automaticamente.',flush=True)
    if args.serial: print('@NATIVE\tDEVICE\t'+base64.b64encode(args.serial.encode()).decode(),flush=True)
    result=object_sync.configured_sync(root)
    if result and result['blocked']:raise StudioError('Sincronização bloqueada: consulta Reports/NativeStudio/react-sync.json')
    shared=selected_sources(root,kind,path,getattr(args,'source',None)); env['NATIVE_GLUE']=args.glue or ','.join(sorted({package(x) for x in shared if package(x)})) or 'repo'
    report=root/'Reports'/('Native_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S')+'_'+uuid.uuid4().hex[:8]); report.mkdir(parents=True)
    env['NATIVE_REPORT']=str(report)
    results=[]; started=time.monotonic(); final='FAIL'; error=None
    try:
        java=tool('java'); javac=tool('javac'); deps=classpath(args.classpath)
        with tempfile.TemporaryDirectory(prefix='native-runtime-') as tmp:
            base=Path(tmp)/'classes'; base.mkdir(); check([javac,'--release','17','-g','-d',str(base),*map(str,sorted((RUNTIME/'src').rglob('*.java')))])
            cp=os.pathsep.join([str(base),deps]); print('[Groovy] Fontes partilhadas: '+str(len(shared)),flush=True); compile_sources(java,cp,base,shared,root)
            for i,target in enumerate(targets):
                tkind=kind if kind!='suite' else 'case'; name=target.relative_to(root).as_posix(); t0=time.monotonic(); status='FAIL'; detail=None
                print('\n=== RUN '+name+' ===',flush=True)
                try:
                    classes=Path(tmp)/('case'+str(i)); classes.mkdir(); casecp=os.pathsep.join([str(classes),cp]);
                    if tkind=='case':
                        doc=ET.parse(target).getroot()
                        if doc.findall('.//variable'): raise StudioError('Variáveis de Test Case ainda não suportadas')
                        src=p.case_script(root,target)
                    elif tkind=='groovy': src=target
                    else: src=None
                    if src:
                        if src.resolve() not in shared: compile_sources(java,casecp,classes,[src],root)
                        entry=['script',binary_name(src)]
                    else: entry=['feature',name]
                    opts=['-agentlib:jdwp=transport=dt_socket,server=y,suspend=y,address=127.0.0.1:'+str(args.port)] if args.debug else []
                    if args.debug: print(f'[DEBUG] JVM a aguardar debugger em 127.0.0.1:{args.port}.',flush=True)
                    check([java,*opts,'-cp',casecp,'nativebridge.RunMain',*entry],env=env,cwd=root); status='PASS'
                except (StudioError,OSError,ValueError,ET.ParseError) as e:
                    detail=str(e); print('[FAIL] '+detail,flush=True)
                    if args.serial:
                        try:
                            from android import Device
                            (report/f'failure-{i+1}.png').write_bytes(Device(args.adb,args.serial).run('exec-out','screencap','-p'))
                        except Exception as capture_error: print('[WARN] screenshot: '+str(capture_error),flush=True)
                results.append({'target':name,'status':status,'error':detail,'seconds':round(time.monotonic()-t0,2)})
                print(f'=== {status} {name} ===',flush=True)
                if status=='FAIL' and args.fail_fast: break
            final='PASS' if len(results)==len(targets) and all(x['status']=='PASS' for x in results) else 'FAIL'
    except KeyboardInterrupt:
        final='ABORTED'; error='Execução interrompida'; print('[ABORTED]',flush=True)
    except (StudioError,OSError,ValueError) as e:
        error=str(e); print('[FAIL] '+error,flush=True)
    finally:
        p.atomic(report/'summary.json',json.dumps({'engine':'Native Test Studio 0.6 MVP','mode':'DEBUG' if args.debug else 'RUN','target':path.relative_to(root).as_posix(),'status':final,'error':error,'results':results,'seconds':round(time.monotonic()-started,2)},ensure_ascii=False,indent=2)+'\n')
        print(f'[{final}] Report: {report}',flush=True)
    return 0 if final=='PASS' else 130 if final=='ABORTED' else 1

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--project',required=True); ap.add_argument('--target',required=True); ap.add_argument('--serial'); ap.add_argument('--adb',default='adb'); ap.add_argument('--classpath',help='Classpath local completo (alternativa ao Maven)'); ap.add_argument('--source',action='append',help='Fonte Groovy partilhada explícita (repetível); substitui a seleção automática de glue'); ap.add_argument('--glue',help='Packages Cucumber separados por vírgula'); ap.add_argument('--debug',action='store_true'); ap.add_argument('--port',type=int,default=5005); ap.add_argument('--fail-fast',action='store_true'); args=ap.parse_args()
    def interrupted(signum,frame): raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupted)
    try:return run(args)
    except KeyboardInterrupt: print('[ABORTED]',file=sys.stderr);return 130
    except (StudioError,OSError,ValueError,ET.ParseError) as e: print('[ERRO] '+str(e),file=sys.stderr); return 1
if __name__=='__main__':raise SystemExit(main())
