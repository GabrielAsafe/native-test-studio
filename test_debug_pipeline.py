"""Debug/inspector regression tests. No real device, Groovy or Maven required."""
import base64, json, os, queue, shutil, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from android import Hierarchy, Device, hierarchy_lock, HierarchyBusy
from capture import inspect_snapshot, same_frame, preferred_hit
from debug_protocol import event, source_file, source_key, breakpoint_command, load_breakpoints, save_breakpoints
import project

ROOT=Path(__file__).resolve().parent
XML=b'<hierarchy><node bounds="[0,0][100,200]" resource-id="root" clickable="true"><node bounds="[10,20][90,60]" resource-id="add-product-button" clickable="true"><node bounds="[15,25][80,50]" text="Add"/></node></node></hierarchy>'
AFTER=b'<hierarchy><node bounds="[0,0][100,200]" resource-id="form"><node bounds="[10,20][90,60]" resource-id="product-name-input"/></node></hierarchy>'

class CaptureTests(unittest.TestCase):
    def test_pair_and_hover(self):
        class Fake:
            def screen(self):return Image.new('RGB',(100,200),'white')
            def tree(self,inspector=False):return Hierarchy(XML)
        result=inspect_snapshot(Fake());self.assertIsNotNone(result.hierarchy)
        self.assertEqual(preferred_hit(result.hierarchy.hits(20,30)).attrs['resource-id'],'add-product-button')
        self.assertTrue(same_frame(result.image,Image.new('RGB',(100,200),'white')))
    def test_changed_screen_rejects_stale_tree(self):
        class Fake:
            i=0
            def screen(self):self.i+=1;return Image.new('RGB',(100,200),'white' if self.i==1 else 'blue')
            def tree(self,inspector=False):return Hierarchy(XML)
        self.assertIsNone(inspect_snapshot(Fake()).hierarchy)
    @unittest.skipUnless(sys.platform.startswith('linux'),'Linux file lock')
    def test_inspector_does_not_wait_on_runtime_tree(self):
        with hierarchy_lock('native-test-lock'):
            with self.assertRaises(HierarchyBusy):
                with hierarchy_lock('native-test-lock',inspector=True):pass
    def test_protocol_and_source_mapping(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=project.new_project(Path(tmp)/'test');src=root/'Include/scripts/groovy/repo/US3.groovy';src.parent.mkdir(parents=True,exist_ok=True);src.write_text('package repo\nclass US3 {}')
            self.assertEqual(source_file(root,'repo.US3$_closure1','repo/US3.groovy'),src)
            self.assertIsNone(source_file(root,'other.US3','other/US3.groovy'))
            line='@DEBUG\tPAUSED\t'+base64.b64encode('olá'.encode()).decode()+'\n'
            self.assertEqual(event(line,'@DEBUG'),('PAUSED',['olá']));self.assertIsNone(event('@DEBUG\tPAUSED\t!','@DEBUG'))

    def test_breakpoints_persist_by_source_not_class_name(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
            root=project.new_project(Path(tmp)/'test');src=root/'Include/scripts/groovy/repo/US3.groovy';src.parent.mkdir(parents=True,exist_ok=True)
            src.write_text('/* class Wrong {} */\npackage repo\nclass Real {}\n')
            self.assertEqual(source_key(src),'repo/US3.groovy')
            save_breakpoints(root,{(str(src),3):'repo/US3.groovy'})
            self.assertEqual(load_breakpoints(root),{(str(src),3):'repo/US3.groovy'})
            other=project.new_project(Path(tmp)/'other');self.assertEqual(load_breakpoints(other),{})
            save_breakpoints(root,{});self.assertEqual(load_breakpoints(root),{})

@unittest.skipUnless(shutil.which('java') and shutil.which('javac'),'JDK required')
class RealDebugTests(unittest.TestCase):
    def test_breakpoint_step_mobile_and_capture(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp);classes=tmp/'classes';classes.mkdir();state=tmp/'state';state.write_text('before')
            for name,color in [('before','white'),('after','blue')]:Image.new('RGB',(100,200),color).save(tmp/(name+'.png'))
            adb=tmp/'fake-adb';adb.write_text('#!'+sys.executable+'\n'+'''import sys, pathlib
base=pathlib.Path(__file__).parent
state=base/'state'; a=sys.argv[1:]
if a[:2]==['-s','fake']:a=a[2:]
if a[:2]==['exec-out','cat']:sys.stdout.buffer.write('''+repr(XML)+''' if state.read_text()=='before' else '''+repr(AFTER)+''')
elif a[:2]==['exec-out','screencap']:sys.stdout.buffer.write((base/(state.read_text()+'.png')).read_bytes())
elif a[:3]==['shell','input','tap']:state.write_text('after')
elif a[:2] in (['shell','uiautomator'],['shell','rm']):pass
else:sys.exit(2)
''');adb.chmod(0o755)
            src=tmp/'DebugDemo.java';src.write_text('''package repo;
import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords;
import com.kms.katalon.core.testobject.MobileTestObject;
import com.kms.katalon.core.enums.mobile.LocatorStrategy;
public class DebugDemo {
 public static void main(String[] args) {
  int x = 7;
  MobileTestObject obj = new MobileTestObject("add");
  obj.setLocatorStrategy(LocatorStrategy.XPATH);
  obj.setLocatorValue(LocatorStrategy.XPATH,"//*[@resource-id='add-product-button']");
  MobileBuiltInKeywords.tap(obj,0);
  x += 2;
  helper(x);
  System.out.println("done " + x);
 }
 static void helper(int n) {
  int y = n + 1;
  System.out.println("helper " + y);
 }
}
''')
            subprocess.run(['javac','-g','-d',str(classes),*map(str,(ROOT/'runtime/src').rglob('*.java')),str(src)],check=True,capture_output=True,timeout=40)
            with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            env=dict(os.environ,NATIVE_PYTHON=sys.executable,NATIVE_BRIDGE=str(ROOT/'runtime/bridge.py'),NATIVE_ADB=str(adb),NATIVE_SERIAL='fake',NATIVE_EVENTS='1')
            jvm=subprocess.Popen(['java',f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=y,address=127.0.0.1:{port}','-cp',str(classes),'repo.DebugDemo'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env=env)
            ctrl=None
            try:
                self.assertIn('Listening for transport',jvm.stdout.readline())
                ctrl=subprocess.Popen(['java','--add-modules','jdk.jdi',str(ROOT/'runtime/debug/DebugController.java'),str(port)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,bufsize=1)
                q=queue.Queue()
                def read():
                    for line in ctrl.stdout:q.put(line)
                    q.put(None)
                threading.Thread(target=read,daemon=True).start()
                def wait(kind):
                    deadline=time.monotonic()+25
                    while time.monotonic()<deadline:
                        line=q.get(timeout=max(.01,deadline-time.monotonic()));self.assertIsNotNone(line,'Debugger exited')
                        msg=event(line,'@DEBUG')
                        if msg and msg[0]=='ERROR':self.fail(str(msg))
                        if msg and msg[0]==kind:return msg[1]
                    self.fail('Missing '+kind)
                def cmd(x):ctrl.stdin.write(x+'\n');ctrl.stdin.flush()
                wait('READY');cmd('arm 0');wait('ARM_FAILED');self.assertEqual(state.read_text(),'before');cmd(breakpoint_command(src,11));wait('REGISTERED');cmd('arm 1');self.assertEqual(wait('ARMED'),['1']);wait('RUNNING');wait('BOUND');self.assertEqual(wait('PAUSED')[3],'11');self.assertIn('x = 7',wait('LOCALS')[0]);wait('STACK')
                device=Device(str(adb),'fake');before=inspect_snapshot(device);self.assertEqual(preferred_hit(before.hierarchy.hits(20,30)).attrs['resource-id'],'add-product-button')
                cmd('next');wait('RUNNING');self.assertEqual(wait('PAUSED')[3],'12');wait('LOCALS');wait('STACK')
                after=inspect_snapshot(device);self.assertEqual(preferred_hit(after.hierarchy.hits(20,30)).attrs['resource-id'],'product-name-input');self.assertFalse(same_frame(before.image,after.image))
                cmd('next');wait('RUNNING');self.assertEqual(wait('PAUSED')[3],'13');self.assertIn('x = 9',wait('LOCALS')[0]);wait('STACK')
                cmd('step');wait('RUNNING');self.assertEqual(wait('PAUSED')[3],'17');wait('LOCALS');wait('STACK');cmd('out');wait('RUNNING');self.assertEqual(wait('PAUSED')[3],'14');wait('LOCALS');wait('STACK')
                cmd('cont');wait('ENDED');output=jvm.communicate(timeout=10)[0];self.assertEqual(jvm.returncode,0,output);self.assertIn('done 9',output);self.assertTrue(any(event(line,'@NATIVE') and event(line,'@NATIVE')[0]=='TARGET' for line in output.splitlines()));self.assertEqual(ctrl.wait(timeout=10),0)
            finally:
                for proc in (jvm,ctrl):
                    if proc is not None:
                        if proc.poll() is None:proc.kill();proc.wait()
                        for stream in (proc.stdin,proc.stdout,proc.stderr):
                            if stream:stream.close()

if __name__=='__main__':unittest.main()
