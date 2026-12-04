"""Opt-in end-to-end Groovy/Cucumber/JDI smoke, requiring Maven dependencies.

Run on Fedora: NATIVE_GROOVY_TEST=1 python -m unittest -v test_groovy_debug
No real device is required. NATIVE_TEST_CLASSPATH optionally replaces Maven.
"""
import os, queue, signal, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from debug_protocol import event, breakpoint_command
from demo import create

ROOT=Path(__file__).resolve().parent

@unittest.skipUnless(os.environ.get('NATIVE_GROOVY_TEST')=='1','Opt-in real Groovy/Cucumber test')
class GroovyDebugSmoke(unittest.TestCase):
    def test_testcase_feature_groovy_breakpoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=create(Path(tmp)/'demo'); src=root/'Include/scripts/groovy/repo/Smoke.groovy'
            line=next(i for i,s in enumerate(src.read_text().splitlines(),1) if 'total += value' in s)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            # Missing adb executable ensures no physical Android can be selected.
            args=[sys.executable,str(ROOT/'runner.py'),'--project',str(root),'--target','Test Cases/TC02_Cucumber.tc','--debug','--port',str(port),'--adb',str(Path(tmp)/'no-adb')]
            if os.environ.get('NATIVE_TEST_CLASSPATH'):args+=['--classpath',os.environ['NATIVE_TEST_CLASSPATH']]
            processes=[];lines=[]
            def launch(cmd):
                proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1,start_new_session=True);processes.append(proc);q=queue.Queue()
                def read():
                    for row in proc.stdout:lines.append(row);q.put(row)
                    q.put(None)
                threading.Thread(target=read,daemon=True).start();return proc,q
            def wait(q,predicate,timeout=60):
                until=time.monotonic()+timeout
                while time.monotonic()<until:
                    try:row=q.get(timeout=max(.01,until-time.monotonic()))
                    except queue.Empty:break
                    if row is None:break
                    result=predicate(row)
                    if result:return result
                self.fail('Evento não recebido. Log:\n'+''.join(lines[-100:]))
            def expect(kind):
                def match(row):
                    msg=event(row,'@DEBUG')
                    if msg and msg[0]=='ERROR':self.fail(str(msg))
                    return msg if msg and msg[0]==kind else None
                return match
            try:
                runner,rq=launch(args);wait(rq,lambda s:'Listening for transport dt_socket' in s,180)
                ctrl,cq=launch(['java','--add-modules','jdk.jdi',str(ROOT/'runtime/debug/DebugController.java'),str(port)])
                def send(text):ctrl.stdin.write(text+'\n');ctrl.stdin.flush()
                wait(cq,expect('READY'));send(breakpoint_command(src,line));wait(cq,expect('REGISTERED'));send('arm 1');wait(cq,expect('ARMED'));wait(cq,expect('BOUND'))
                stopped=wait(cq,expect('PAUSED'))[1];self.assertEqual(stopped[1],'repo.Smoke');self.assertEqual(stopped[3],str(line))
                wait(cq,expect('LOCALS'));wait(cq,expect('STACK'));send('cont');wait(cq,expect('ENDED'))
                self.assertEqual(runner.wait(timeout=60),0,''.join(lines[-100:]));self.assertEqual(ctrl.wait(timeout=15),0)
            finally:
                for proc in reversed(processes):
                    if proc.poll() is None:
                        try:os.killpg(proc.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        proc.wait()
                    for stream in (proc.stdin,proc.stdout):stream.close()

if __name__=='__main__':unittest.main()
