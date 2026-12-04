import tempfile, unittest, xml.etree.ElementTree as ET
from pathlib import Path
from project import *
from android import Hierarchy

class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.base=Path(self.tmp.name); self.root=new_project(self.base/'tests')
    def test_structure(self):
        for d in DIRS:self.assertTrue((self.root/d).is_dir(),d)
        self.assertEqual(ET.parse(descriptor(self.root)).getroot().tag,'Project')
    def test_new_existing_rejected(self):
        with self.assertRaises(StudioError):new_project(self.root)
    def test_case_pair(self):
        f=self.root/'Include/features/US3.feature'; original=b'Feature: Inventory\r\n'; f.write_bytes(original)
        script=create_case(self.root,'Inventory/TC18_US3',f); tc=self.root/'Test Cases/Inventory/TC18_US3.tc'
        self.assertEqual(case_script(self.root,tc),script); self.assertIn("CucumberKW.runFeatureFile('Include/features/US3.feature')",script.read_text()); self.assertEqual(f.read_bytes(),original); self.assertEqual(validate(self.root),[])
    def test_case_no_empty_pass(self):
        self.assertIn('assert false',create_case(self.root,'TC').read_text())
    def test_case_collision(self):
        script=create_case(self.root,'TC'); original=script.read_bytes()
        with self.assertRaises(StudioError):create_case(self.root,'TC')
        self.assertEqual(script.read_bytes(),original)
    def test_suite(self):
        create_case(self.root,'TC'); suite=create_suite(self.root,'US3',['Test Cases/TC.tc']); self.assertEqual(ET.parse(suite).findtext('.//testCaseId'),'Test Cases/TC'); self.assertEqual(validate(self.root),[])
    def test_objects(self):
        xp=testid_xpath('add-product-button','com.simpdabelle.smartpantry'); f=make_object(self.root,'AutoReact/Inventory/button',xp); self.assertEqual(ET.parse(f).findtext('locator'),xp); self.assertEqual(validate(self.root),[])
        with self.assertRaises(StudioError):make_object(self.root,'AutoReact/Inventory/button',xp)
    def test_xpath_quoted_and_prefixed(self):
        tree=Hierarchy(b'<hierarchy><node resource-id="com.example.app:id/abc" bounds="[0,0][5,5]"/><node resource-id="a\'&quot;b" bounds="[5,5][10,10]"/></hierarchy>')
        self.assertEqual(len(tree.matches(testid_xpath('abc','com.example.app'))),1); self.assertEqual(len(tree.matches(testid_xpath('a\'"b'))),1)
    def test_clone(self):
        s=create_case(self.root,'TC'); s.write_bytes(b'// keep exact\r\n'); (self.root/'Reports/report.txt').write_text('ignore'); clone=new_project(self.base/'clone',self.root,True)
        self.assertEqual((clone/s.relative_to(self.root)).read_bytes(),s.read_bytes()); self.assertFalse((clone/'Reports/report.txt').exists()); self.assertNotEqual(ET.parse(descriptor(self.root)).findtext('UUID'),ET.parse(descriptor(clone)).findtext('UUID'))
    def test_blank_template(self):
        create_case(self.root,'TC'); template=new_project(self.base/'fresh',self.root); self.assertFalse(list((template/'Test Cases').glob('*.tc'))); self.assertTrue((template/'Profiles/default.glbl').exists())
    def test_escape(self):
        with self.assertRaises(StudioError):make_object(self.root,'../escape','//*')
    def test_missing_sync_dependency(self):
        script=self.base/'sync_katalon_objects.py'; script.touch(); (self.base/'src').mkdir()
        with self.assertRaisesRegex(StudioError,'tsx_inventory'):sync_command(script,self.base,self.root)
        (self.base/'tsx_inventory.cjs').touch(); (self.base/'common_steps_codegen.py').touch(); self.assertIn('--write-common',sync_command(script,self.base,self.root,True,True))
    def test_missing_pair(self):
        s=create_case(self.root,'TC'); s.unlink(); self.assertTrue(validate(self.root))

if __name__=='__main__':unittest.main()
