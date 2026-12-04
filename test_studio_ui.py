"""Tkinter pipeline regression (run with xvfb-run on Linux CI)."""
import os, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from android import Hierarchy
import project
from test_debug_pipeline import XML, AFTER
from debug_protocol import breakpoint_command
from android import StudioError

@unittest.skipUnless(os.environ.get('DISPLAY'),'Requires graphical display (xvfb-run)')
class StudioPipelineTests(unittest.TestCase):
    def test_select_case_debug_pause_capture_hover_step(self):
        from studio import Studio
        class FakeDevice:
            serial='fake'; state='before'
            def screen(self):return Image.new('RGB',(100,200),'white' if self.state=='before' else 'blue')
            def tree(self,inspector=False):return Hierarchy(XML if self.state=='before' else AFTER)
        class FakeProc:
            def poll(self):return None
        with tempfile.TemporaryDirectory() as tmp:
            root=project.new_project(Path(tmp)/'project');src=root/'Include/scripts/groovy/repo/US3.groovy';src.parent.mkdir(parents=True,exist_ok=True)
            src.write_text('package repo\nclass US3 {\n void test() {\n   tap()\n   verify()\n }\n}\n')
            feature=root/'Include/features/US3.feature';feature.write_text('Feature: Test\n  Scenario: Test\n    Given a test\n')
            project.create_case(root,'TC18_US3',feature);tc=root/'Test Cases/TC18_US3.tc'
            device=FakeDevice();commands=[];sent=[];app=None
            with patch('studio.adb_devices',return_value=[]),patch('studio.Device',return_value=device),patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
                try:
                    import tkinter as tk
                    try:app=Studio(root)
                    except tk.TclError as e:self.skipTest('Display indisponível: '+str(e))
                    app.update();app.open_file(src)
                    with self.assertRaisesRegex(StudioError,'Sem breakpoints'):app.run_native(True)
                    app.breakpoint(4)
                    folder=next(i for i,v in app.paths.items() if v==root/'Test Cases');app.tree.focus(folder);app.expand();app.tree.item(folder,open=True)
                    item=next(i for i,v in app.paths.items() if v==tc);app.tree.focus(item);app.tree.selection_set(item)
                    def launch(cmd,**kwargs):commands.append(cmd);app.proc=FakeProc()
                    with patch.object(app,'start_process',side_effect=launch),patch.object(app,'send',side_effect=lambda cmd,proc=None:sent.append(cmd)):
                        app.run_native(True)
                        self.assertIn('--debug',commands[0]);self.assertEqual(commands[0][commands[0].index('--target')+1],str(tc))
                        app.debugproc=FakeProc();app.handle_debug('READY',[]);self.assertEqual(sent,[breakpoint_command(src,4),'arm 1']);app.handle_debug('ARMED',['1']);self.assertTrue(all(b.instate(['disabled']) for b in app.debug_buttons))
                        app.handle_native('DEVICE',['fake']);app.handle_debug('RUNNING',[])
                        def wait_capture(expected):
                            deadline=time.monotonic()+7
                            while time.monotonic()<deadline:
                                app.update()
                                if app.hierarchy and not app.pause_capture_pending and any(n.attrs.get('resource-id')==expected for n in app.hierarchy.nodes):return
                                time.sleep(.025)
                            self.fail('Missing current hierarchy: '+app.capture_label.get())
                        app.handle_debug('PAUSED',['breakpoint','repo.US3','repo/US3.groovy','4','test']);wait_capture('add-product-button')
                        self.assertEqual(app.file,src);self.assertEqual(app.tree.focus(),item);self.assertEqual(str(app.editor.tag_ranges('debugline')[0]),'4.0');self.assertEqual(app.debug_state,'paused');self.assertTrue(all(not b.instate(['disabled']) for b in app.debug_buttons))
                        def hover():app.hover(SimpleNamespace(x=int(app.offset[0]+20*app.scale),y=int(app.offset[1]+30*app.scale)))
                        hover();self.assertIn('add-product-button',app.inspect.get());self.assertTrue(app.canvas.find_withtag('hover-tip'))
                        app.pause_capture_pending=True;app.jdb('next');self.assertEqual(sent[-1],'next');self.assertIn('Captura pendente; a avançar',app.console.get('1.0','end'));app.handle_debug('RUNNING',[]);device.state='after';app.handle_debug('PAUSED',['step','repo.US3','repo/US3.groovy','5','test']);wait_capture('product-name-input')
                        hover();self.assertIn('product-name-input',app.inspect.get());self.assertNotIn('add-product-button',app.inspect.get());self.assertEqual(str(app.editor.tag_ranges('debugline')[0]),'5.0')
                finally:
                    if app:
                        app.closing=True;app.proc=None;app.debugproc=None
                        for job in app.tk.splitlist(app.tk.call('after','info')):app.after_cancel(job)
                        app.destroy()

    def test_run_configuration_survives_opening_steps_and_refresh(self):
        from studio import Studio
        class FakeProc:
            def poll(self):return None
        with tempfile.TemporaryDirectory() as tmp:
            root=project.new_project(Path(tmp)/'project');src=root/'Include/scripts/groovy/repo/US3.groovy';src.parent.mkdir(parents=True,exist_ok=True)
            src.write_text('package repo\nclass US3 {\n @Given("a test")\n void test() {\n   tap()\n }\n}\n')
            feature=root/'Include/features/US3.feature';feature.write_text('Feature: Test\n  Scenario: Test\n    Given a test\n')
            project.create_case(root,'TC18_US3',feature);tc=root/'Test Cases/TC18_US3.tc'
            project.create_case(root,'Other',feature);other=root/'Test Cases/Other.tc'
            app=None;commands=[]
            with patch('studio.adb_devices',return_value=[]),patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
                try:
                    app=Studio(root);app.update();app.open_file(src);app.breakpoint(5)
                    with self.assertRaisesRegex(StudioError,'Seleciona um Test Case'):app.run_native(True)
                    with self.assertRaisesRegex(StudioError,'steps Cucumber'):app.run_native(True,target=src)
                    app.run_label.set('Test Cases/TC18_US3.tc');app.pick_run_target()
                    app.open_file(other);app.open_file(src);app.open_file(feature);app.open_file(src);app.refresh_tree();app.update()
                    self.assertEqual(app.run_target,tc);self.assertEqual(app.run_label.get(),'Test Cases/TC18_US3.tc')
                    def launch(cmd,**kwargs):commands.append(cmd);app.proc=FakeProc()
                    with patch.object(app,'start_process',side_effect=launch):
                        app.run_native(True)
                        self.assertEqual(commands[0][commands[0].index('--target')+1],str(tc))
                        app.handle_debug('PAUSED',['breakpoint','repo.US3','repo/US3.groovy','5','test'])
                        self.assertEqual(app.file,src);self.assertEqual(app.run_target,tc);self.assertEqual(app.run_label.get(),'Test Cases/TC18_US3.tc')
                    app.proc=None;app.run_picker.configure(state='readonly');app.run_label.set('Include/features/US3.feature');app.pick_run_target();app.refresh_tree();app.update();self.assertEqual(app.run_target,feature)
                finally:
                    if app:
                        app.closing=True;app.proc=None;app.debugproc=None
                        for job in app.tk.splitlist(app.tk.call('after','info')):app.after_cancel(job)
                        app.destroy()

    def test_actual_launch_buttons_and_keyboard_distinguish_mode(self):
        from studio import Studio
        class FakeProc:
            def poll(self):return None
        with tempfile.TemporaryDirectory() as tmp:
            root=project.new_project(Path(tmp)/'project')
            src=root/'Include/scripts/groovy/repo/US3.groovy';src.parent.mkdir(parents=True,exist_ok=True)
            src.write_text('package repo\nclass US3 {\n void test() {\n   tap()\n }\n}\n')
            feature=root/'Include/features/US3.feature';feature.write_text('Feature: Test\n  Scenario: Test\n    Given a test\n')
            project.create_case(root,'TC18_US3',feature);tc=root/'Test Cases/TC18_US3.tc'
            commands=[];app=None
            with patch('studio.adb_devices',return_value=[]),patch.dict(os.environ,{'XDG_CONFIG_HOME':tmp}):
                try:
                    app=Studio(root);app.update();app.open_file(src);app.breakpoint(4);app.set_run_target(tc)
                    def launch(cmd,**kwargs):commands.append(cmd);app.proc=FakeProc()
                    def finish():
                        app.events.put(('exit',app.proc,0));app.poll();app.update()
                    with patch.object(app,'start_process',side_effect=launch):
                        app.launch_run_button.invoke()
                        self.assertNotIn('--debug',commands[-1]);self.assertIn('RUN · case',app.console.get('1.0','end'));self.assertIn('breakpoint(s) serão ignorados',app.console.get('1.0','end'));finish()
                        app.launch_debug_button.invoke()
                        self.assertIn('--debug',commands[-1]);self.assertIn('DEBUG · case',app.console.get('1.0','end'));self.assertEqual(commands[-1][commands[-1].index('--target')+1],str(tc));finish()
                        app.editor.focus_force();app.update();app.editor.event_generate('<F6>');app.update()
                        self.assertEqual(len(commands),3);self.assertIn('--debug',commands[-1]);finish()
                        app.editor.focus_force();app.update();app.editor.event_generate('<F5>');app.update()
                        self.assertEqual(len(commands),4);self.assertNotIn('--debug',commands[-1]);finish()
                finally:
                    if app:
                        app.closing=True;app.proc=None;app.debugproc=None
                        for job in app.tk.splitlist(app.tk.call('after','info')):app.after_cancel(job)
                        app.destroy()

if __name__=='__main__':unittest.main()
