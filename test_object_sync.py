import os, shutil, subprocess, tempfile, unittest
from pathlib import Path
import project, object_sync as s
from android import StudioError

class SyncTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=project.new_project(Path(self.tmp.name)/'tests');self.react=Path(self.tmp.name)/'mobile';(self.react/'src').mkdir(parents=True)
    def tearDown(self):self.tmp.cleanup()
    def row(self,tag='Text',text='A minha despensa',attrs=None,kind='text',clickable=False,screen='InventoryScreen',line=1,dynamic=None):
        return dict(tag=tag,text=text,attrs=attrs or {},kind=kind,clickable=clickable,screen=screen,line=line,dynamic=dynamic or [],source='src/'+screen+'.tsx')
    def run_sync(self,rows,**kwargs):return s.sync(self.root,self.react,inventory={'elements':rows,'diagnostics':[]},**kwargs)
    def test_semantic_names_aliases_and_id_xpath(self):
        rows=[self.row(),self.row('Pressable','Adicionar produto',{'testID':'add-product-button'},'button',True)]
        r=self.run_sync(rows,package='com.example.app');self.assertEqual(r['written'],2)
        self.assertIn('text_a_minha_despensa',r['aliases']);self.assertIn('button_adicionar_produto',r['aliases']);self.assertIn('add-product-button',r['aliases'])
        f=self.root/'Object Repository'/r['aliases']['button_adicionar_produto'];self.assertIn('com.example.app:id/add-product-button',f.with_suffix('.rs').read_text())
        code=(self.root/s.ALIAS_PATH).read_text();self.assertIn('findTestObject(PATHS[alias], params)',code);self.assertEqual(self.run_sync(rows,package='com.example.app')['written'],0)
    def test_legacy_reuse(self):
        old=project.make_object(self.root,'AutoReact/InventoryScreen/add-product-button',"//*[@resource-id='add-product-button']");raw=old.read_bytes()
        r=self.run_sync([self.row('Button','Adicionar produto',{'testID':'add-product-button'},'button',True)],package='com.example.app')
        self.assertEqual(r['written'],0);self.assertEqual(r['aliases']['button_adicionar_produto'],'AutoReact/InventoryScreen/add-product-button');self.assertEqual(old.read_bytes(),raw)
        self.assertIn('button_adicionar_produto',s.write_aliases(self.root)[0])
    def test_warnings_filters_strict(self):
        rows=[self.row('Pressable','Guardar',{},'button',True),self.row('TouchableOpacity','Outro',{'testID':None},'button',True,screen='Other',dynamic=['testID'])]
        a=self.run_sync(rows,strict=True);self.assertTrue(a['blocked']);self.assertFalse((self.root/s.ALIAS_PATH).exists());self.assertEqual(a['active_warnings'],2)
        b=self.run_sync(rows,strict=True,exclude=['src/Inventory*'],ignore=['CLICKABLE_DYNAMIC_TESTID']);self.assertFalse(b['blocked']);self.assertEqual(b['suppressed_warnings'],2)
    def test_missing_id_even_with_label(self):
        a=self.run_sync([self.row('Button','Guardar',{'accessibilityLabel':'Guardar'},'button',True)]);self.assertEqual(a['active_warnings'],1);self.assertEqual(a['written'],1)
    def test_ambiguity_and_full_paths(self):
        project.make_object(self.root,'A/Save',"//*[@text='A']");project.make_object(self.root,'B/Save',"//*[@text='B']")
        m,a=s.write_aliases(self.root);self.assertNotIn('save',m);self.assertEqual(a['save'],['A/Save','B/Save']);self.assertEqual(m['a/save'],'A/Save');self.assertEqual(m['A/Save'],'A/Save')
    def test_preview_and_no_overwrite(self):
        a=self.run_sync([self.row()],write=False);self.assertEqual(a['written'],0);self.assertFalse((self.root/s.ALIAS_PATH).exists())
        project.atomic(self.root/s.ALIAS_PATH,'// my code')
        with self.assertRaises(StudioError):self.run_sync([self.row()])
        self.assertEqual((self.root/s.ALIAS_PATH).read_text(),'// my code');self.assertFalse(list((self.root/'Object Repository').rglob('*.rs')))
    def test_persistent_config(self):
        cfg={'enabled':True,'react':str(self.react),'strict':False};s.save_config(self.root,cfg);self.assertEqual(s.load_config(self.root),cfg);before=s.fingerprint(self.root,cfg);(self.react/'src'/'A.tsx').write_text('<Text>ok</Text>');self.assertNotEqual(before,s.fingerprint(self.root,cfg))
    def test_legacy_variants_and_ui_capture(self):
        dynamic=self.row('Pressable','Option',{'testID':None},'button',True,dynamic=['testID'])
        inventory={'elements':[dynamic],'diagnostics':[]}
        legacy={'elements':[{'tag':'Pressable','source':dynamic['source'],'line':1,'variants':[{'value':'option-one'},{'value':'option-two'}]}]}
        merged=s.merge_legacy_inventory(inventory,legacy,self.react)
        capture=Path(self.tmp.name)/'capture.xml';capture.write_text('<hierarchy><node resource-id="option-one"/><node resource-id="option-one"/></hierarchy>')
        report=s.sync(self.root,self.react,inventory=merged,ui_xml=[capture]);self.assertEqual(report['written'],2);self.assertEqual(report['warnings'][0]['code'],'AMBIGUOUS_XPATH');self.assertIn('option-two',report['aliases'])
    @unittest.skipUnless(shutil.which('node') and shutil.which('npm'),'Node required')
    def test_real_typescript_parser(self):
        npm=subprocess.run(['npm','root','-g'],capture_output=True,text=True,check=True).stdout.strip();ts=Path(npm)/'typescript'
        if not ts.is_dir():self.skipTest('TypeScript not installed in test environment')
        (self.react/'node_modules').mkdir();(self.react/'node_modules'/'typescript').symlink_to(ts,target_is_directory=True)
        (self.react/'src'/'InventoryScreen.tsx').write_text('''export const Screen=()=> <View><Text>A minha despensa</Text><Pressable testID="add-product-button" onPress={()=>{}}><Text>Adicionar produto</Text></Pressable><View onPress={()=>{}} accessibilityLabel="Guardar"/><TouchableOpacity testID={`row-${id}`} /><Button title="Fechar"/></View>''')
        r=s.sync(self.root,self.react);self.assertIn('text_a_minha_despensa',r['aliases']);self.assertIn('button_adicionar_produto',r['aliases']);self.assertEqual(r['active_warnings'],3)

