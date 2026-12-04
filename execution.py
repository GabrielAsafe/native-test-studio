"""Native execution planning. Never interprets or rewrites user Groovy."""
from dataclasses import dataclass
from pathlib import Path
import os, re, shutil, uuid, xml.etree.ElementTree as ET
import project as p
from android import StudioError


def executable(value, default):
    value = os.path.expanduser(value.strip() or default)
    found = shutil.which(value)
    if not found:
        raise StudioError(f'Executável não encontrado: {value}. Configura o caminho completo.')
    return str(Path(found).absolute())


def artifact(root, path):
    root = Path(root).resolve()
    if not path:
        raise StudioError('Seleciona um ficheiro na árvore ou abre-o no editor.')
    path = p.inside(root, path)
    if not path.is_file():
        raise StudioError('Ficheiro inexistente ou não executável.')
    rel = path.relative_to(root)
    if rel.parts[0] == 'Test Cases' and path.suffix == '.tc':
        p.case_script(root, path)
        return 'case', path
    if rel.parts[0] == 'Scripts' and path.suffix == '.groovy':
        # Do not strip dots from the case directory name.
        tc = p.inside(root, Path('Test Cases') / rel.parent.relative_to('Scripts').parent / (rel.parent.name + '.tc'))
        if tc.is_file() and p.case_script(root, tc) == path:
            return 'case', tc
        raise StudioError('Script Katalon sem Test Case correspondente.')
    if rel.parts[0] == 'Test Suites' and path.suffix in ('.ts', '.groovy'):
        suite = path.with_suffix('.ts')
        if not suite.is_file():
            raise StudioError('Script de hooks sem Test Suite correspondente.')
        return 'suite', suite
    if path.suffix == '.feature':
        return 'feature', path
    if path.suffix == '.groovy':
        return 'groovy', path
    raise StudioError('Seleciona .tc, .ts, .groovy ou .feature.')


def is_cucumber_steps(path):
    """Recognize common Cucumber annotations; standalone scripts remain available explicitly."""
    path=Path(path)
    if path.suffix!='.groovy':return False
    try:text=path.read_text(encoding='utf-8-sig')
    except (OSError,UnicodeError):return False
    text=re.sub(r'/\*.*?\*/|(?m:^\s*//[^\n]*)','',text,flags=re.S)
    return bool(re.search(r'@(?:[\w]+\.)*(?:Given|When|Then|And|But|Before|After|BeforeStep|AfterStep)\s*(?:\(|\b)',text))


def run_configurations(root):
    root=Path(root).resolve()
    choices=[]
    for folder,suffix in [('Test Cases','.tc'),('Test Suites','.ts'),('Include/features','.feature')]:
        choices.extend(x for x in sorted((root/folder).rglob('*'+suffix)) if x.is_file() and x.resolve().is_relative_to(root))
    return choices


def associated_cases(root, feature):
    root = Path(root).resolve()
    name = p.inside(root, feature).relative_to(root).as_posix()
    # Only conventional literal Cucumber calls, not dynamic expressions.
    pattern = re.compile(r'''\brunFeatureFile\s*\(\s*(['"])(.*?)\1''')
    matches = []
    for tc in sorted((root / 'Test Cases').rglob('*.tc')):
        try:
            src = p.case_script(root, tc).read_text(encoding='utf-8-sig')
        except (OSError, ValueError, StudioError):
            continue
        if any(m[2] == name for m in pattern.finditer(src)):
            matches.append(tc)
    return matches


def profiles(root):
    return sorted(x.relative_to(Path(root)/'Profiles').with_suffix('').as_posix()
                  for x in (Path(root)/'Profiles').rglob('*.glbl'))


@dataclass
class TemporarySuite:
    path: Path
    originals: dict

    @classmethod
    def create(cls, root, case):
        name = 'NativeRun_' + uuid.uuid4().hex
        path = p.create_suite(root, name, [case])
        return cls(path, {f: f.read_bytes() for f in (path, path.with_suffix('.groovy'))})

    def cleanup(self):
        warnings = []
        for f, original in self.originals.items():
            try:
                if f.is_symlink():
                    warnings.append(f'Link inesperado preservado: {f}')
                elif f.exists():
                    if f.read_bytes() == original:
                        f.unlink()
                    else:
                        warnings.append(f'Ficheiro temporário alterado, preservado: {f}')
            except OSError as exc:
                warnings.append(f'Não foi possível limpar {f}: {exc}')
        return warnings


def kre_command(root, suite, launcher, browser, profile, serial='', api_key='', org='', extra=()):
    root = Path(root).resolve()
    suite = p.inside(root, suite)
    if suite.suffix != '.ts' or not suite.is_file() or not suite.is_relative_to(root/'Test Suites'):
        raise StudioError('Test Suite inválida.')
    if ET.parse(suite).getroot().tag != 'TestSuiteEntity':
        raise StudioError('Esperado TestSuiteEntity no XML.')
    if profile not in profiles(root):
        raise StudioError('Execution Profile inexistente.')
    if not browser.strip():
        raise StudioError('Escolhe o ambiente de execução.')
    if browser == 'Android' and not serial.strip():
        raise StudioError('Seleciona o dispositivo Android autorizado.')
    if not api_key.strip():
        raise StudioError('Introduz a API key KRE (ou define KATALON_API_KEY antes de abrir o editor).')
    # Only additional --config arguments; avoid silently changing the selected target.
    if any(not x.startswith('-') or x == '--config' for x in extra):
        raise StudioError('Configuração adicional inválida: usa -chave=valor.')
    reserved = {'projectpath','testsuitepath','testsuitecollectionpath','runmode','apikey','orgid','browsertype','deviceid','executionprofile','retry','propertiesfile','testsuitequery','testsuitecollectionquery','vmargs'}
    if any(x.lstrip('-').split('=',1)[0].lower() in reserved or '=' not in x for x in extra):
        raise StudioError('Argumento adicional reservado ou sem =valor.')
    cmd = [executable(launcher, 'katalonc'), '-noSplash', '-runMode=console',
           '-projectPath='+str(p.descriptor(root)), '-testSuitePath='+suite.relative_to(root).with_suffix('').as_posix(),
           '-browserType='+browser, '-executionProfile='+profile, '-retry=0', '-apiKey='+api_key]
    if browser == 'Android':
        cmd.append('-deviceId='+serial)
    if org.strip():
        cmd.append('-orgID='+org.strip())
    if extra:
        cmd += ['--config', *extra]
    return cmd


def groovy_command(root, path, launcher='groovy', classpath='', args=(), debug_port=None):
    path = p.inside(root, path)
    if path.suffix != '.groovy' or not path.is_file():
        raise StudioError('Seleciona um ficheiro Groovy existente.')
    cmd = [executable(launcher, 'groovy')]
    if classpath.strip():
        cmd += ['-cp', classpath]
    cmd += [str(path), *args]
    env = os.environ.copy()
    if debug_port is not None:
        if not 1024 <= int(debug_port) <= 65535:
            raise StudioError('Porta JDWP deve estar entre 1024 e 65535.')
        opts = env.get('JAVA_OPTS', '')
        if 'jdwp' in opts or '-Xrunjdwp' in opts:
            raise StudioError('JAVA_OPTS já contém configuração JDWP.')
        env['JAVA_OPTS'] = (opts+' -agentlib:jdwp=transport=dt_socket,server=y,suspend=y,address=127.0.0.1:'+str(debug_port)).strip()
    return cmd, env


def redact(s, secrets=()):
    for secret in secrets:
        if secret:
            s = s.replace(secret, '[REDACTED]')
    return s
