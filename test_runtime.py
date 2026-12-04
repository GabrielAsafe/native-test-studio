import os, subprocess, sys, tempfile, unittest, shutil
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from android import Hierarchy, StudioError
import project, runner
from runtime.bridge import execute, find

XML=b'<hierarchy><node resource-id="add-product-button" text="Add" bounds="[100,800][500,900]" clickable="true"/></hierarchy>'
class FakeDevice:
    def __init__(self):self.actions=[]
    def tree(self):return Hierarchy(XML)
    def tap(self,x,y):self.actions.append((x,y))
    def run(self,*args):self.actions.append(args);return b''
    def key(self,key):self.actions.append(key)

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=project.new_project(Path(self.tmp.name)/'tests')
    def test_tap(self):
        d=FakeDevice();execute(d,'tap',["//*[@resource-id='add-product-button']",'0']);self.assertEqual(d.actions,[(300,850)])
    def test_tap_diagnostics_and_missing_element(self):
        import contextlib, io, json
        from PIL import Image
        d=FakeDevice();d.serial='fake';d.screen=lambda:Image.new('RGB',(100,100),'white')
        log=io.StringIO()
        with contextlib.redirect_stderr(log),patch.dict(os.environ,{'NATIVE_REPORT':str(self.root/'Reports')}):
            execute(d,'tap',["//*[@resource-id='add-product-button']",'0'])
            self.assertIn('[ADB TAP] Enviar input tap 300 850',log.getvalue())
            self.assertIn('[ADB TAP] Comando concluído',log.getvalue())
            log.truncate(0);log.seek(0)
            with self.assertRaises(StudioError):execute(d,'tap',["//*[@resource-id='missing']",'0'])
            self.assertIn('Nenhum toque enviado',log.getvalue())
            self.assertNotIn('[ADB TAP] Enviar',log.getvalue())
        self.assertEqual(d.actions,[(300,850)])
        evidence=next((self.root/'Reports').glob('lookup-*/lookup.json'))
        self.assertEqual(json.loads(evidence.read_text())['matches'],0)
        self.assertIn('add-product-button',(evidence.parent/'hierarchy.xml').read_text())
        self.assertTrue((evidence.parent/'screen.png').exists())
    def test_tap_failure_and_disabled_element(self):
        import contextlib, io
        d=FakeDevice();d.tree=lambda:Hierarchy(XML.replace(b'clickable="true"',b'clickable="true" enabled="false"'))
        with self.assertRaisesRegex(StudioError,'desativado'):execute(d,'tap',["//*[@text='Add']",'0'])
        self.assertEqual(d.actions,[])
        d.tree=lambda:Hierarchy(XML)
        def failed(*args):raise StudioError('ADB failed')
        d.tap=failed
        log=io.StringIO()
        with contextlib.redirect_stderr(log),self.assertRaisesRegex(StudioError,'ADB failed'):execute(d,'tap',["//*[@text='Add']",'0'])
        self.assertIn('[ADB TAP] Enviar',log.getvalue());self.assertNotIn('Comando concluído',log.getvalue())
    def test_visibility(self):
        d=FakeDevice();self.assertEqual(execute(d,'visible',["//*[@text='Add']",'0']),'true');self.assertEqual(execute(d,'visible',["//*[@text='Other']",'0']),'false');self.assertEqual(execute(d,'absent',["//*[@text='Other']",'0']),'true')
    def test_ambiguity_fails(self):
        d=FakeDevice();d.tree=lambda:Hierarchy(b'<hierarchy><node text="x" bounds="[0,0][1,1]"/><node text="x" bounds="[2,2][3,3]"/></hierarchy>')
        with self.assertRaisesRegex(StudioError,'ambíguo'):find(d,"//*[@text='x']",0)
    def test_hold_duration(self):
        d=FakeDevice();execute(d,'hold',["//*[@text='Add']",'0','2.5']);self.assertEqual(d.actions,[('shell','input','swipe','300','850','300','850','2500')])
    def test_suite_order_and_disabled(self):
        import xml.etree.ElementTree as ET
        for x in ('A','B','C'):project.create_case(self.root,x)
        suite=project.create_suite(self.root,'US3',['Test Cases/B.tc','Test Cases/A.tc','Test Cases/C.tc']);doc=ET.parse(suite);doc.findall('testCaseLink')[1].find('isRun').text='false';doc.write(suite)
        self.assertEqual([x.stem for x in runner.suite_cases(self.root,suite)],['B','C'])
    def test_suite_rejects_executable_hook(self):
        project.create_case(self.root,'A');suite=project.create_suite(self.root,'US3',['Test Cases/A.tc']);suite.with_suffix('.groovy').write_text('println "hello"')
        with self.assertRaisesRegex(StudioError,'hooks'):runner.suite_cases(self.root,suite)
    def test_katalon_generated_suite_hooks(self):
        import json
        for name in ('A','B'):
            project.create_case(self.root,name)
        suite=project.create_suite(self.root,'US1',['Test Cases/A.tc','Test Cases/B.tc'])
        hook=suite.with_suffix('.groovy')
        hook.write_text("""import static com.kms.katalon.core.testobject.ObjectRepository.findTestObject
import com.kms.katalon.core.annotation.SetUp
import com.kms.katalon.core.annotation.SetupTestCase
import com.kms.katalon.core.annotation.TearDown
import com.kms.katalon.core.annotation.TearDownTestCase

/** Generated Katalon suite template. */
@SetUp(skipped = true) // Set false to activate.
def setUp() {
    // Put your code here.
}
@TearDown(skipped = true)
def tearDown() {
    // Put your code here.
}
@SetupTestCase(skipped = true)
def setupTestCase() {
    // Put your code here.
}
@TearDownTestCase(skipped = true)
def tearDownTestCase() {
    // Put your code here.
}
""")
        original=hook.read_bytes()
        self.assertEqual([x.stem for x in runner.suite_cases(self.root,suite)],['A','B'])
        calls=[]
        def fake_check(cmd,**kwargs):
            if 'nativebridge.RunMain' in cmd:
                calls.append(cmd[-1])
        args=SimpleNamespace(project=str(self.root),target=str(suite),serial=None,adb='adb',debug=False,port=5005,classpath='unused',glue=None,fail_fast=False)
        with patch.object(runner,'tool',lambda x:x),patch.object(runner,'check',fake_check):
            self.assertEqual(runner.run(args),0)
        report=json.loads(next((self.root/'Reports').rglob('summary.json')).read_text())
        self.assertEqual([x['target'] for x in report['results']],['Test Cases/A.tc','Test Cases/B.tc'])
        self.assertEqual([x['status'] for x in report['results']],['PASS','PASS'])
        self.assertEqual(len(calls),2)
        self.assertEqual(hook.read_bytes(),original)

    def test_suite_setup_case_annotation_spellings(self):
        project.create_case(self.root,'A')
        suite=project.create_suite(self.root,'US1',['Test Cases/A.tc'])
        hook=suite.with_suffix('.groovy')
        for annotation in ('SetupTestCase','SetUpTestCase'):
            with self.subTest(annotation=annotation):
                hook.write_text(f'@{annotation}(skipped = true)\ndef setupTestCase() {{ /* empty */ }}')
                self.assertEqual([x.stem for x in runner.suite_cases(self.root,suite)],['A'])
                hook.write_text(f'@{annotation}(skipped = false)\ndef setupTestCase() {{ println "active" }}')
                with self.assertRaisesRegex(StudioError,'hooks'):
                    runner.suite_cases(self.root,suite)

    def test_artifacts(self):
        from execution import artifact
        s=project.create_case(self.root,'A');self.assertEqual(artifact(self.root,s)[0],'case');self.assertEqual(artifact(self.root,'Test Cases/A.tc')[0],'case')
    def test_source_scope(self):
        root=self.root
        repo=root/'Include/scripts/groovy/repo';repo.mkdir(parents=True,exist_ok=True)
        a=repo/'A.groovy';a.write_text('class A {}');b=repo/'B.groovy';b.write_text('class B {}')
        self.assertEqual(runner.selected_sources(root,'groovy',a,None),[])
        self.assertEqual(runner.selected_sources(root,'case',a,None),[a,b])
        self.assertEqual(runner.selected_sources(root,'case',a,[str(a)]),[a])
        with self.assertRaises(StudioError):runner.selected_sources(root,'case',a,['../outside.groovy'])
    def test_tap_point(self):
        d=FakeDevice();execute(d,'tapPoint',['10','20']);self.assertEqual(d.actions,[(10,20)])
    def test_report_and_suite_failure(self):
        import json
        for x in ('A','B'):project.create_case(self.root,x)
        suite=project.create_suite(self.root,'US3',['Test Cases/A.tc','Test Cases/B.tc']); originals={x:x.read_bytes() for x in self.root.rglob('*') if x.is_file()}
        calls=[]
        def fake_check(cmd,**kw):
            if 'nativebridge.RunMain' in cmd:
                calls.append(cmd[-1]);
                if len(calls)==1:raise StudioError('intentional fail')
        args=SimpleNamespace(project=str(self.root),target=str(suite),serial=None,adb='adb',debug=False,port=5005,classpath='unused',glue=None,fail_fast=False)
        with patch.object(runner,'tool',lambda x:x),patch.object(runner,'check',fake_check):self.assertEqual(runner.run(args),1)
        report=json.loads(next((self.root/'Reports').rglob('summary.json')).read_text());self.assertEqual([x['status'] for x in report['results']],['FAIL','PASS']);self.assertEqual(report['status'],'FAIL');self.assertTrue(all(x.read_bytes()==b for x,b in originals.items()))