@unittest.skipUnless(shutil.which('javac') and shutil.which('java'),'JDK required')
class RepositoryTests(unittest.TestCase):
    def test_java_paths_unique_and_ambiguous(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);root=project.new_project(base/'tests');classes=base/'classes';classes.mkdir();project.make_object(root,'Deep/A/Add',"//*[@text='Add']");project.make_object(root,'Deep/A/Save',"//*[@text='Save A']");project.make_object(root,'Deep/B/Save',"//*[@text='Save B']")
            src=base/'RepoHarness.java';src.write_text('''import com.kms.katalon.core.testobject.ObjectRepository;
public class RepoHarness{public static void main(String[] args){
 if(!ObjectRepository.findTestObject("Add").xpath().equals("//*[@text='Add']"))throw new AssertionError();
 if(!ObjectRepository.findTestObject("Object Repository/Deep/A/Save.rs").xpath().equals("//*[@text='Save A']"))throw new AssertionError();
 try{ObjectRepository.findTestObject("Save");throw new AssertionError();}catch(IllegalArgumentException ex){if(!ex.getMessage().contains("ambíguo"))throw ex;}
 try{ObjectRepository.findTestObject("../outside");throw new AssertionError();}catch(IllegalArgumentException ok){}
 }}''')
            subprocess.run(['javac','-d',str(classes),*map(str,(s.HOME/'runtime/src').rglob('*.java')),str(src)],check=True,capture_output=True)
            result=subprocess.run(['java','-cp',str(classes),'RepoHarness'],env=dict(os.environ,NATIVE_PROJECT=str(root)),capture_output=True,text=True);self.assertEqual(result.returncode,0,result.stderr)
if __name__=='__main__':unittest.main()
