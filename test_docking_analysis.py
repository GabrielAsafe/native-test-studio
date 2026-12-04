import os, shutil, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from analysis_engine import Analyzer, diagnostics, Problem
import project

class CompilerTests(unittest.TestCase):
    def test_java_types_void_syntax_unsaved(self):
        if not shutil.which('javac'):self.skipTest('JDK required')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'Example.java';original='public class Example {}';src.write_text(original)
            analyzer=Analyzer()
            try:
                code='public class Example {\n void tap() {}\n void accept(String s) {}\n void go() {\n accept(tap());\n int n = "wrong";\n }\n}'
                problems,status=analyzer.analyze(root,src,code);self.assertEqual({q.line for q in problems},{5,6},(problems,status));self.assertTrue(all(q.severity=='error' for q in problems));self.assertTrue(any('void' in q.message for q in problems));self.assertEqual(src.read_text(),original)
                problems,status=analyzer.analyze(root,src,'public class Example { int x = ; }');self.assertTrue(problems,(problems,status));self.assertEqual(problems[0].line,1)
                problems,status=analyzer.analyze(root,src,original);self.assertFalse(problems);self.assertIn('concluída',status)
            finally:analyzer.close()
    def test_diagnostics_parse(self):
        import base64
        path='/tmp/T.groovy';enc=lambda s:base64.b64encode(s.encode()).decode();log=path+': 3: [Static type checking] - Cannot find matching method.\n@PROBLEM\t'+enc(path)+'\t4\t2\t'+enc('void used')+'\n'
        out=diagnostics(log,{path:'/project/T.groovy'},'warning','Groovy TypeChecked');self.assertEqual([x.line for x in out],[3,4]);self.assertEqual(out[1].source,'Groovy void')
    @unittest.skipUnless(os.environ.get('NATIVE_GROOVY_TEST'),'Requires cached Groovy Maven dependencies')
    def test_real_groovy_type_and_void_advisory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/'Example.groovy';src.write_text('class Example {}')
            a=Analyzer()
            try:
                text='''class Example {
    void tap() {}
    void expectNumber(int n) {}
    void go() {
        tap()
        if (tap()) { }
        expectNumber('wrong')
    }
}'''
                issues,status=a.analyze(root,src,text);self.assertTrue(any(x.line==6 and 'void' in x.message for x in issues),(issues,status));self.assertTrue(any(x.line==7 and x.source=='Groovy TypeChecked' for x in issues),(issues,status));self.assertFalse(any(x.line==5 for x in issues));self.assertNotIn('incompleta',status)
                issues,status=a.analyze(root,src,'class Example { void x() { if ( } }');self.assertTrue(any(x.severity=='error' for x in issues),(issues,status))
                self.assertEqual(src.read_text(),'class Example {}')
            finally:a.close()

@unittest.skipUnless(os.environ.get('DISPLAY'),'Requires graphical display')
class DockTests(unittest.TestCase):
    def test_dock_resize_move_hide_maximize(self):
        from studio import Studio
        with patch('studio.adb_devices',return_value=[]):
            s=Studio()
            try:
                s.update();s.dock.default_sizes();s.update();s.img=Image.new('RGB',(100,200),'white');s.render();s.update();before=(s.canvas.winfo_width(),s.canvas.winfo_height(),s.scale)
                s.dock.vertical.sashpos(0,200);s.update();self.assertEqual((s.canvas.winfo_width(),s.canvas.winfo_height(),s.scale),before)
                s.console.insert('end','keep this');book=s.dock.books['bottom'];w=s.dock
                s.dock.press(SimpleNamespace(x=20,y=12,x_root=book.winfo_rootx()+20,y_root=book.winfo_rooty()+12),'bottom')
                self.assertIsNotNone(s.dock.drag);s.dock.release(SimpleNamespace(x_root=w.winfo_rootx()+w.winfo_width()-20,y_root=w.winfo_rooty()+w.winfo_height()//2),'bottom');s.update();self.assertIn(str(s.console.master),s.dock.books['right'].tabs());self.assertIn('keep this',s.console.get('1.0','end'))
                s.dock.hide('console');self.assertNotIn(str(s.console.master),s.dock.books['right'].tabs());s.dock.show('console');self.assertIn(str(s.console.master),s.dock.books['right'].tabs())
                s.dock.maximize('android');s.update();self.assertEqual(len(s.dock.horizontal.panes()),1);s.dock.restore();s.dock.reset();s.update();self.assertEqual(len(s.dock.horizontal.panes()),3);self.assertEqual(s.dock.locations['console'],'bottom')
            finally:
                s.closing=True
                for job in s.tk.splitlist(s.tk.call('after','info')):s.after_cancel(job)
                s.destroy()
    def test_layout_persistence_outside_project(self):
        from studio import Studio
        with tempfile.TemporaryDirectory() as tmp,patch('studio.adb_devices',return_value=[]),patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
            root=project.new_project(Path(tmp)/'project');s=Studio(root)
            try:
                s.update();s.dock.move('console','top');s.dock.hide('elements');s.dock.show('console');s.update();s.save_layout();path=s.layout_path();self.assertTrue(path.is_file());self.assertFalse(path.is_relative_to(root));s.dock.reset();s.load_layout();s.update();self.assertEqual(s.dock.locations['console'],'top');self.assertIn('elements',s.dock.hidden)
            finally:
                s.closing=True
                for job in s.tk.splitlist(s.tk.call('after','info')):s.after_cancel(job)
                s.destroy()
    def test_analysis_debounce_and_editor_problems(self):
        from studio import Studio
        with tempfile.TemporaryDirectory() as tmp,patch('studio.adb_devices',return_value=[]),patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
            root=project.new_project(Path(tmp)/'project');src=root/'Code.java';src.write_text('class Code {}');s=Studio(root)
            try:
                calls=[]
                def analyze(root,path,text,strict):calls.append(text);return [Problem(path,1,1,'error','example','javac')],'Análise concluída.'
                with patch.object(s.analyzer,'analyze',side_effect=analyze):
                    s.open_file(src);s.editor.insert('end',' // new');s.update();s.schedule_analysis();deadline=time.monotonic()+3
                    while time.monotonic()<deadline and not s.problem_tree.get_children():s.update();time.sleep(.03)
                    self.assertEqual(len(calls),1);self.assertIn('// new',calls[0]);self.assertTrue(s.editor.tag_ranges('analysis_error'));self.assertEqual(src.read_text(),'class Code {}');self.assertTrue(s.problem_tree.get_children())
            finally:
                s.closing=True
                for job in s.tk.splitlist(s.tk.call('after','info')):s.after_cancel(job)
                s.destroy()