@unittest.skipUnless(shutil.which('javac') and shutil.which('java'),'JDK required')
class JavaBridgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.base=Path(cls.tmp.name);cls.classes=cls.base/'classes';cls.classes.mkdir()
        cls.root=project.new_project(cls.base/'project');project.make_object(cls.root,'AutoReact/Inventory/Add',"//*[@resource-id='add-product-button']")
        cls.adb=cls.base/'fake-adb';cls.log=cls.base/'adb.log'
        cls.adb.write_text('#!'+sys.executable+'\nimport sys,os\na=sys.argv[1:]\nif a[:2]==["-s","fake"]:a=a[2:]\nif a==["devices"]:print("List of devices attached\\nfake\\tdevice")\nelif a[:2]==["exec-out","cat"]:sys.stdout.buffer.write('+repr(XML)+')\nelif a[:3]==["shell","input","tap"]:\n with open(os.environ["FAKE_LOG"],"a") as f:f.write(" ".join(a)+"\\n")\nelif a[:2] in (["shell","uiautomator"],["shell","rm"]):pass\nelse:sys.exit(2)\n');cls.adb.chmod(0o755)
        harness=cls.base/'Harness.java';harness.write_text('''import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords;
import com.kms.katalon.core.testobject.*;
import com.kms.katalon.core.enums.mobile.LocatorStrategy;
import com.kms.katalon.core.model.FailureHandling;
public class Harness {
 public static void main(String[] args) {
  var x=ObjectRepository.findTestObject("AutoReact/Inventory/Add");
  MobileBuiltInKeywords.tap(x,0);
  if(!MobileBuiltInKeywords.verifyElementVisible(x,0))throw new AssertionError();
  var y=new MobileTestObject("missing"); y.setLocatorStrategy(LocatorStrategy.XPATH); y.setLocatorValue(LocatorStrategy.XPATH,"//*[@text='missing']");
  if(MobileBuiltInKeywords.verifyElementVisible(y,0,FailureHandling.OPTIONAL))throw new AssertionError();
  if(!MobileBuiltInKeywords.verifyElementNotExist(y,0))throw new AssertionError();
 }
}''')
        fail=cls.base/'FailHarness.java';fail.write_text('''import com.kms.katalon.core.util.KeywordUtil;
public class FailHarness {public static void main(String[] args){KeywordUtil.markFailed("intentional failure");System.out.println("continued");}}''')
        compat=cls.base/'CompatHarness.java';compat.write_text('''import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords;
import com.kms.katalon.core.mobile.helper.MobileElementCommonHelper;
import com.kms.katalon.core.testobject.*;
import com.kms.katalon.core.testobject.MobileTestObject.MobileLocatorStrategy;
import com.kms.katalon.core.annotation.Keyword;
import com.kms.katalon.core.checkpoint.Checkpoint;
import static com.kms.katalon.core.checkpoint.CheckpointFactory.findCheckpoint;
import static com.kms.katalon.core.testcase.TestCaseFactory.findTestCase;
import static com.kms.katalon.core.testdata.TestDataFactory.findTestData;
import internal.GlobalVariable;
public class CompatHarness {
 @Keyword public static void main(String[] args) {
  var old=new MobileTestObject("old");old.setMobileLocatorStrategy(MobileLocatorStrategy.XPATH);old.setMobileLocator("//*[@text='Add']");
  MobileBuiltInKeywords.tap(old,0);
  var props=new TestObject("props");props.addProperty("resource-id",ConditionType.EQUALS,"add-product-button");props.addProperty("text",ConditionType.CONTAINS,"Ad");
  if(!MobileBuiltInKeywords.verifyElementVisible(props,0))throw new AssertionError("props");
  MobileElementCommonHelper.tapAtPosition(10,20);
  try{findCheckpoint("missing");throw new AssertionError("unsupported did not fail");}catch(UnsupportedOperationException ok){}
  try{findTestCase("missing");throw new AssertionError();}catch(UnsupportedOperationException ok){}
  try{findTestData("missing");throw new AssertionError();}catch(UnsupportedOperationException ok){}
  try{new TestObject("unsupported").addProperty("text",ConditionType.MATCHES_REGEX,".*").xpath();throw new AssertionError();}catch(UnsupportedOperationException ok){}
  System.out.println("compat-ok");
 }
}''')
        subprocess.run(['javac','-g','-d',str(cls.classes),*map(str,(runner.RUNTIME/'src').rglob('*.java')),str(harness),str(fail),str(compat)],check=True)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_real_java_to_python_to_fake_adb(self):
        env=dict(os.environ,NATIVE_PYTHON=sys.executable,NATIVE_BRIDGE=str(runner.RUNTIME/'bridge.py'),NATIVE_ADB=str(self.adb),NATIVE_SERIAL='fake',NATIVE_PROJECT=str(self.root),FAKE_LOG=str(self.log))
        r=subprocess.run(['java','-cp',str(self.classes),'nativebridge.RunMain','script','Harness'],env=env,capture_output=True,text=True,timeout=25);self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('shell input tap 300 850',self.log.read_text());self.assertIn('[WARN]',r.stdout)
    def test_legacy_and_properties(self):
        env=dict(os.environ,NATIVE_PYTHON=sys.executable,NATIVE_BRIDGE=str(runner.RUNTIME/'bridge.py'),NATIVE_ADB=str(self.adb),NATIVE_SERIAL='fake',NATIVE_PROJECT=str(self.root),FAKE_LOG=str(self.log))
        r=subprocess.run(['java','-cp',str(self.classes),'nativebridge.RunMain','script','CompatHarness'],env=env,capture_output=True,text=True,timeout=25)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('compat-ok',r.stdout);self.assertIn('shell input tap 10 20',self.log.read_text())
    def test_generated_testcase_imports(self):
        # Compile and load all three types reported by the real TC18_US3 log.
        src=self.base/'GeneratedImports.java'
        src.write_text('''import com.kms.katalon.core.llm.keyword.LlmKeywords;
import com.kms.katalon.core.testng.keyword.TestNGBuiltinKeywords;
import com.kms.katalon.core.windows.keyword.WindowsBuiltinKeywords;
public class GeneratedImports {
 public static void main(String[] args) throws Exception {
  for (Class<?> type : new Class<?>[]{LlmKeywords.class, TestNGBuiltinKeywords.class, WindowsBuiltinKeywords.class}) {
   try { type.getConstructor().newInstance(); throw new AssertionError("Unexpected success"); }
   catch(java.lang.reflect.InvocationTargetException e) {
    if (!(e.getCause() instanceof UnsupportedOperationException)) throw e;
   }
  }
  System.out.println("imports-ok");
 }
}''',encoding='utf-8')
        subprocess.run(['javac','-cp',str(self.classes),'-d',str(self.classes),str(src)],check=True)
        r=subprocess.run(['java','-cp',str(self.classes),'GeneratedImports'],capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('imports-ok',r.stdout)
    def test_continue_failure_sets_exit_code(self):
        r=subprocess.run(['java','-cp',str(self.classes),'nativebridge.RunMain','script','FailHarness'],capture_output=True,text=True);self.assertEqual(r.returncode,1);self.assertIn('continued',r.stdout)
if __name__=='__main__':unittest.main()
