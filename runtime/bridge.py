#!/usr/bin/env python3
"""One Android keyword per process. stdout is a machine result; stderr is diagnostic."""
import base64, io, os, re, shlex, sys, time, uuid, json
from lxml import etree
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from android import Device, StudioError
from PIL import Image

class NotFound(StudioError): pass

def trace(event,*fields):
    if os.environ.get('NATIVE_EVENTS')=='1':
        print('@NATIVE\t'+event+''.join('\t'+base64.b64encode(str(x).encode()).decode() for x in fields),file=sys.stderr,flush=True)


def diagnostic(message):
    print(message,file=sys.stderr,flush=True)


def save_lookup_failure(device, tree, xp, reason, count):
    # Preserve the hierarchy actually used in the failed lookup, not a later dump.
    report=os.environ.get('NATIVE_REPORT')
    if not report:return
    try:
        folder=Path(report)/('lookup-'+uuid.uuid4().hex[:10]);folder.mkdir(parents=True)
        (folder/'hierarchy.xml').write_bytes(etree.tostring(tree.root,encoding='utf-8',xml_declaration=True,pretty_print=True))
        (folder/'lookup.json').write_text(json.dumps({'xpath':xp,'reason':reason,'matches':count,'serial':getattr(device,'serial',None)},ensure_ascii=False,indent=2),encoding='utf-8')
        try:device.screen().save(folder/'screen.png')
        except Exception as e:diagnostic('[Diagnóstico] Screenshot indisponível: '+str(e))
        diagnostic('[Diagnóstico XPath] '+str(folder))
    except Exception as e:diagnostic('[Diagnóstico] Não foi possível guardar: '+str(e))


def find(device, xp, timeout, absent=False):
    deadline=time.monotonic()+max(0, float(timeout))
    while True:
        tree=device.tree();found=tree.matches(xp)
        if absent and not found: return None
        if not absent and len(found)==1: return found[0]
        if not absent and len(found)>1:
            save_lookup_failure(device,tree,xp,'ambiguous',len(found))
            raise StudioError(f'XPath ambíguo ({len(found)}): {xp}; nenhum toque enviado')
        if time.monotonic()>=deadline:
            diagnostic(f'[XPath] {len(found)} correspondências; timeout {timeout}s: {xp}')
            save_lookup_failure(device,tree,xp,'timeout',len(found))
            raise NotFound(f'Condição não satisfeita: {xp}')
        time.sleep(.2)


def send_tap(device,x,y):
    diagnostic(f'[ADB TAP] Enviar input tap {x} {y} (dispositivo {getattr(device,"serial","?")})')
    device.tap(x,y)
    diagnostic('[ADB TAP] Comando concluído (não confirma mudança do ecrã).')


def size(d):
    return Image.open(io.BytesIO(d.run('exec-out','screencap','-p'))).size

def execute(d, op, args):
    if op=='tapPoint': send_tap(d,*map(int,args)); return ''
    if op=='size': return str(size(d)[int(args[0])])
    if op=='launch': d.execute({'kind':'launch','value':args[0]}); return ''
    if op=='close':
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+',args[0]): raise StudioError('Package inválido')
        d.run('shell','am','force-stop',args[0]); return ''
    if op=='back': d.key(4); return ''
    if op=='hideKeyboard':
        out=d.run('shell','dumpsys','input_method').decode(errors='replace')
        if re.search(r'\b(?:mInputShown|mIsInputViewShown)=true\b',out): d.key(4)
        elif not re.search(r'\b(?:mInputShown|mIsInputViewShown)=false\b',out): raise StudioError('Estado do teclado desconhecido; não foi enviado BACK')
        return ''
    if op=='swipe': d.run('shell','input','swipe',*[str(int(x)) for x in args]); return ''
    xp,timeout,*values=args
    if op in ('visible','absent'):
        try: find(d,xp,timeout,op=='absent'); return 'true'
        except NotFound: return 'false'
    try:n=find(d,xp,timeout)
    except StudioError:
        if op=='tap':diagnostic('[TAP] Nenhum toque enviado: localização do elemento falhou.')
        raise
    trace('TARGET',xp,n.attrs.get('resource-id',''),','.join(map(str,n.bounds)))
    if op=='tap':
        diagnostic(f'[TAP] 1 correspondência; resource-id={n.attrs.get("resource-id","")} bounds={n.bounds} clickable={n.attrs.get("clickable","?")} enabled={n.attrs.get("enabled","?")}')
        if n.attrs.get('enabled')=='false':raise StudioError('Elemento desativado; nenhum toque enviado.')
        send_tap(d,*n.center)
    elif op=='hold':
        x,y=map(str,n.center); d.run('shell','input','swipe',x,y,x,y,str(int(float(values[0])*1000)))
    elif op=='text': return n.attrs.get('text','')
    elif op=='attribute': return n.attrs.get(values[0],'')
    elif op in ('set','clear'):
        value=values[0] if values else ''
        if not value.isascii() or any(ord(c)<32 or ord(c)>126 for c in value) or '%s' in value: raise StudioError('ADB input text só suporta ASCII imprimível nesta versão')
        d.tap(*n.center); d.key('KEYCODE_MOVE_END')
        old=n.attrs.get('text','')
        if old: d.run('shell','input','keyevent',*(['KEYCODE_DEL']*min(len(old),500)))
        if value: d.run('shell','input','text',shlex.quote(value.replace(' ','%s')))
        actual=find(d,xp,timeout).attrs.get('text','')
        if op=='set' and actual!=value: raise StudioError('O texto introduzido não corresponde ao pretendido (hint/password/IME?)')
        if op=='clear' and actual: raise StudioError('Não foi possível confirmar campo vazio (hint/password/IME?)')
    else: raise StudioError('Keyword não implementado: '+op)
    return ''

def main():
    try:
        serial=os.environ.get('NATIVE_SERIAL','')
        if not serial: raise StudioError('Seleciona dispositivo Android (--serial)')
        op,*args=sys.argv[1:]; diagnostic('[Keyword] INÍCIO '+op); trace('ACTION_START',op,args[0] if args and op in ('visible','absent','tap','hold','text','attribute','set','clear') else '')
        result=execute(Device(os.environ.get('NATIVE_ADB','adb'),serial),op,args)
        trace('ACTION_END',op,'false' if result=='false' and op in ('visible','absent') else 'ok')
        diagnostic('[Keyword] FIM '+op+(' · resultado='+result if op in ('visible','absent') else ' · OK')); print(base64.b64encode(result.encode()).decode()); return 0
    except Exception as e:
        trace('ACTION_END',locals().get('op','?'),'error'); print(str(e),file=sys.stderr); return 1
if __name__=='__main__': raise SystemExit(main())
