#!/usr/bin/env python3
"""Native Katalon workspace, Android inspector and independent MVP runtime."""
import argparse, os, queue, re, shlex, subprocess, threading, traceback, sys, signal, time, shutil, json
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import ImageTk
from lxml import etree
from android import Device, adb_devices, StudioError, HierarchyBusy, validate_action, groovy_string, xpath_literal
from capture import Capture, inspect_snapshot, same_frame, preferred_hit
from debug_protocol import event as protocol_event, source_file, source_key, breakpoint_command, load_breakpoints, save_breakpoints, breakpoint_store
import project as p
import object_sync as sync
from docking import DockWorkspace
from analysis_engine import Analyzer

TEXT_EXT={'.java','.groovy','.feature','.tc','.rs','.ts','.prj','.glbl','.xml','.json','.md','.txt','.properties','.py','.cjs','.js','.yaml','.yml','.gradle','.csv','.dat','.log','.sh','.ps1','.gitignore'}
BG='#161b22'; FG='#e6edf3'

class Studio(tk.Tk):
    def __init__(self,root=None):
        super().__init__(); self.title('Native Test Studio · Katalon workspace'); self.geometry('1500x900'); self.minsize(1000,650)
        self.rootdir=None; self.file=None; self.original=None; self.original_text=''; self.device=None; self.img=None; self.hierarchy=None; self.photo=None; self.node=None; self.selected_node=None; self.rect=None; self.scale=1; self.offset=(0,0); self.busy=False; self.proc=None; self.debugproc=None; self.events=queue.Queue(); self.breakpoints={}; self.closing=False; self.sync_fingerprint=None; self.sync_process=None; self.debug_port=None; self.debug_attaching=False; self.debug_log_tail=''; self.sync_start_fingerprint=None; self.open_tabs=[]; self.tab_positions={}
        self.capture_epoch=0; self.capture_tasks={}; self.next_screen=0; self.next_tree=0; self.frame_time=0; self.debug_state='idle'; self.debug_location=None; self.pause_capture_pending=False; self.active_target=None; self.run_target=None; self.hover_point=None; self.debug_ended=False; self.keyword_active=False; self.active_xpath=''; self.action_overlay=None; self.pause_frozen=False; self.pause_deadline=0; self.debug_buttons=[]; self.debug_armed=False
        self.analyzer=Analyzer();self.analysis_running=False;self.analysis_job=None;self.analysis_token=0;self.analysis_pending=False;self.analysis_last=None;self.analysis_problems=[];self.analysis_root=None;self.analysis_live=tk.BooleanVar(value=True);self.analysis_types=tk.BooleanVar(value=True)
        self.style=ttk.Style(self); self.style.theme_use('clam'); self.style.configure('Treeview',background='#202832',foreground=FG,fieldbackground='#202832',rowheight=24); self.style.map('Treeview',background=[('selected','#365b83')]); self.style.configure('TButton',padding=5,background='#343b45',foreground=FG); self.style.map('TButton',background=[('active','#46505e')]); self.style.configure('TFrame',background='#25282e'); self.style.configure('TLabel',background='#25282e',foreground=FG); self.style.configure('TCheckbutton',background='#25282e',foreground=FG); self.style.configure('TPanedwindow',background='#343b45'); self.style.configure('TCombobox',fieldbackground='#303640',foreground=FG); self.configure(bg='#25282e');self.style.configure('TNotebook',background='#25282e',borderwidth=0);self.style.configure('TNotebook.Tab',background='#303640',foreground='#bfc9d7',padding=(11,6));self.style.map('TNotebook.Tab',background=[('selected','#1d2633'),('active','#404a59')],foreground=[('selected',FG)])
        self.build(); self.bind('<F5>',lambda e:self.launch_shortcut(False)); self.bind('<F6>',lambda e:self.launch_shortcut(True)); self.protocol('WM_DELETE_WINDOW',self.close); self.after(80,self.poll); self.after(250,self.auto_refresh); self.after(5000,self.auto_sync_tick); self.after(350,lambda:self.list_devices() if not self.busy and not self.proc else None)
        if root: self.open_project(Path(root))
    def launch_shortcut(self,debug):
        self.guard(lambda:self.run_native(debug=debug))
        return 'break'
    def guard(self,fn):
        try: return fn()
        except Exception as e: self.log('ERRO: '+str(e)+'\n'); messagebox.showerror('Native Test Studio',str(e),parent=self)
    def button(self,frame,text,fn,side='left',**kw): return ttk.Button(frame,text=text,command=lambda:self.guard(fn),**kw).pack(side=side,padx=2,pady=2)
    def build(self):
        menu=tk.Menu(self); self.config(menu=menu)
        file=tk.Menu(menu,tearoff=False); menu.add_cascade(label='Projeto',menu=file)
        for name,fn in [('Novo projeto vazio',lambda:self.new(False)),('Novo a partir de template',lambda:self.new(True)),('Clonar projeto existente',lambda:self.new(True,True)),('Abrir projeto',self.choose_project),('Guardar',self.save),('Configurar React / avisos…',self.configure_sync),('Gerar aliases do repositório',self.generate_aliases),('Atualizar árvore',self.refresh_tree)]: file.add_command(label=name,command=lambda f=fn:self.guard(f))
        run=tk.Menu(menu,tearoff=False); menu.add_cascade(label='Run',menu=run)
        for name,fn in [('Run configuração (F5)',self.run_native),('Debug configuração (F6)',lambda:self.run_native(True)),('Continuar (F9)',lambda:self.jdb('cont')),('Step into (F7)',lambda:self.jdb('step')),('Step over (F8)',lambda:self.jdb('next')),('Step out (Shift+F8)',lambda:self.jdb('out')),('Variáveis locais',lambda:self.jdb('locals')),('Stack trace',lambda:self.jdb('where')),('Stop',self.stop_process),('Executar comando externo…',self.run_external)]: run.add_command(label=name,command=lambda f=fn:self.guard(f))
        edit=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Edit',menu=edit);edit.add_command(label='Procurar (Ctrl+F)',command=self.find_text);edit.add_command(label='Ir para linha (Ctrl+G)',command=self.goto)
        bar=ttk.Frame(self); bar.pack(fill='x'); self.run_label=tk.StringVar(value=''); ttk.Label(bar,text='Configuração Run/Debug:').pack(side='left',padx=(10,4)); self.run_picker=ttk.Combobox(bar,textvariable=self.run_label,state='readonly',width=48); self.run_picker.pack(side='left',padx=4,fill='x',expand=True); self.run_picker.bind('<<ComboboxSelected>>',lambda e:self.guard(self.pick_run_target))
        self.stop_button=ttk.Button(bar,text='■ Stop',command=lambda:self.guard(self.stop_process));self.stop_button.pack(side='right',padx=2,pady=2)
        self.launch_debug_button=ttk.Button(bar,text='Debug (F6)',command=lambda:self.guard(lambda:self.run_native(debug=True)));self.launch_debug_button.pack(side='right',padx=2,pady=2)
        self.launch_run_button=ttk.Button(bar,text='▶ Run (F5)',command=lambda:self.guard(lambda:self.run_native(debug=False)));self.launch_run_button.pack(side='right',padx=2,pady=2)
        self.launch_mode=tk.StringVar(value='Sem execução');ttk.Label(bar,textvariable=self.launch_mode).pack(side='right',padx=6)
        self.status=tk.StringVar(value='Abre ou cria um projeto Katalon.'); ttk.Label(self,textvariable=self.status,anchor='w').pack(side='bottom',fill='x')
        view=tk.Menu(menu,tearoff=False);menu.add_cascade(label='View',menu=view)
        self.dock=DockWorkspace(self,view);self.dock.pack(fill='both',expand=True)
        left=self.dock.panel('project','Projeto','left',width=270); ttk.Label(left,text='PROJETO NATIVO').pack(anchor='w',padx=5,pady=4)
        self.tree=ttk.Treeview(left,show='tree'); sb=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); self.tree.pack(fill='both',expand=True); self.tree.bind('<<TreeviewOpen>>',self.expand); self.tree.bind('<Double-1>',lambda e:self.guard(self.open_selected)); self.tree.bind('<ButtonRelease-1>',self.tree_selected); self.tree.bind('<KeyRelease-Up>',self.tree_selected); self.tree.bind('<KeyRelease-Down>',self.tree_selected); self.paths={}
        self.tree.bind('<Button-3>',self.run_context)
        middle=self.dock.panel('editor','Editor','center',width=700); self.filelabel=tk.StringVar(value='Nenhum ficheiro aberto'); self.tabbar=ttk.Frame(middle);self.tabbar.pack(fill='x');ttk.Label(middle,textvariable=self.filelabel).pack(anchor='w',padx=4,pady=2)
        ed=ttk.Frame(middle); ed.pack(fill='both',expand=True); self.lines=tk.Canvas(ed,width=58,background='#222b36',highlightthickness=0); self.lines.pack(side='left',fill='y'); self.lines.bind('<Button-1>',lambda e:self.guard(lambda:self.breakpoint(int(self.editor.index('@0,'+str(e.y)).split('.')[0]))))
        self.editor=tk.Text(ed,undo=True,wrap='none',font=('DejaVu Sans Mono',11),bg=BG,fg=FG,insertbackground='white',selectbackground='#365b83',tabs=('4c',)); self.editor.pack(side='left',fill='both',expand=True)
        y=ttk.Scrollbar(ed,command=self.editor.yview); y.pack(side='right',fill='y'); self.editor.configure(yscrollcommand=lambda a,b:(y.set(a,b),self.draw_lines())); x=ttk.Scrollbar(middle,orient='horizontal',command=self.editor.xview); x.pack(fill='x'); self.editor.configure(xscrollcommand=x.set)
        self.editor.bind('<<Modified>>',self.modified); self.editor.bind('<Configure>',lambda e:self.draw_lines()); self.editor.bind('<KeyRelease>',lambda e:self.draw_lines()); self.editor.bind('<MouseWheel>',lambda e:self.after_idle(self.draw_lines)); self.editor.bind('<Button-4>',lambda e:self.after_idle(self.draw_lines)); self.editor.bind('<Button-5>',lambda e:self.after_idle(self.draw_lines))
        for tag,color in [('keyword','#ff9bce'),('string','#a5d6a7'),('comment','#8392a5'),('annotation','#d2a8ff'),('search','#f3be57')]: self.editor.tag_configure(tag,foreground=color)
        self.editor.tag_configure('debugline',background='#304a67'); self.editor.tag_lower('debugline')
        right=self.dock.panel('android','Android','right',width=440); top=ttk.Frame(right); top.pack(fill='x'); self.serial=tk.StringVar(); self.devices=ttk.Combobox(top,textvariable=self.serial,state='readonly',width=22); self.devices.pack(side='left',fill='x',expand=True); self.button(top,'ADB',self.list_devices); self.button(top,'Ligar',self.connect)
        buttons=ttk.Frame(right); buttons.pack(fill='x'); self.button(buttons,'Capturar',self.capture); self.button(buttons,'Voltar',lambda:self.device_action(lambda d:d.key(4))); self.button(buttons,'↑',lambda:self.device_action(lambda d:d.swipe('up'))); self.button(buttons,'↓',lambda:self.device_action(lambda d:d.swipe('down'))); self.live=tk.BooleanVar(value=True); ttk.Checkbutton(buttons,text='Auto',variable=self.live).pack(side='left'); self.control=tk.BooleanVar(); ttk.Checkbutton(buttons,text='Clique envia tap',variable=self.control).pack(side='left')
        self.mobile_action_label=tk.StringVar(value='');ttk.Label(right,textvariable=self.mobile_action_label,wraplength=390).pack(fill='x',padx=4)
        self.capture_label=tk.StringVar(value='Sem dispositivo ligado'); ttk.Label(right,textvariable=self.capture_label,wraplength=390).pack(fill='x',padx=4)
        self.canvas=tk.Canvas(right,bg='#11161d',height=350,highlightthickness=0); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:(self.render(),self.refresh_hover())); self.canvas.bind('<Motion>',self.hover); self.canvas.bind('<Button-1>',self.select_node); self.canvas.bind('<Leave>',lambda e:self.clear_hover())
        self.inspect=tk.StringVar(value='Passa o rato sobre o ecrã. Clica para fixar.'); ttk.Label(right,textvariable=self.inspect,wraplength=415,justify='left').pack(fill='x',padx=4,pady=4)
        right=self.dock.panel('elements','Elementos','right')
        self.package=tk.StringVar(value=''); self.xp=tk.StringVar(); self.testid=tk.StringVar(); self.value=tk.StringVar(); self.action=tk.StringVar(value='tap'); self.xp.trace_add('write',lambda *_:self.after_idle(self.update_xpath_matches)); self.match_label=tk.StringVar(value='');self.alias_value=tk.StringVar(value='');
        for title,var in [('Package',self.package),('testID',self.testid),('XPath',self.xp),('Valor',self.value)]:
            row=ttk.Frame(right); row.pack(fill='x',padx=3,pady=1); ttk.Label(row,text=title,width=9).pack(side='left'); ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True)
        ttk.Label(right,textvariable=self.match_label).pack(anchor='w',padx=4)
        aliasrow=ttk.Frame(right);aliasrow.pack(fill='x',padx=3);ttk.Label(aliasrow,text='Alias',width=9).pack(side='left');ttk.Entry(aliasrow,textvariable=self.alias_value,state='readonly').pack(side='left',fill='x',expand=True);self.button(aliasrow,'Copiar',self.copy_inspector_alias)
        r=ttk.Frame(right); r.pack(fill='x'); self.button(r,'Gerar XPath',self.generate_xpath); self.button(r,'Copiar',lambda:self.copy(self.xp.get())); self.button(r,'Guardar .rs',self.save_object)
        r=ttk.Frame(right); r.pack(fill='x'); ttk.Combobox(r,textvariable=self.action,state='readonly',values=['tap','set text','verify visible','verify absent','long press','scroll and tap','scroll down','scroll up','back','wait','launch'],width=15).pack(side='left'); self.button(r,'Testar ação',self.test_action); self.button(r,'Inserir Groovy',self.insert_groovy)
        console=self.dock.panel('console','Console','bottom'); cb=ttk.Frame(self); cb.pack(fill='x',before=self.dock); ttk.Label(cb,text='RUN / DEBUG').pack(side='left'); self.button(cb,'Limpar',lambda:self.console.delete('1.0','end')); self.input_target=tk.StringVar(value='Processo'); self.debug_controls=ttk.Frame(cb); self.debug_controls.pack(side='left'); self.debug_controls.pack_forget();
        self.debug_status=tk.StringVar(value='Idle');ttk.Label(cb,textvariable=self.debug_status).pack(side='left',padx=6)
        for name,cmd in [('Resume','cont'),('Step Into','step'),('Step Over','next'),('Step Out','out'),('Locals','locals'),('Stack','where')]:
            button=ttk.Button(self.debug_controls,text=name,command=lambda c=cmd:self.guard(lambda:self.jdb(c)),state='disabled');button.pack(side='left',padx=2,pady=2);self.debug_buttons.append(button)
        self.console=tk.Text(console,height=8,bg='#10161d',fg='#d6e0e9',font=('DejaVu Sans Mono',10),wrap='word');self.console.pack(fill='both',expand=True);self.console.bind('<Double-1>',lambda e:self.guard(lambda:self.open_log_source(e)))
        variables=self.dock.panel('variables','Variables','bottom');self.variables=tk.Text(variables,height=8,bg='#10161d',fg='#d6e0e9',font=('DejaVu Sans Mono',10),state='disabled');self.variables.pack(fill='both',expand=True)
        frames=self.dock.panel('frames','Frames','bottom');self.stack_view=tk.Text(frames,height=8,bg='#10161d',fg='#d6e0e9',font=('DejaVu Sans Mono',10),state='disabled');self.stack_view.pack(fill='both',expand=True)
        problems=self.dock.panel('problems','Problems','bottom'); pc=ttk.Frame(problems);pc.pack(fill='x');self.analysis_status=tk.StringVar(value='Abre um ficheiro Groovy ou Java.');ttk.Label(pc,textvariable=self.analysis_status,wraplength=650).pack(side='left',fill='x',expand=True);self.button(pc,'Verificar agora',self.check_code,side='right')
        self.problem_tree=ttk.Treeview(problems,columns=('severity','file','line','message'),show='headings',selectmode='browse');self.problem_rows={}
        for name,label,width in [('severity','Nível',85),('file','Ficheiro',210),('line','Linha',55),('message','Descrição',530)]:self.problem_tree.heading(name,text=label);self.problem_tree.column(name,width=width,stretch=name=='message')
        self.problem_tree.tag_configure('error',foreground='#ff8787');self.problem_tree.tag_configure('warning',foreground='#e5c07b');scroll=ttk.Scrollbar(problems,orient='vertical',command=self.problem_tree.yview);scroll.pack(side='right',fill='y');self.problem_tree.configure(yscrollcommand=scroll.set);self.problem_tree.pack(fill='both',expand=True);self.problem_tree.bind('<Double-1>',lambda e:self.guard(self.open_problem));self.problem_tree.bind('<Return>',lambda e:self.guard(self.open_problem))
        code=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Code',menu=code);code.add_command(label='Verificar código (Ctrl+Alt+I)',command=self.check_code);code.add_checkbutton(label='Análise automática',variable=self.analysis_live,command=self.analysis_settings);code.add_checkbutton(label='Verificar tipos Groovy (avisos)',variable=self.analysis_types,command=self.analysis_settings)
        self.bind('<Control-Alt-i>',lambda e:(self.check_code(),'break')[-1]);self.editor.tag_configure('analysis_error',underline=True,foreground='#ff8787');self.editor.tag_configure('analysis_warning',underline=True,foreground='#e5c07b');self.after_idle(self.dock.default_sizes)
        self.bind('<Control-s>',lambda e:(self.guard(self.save),'break')[-1]); self.bind('<Control-f>',lambda e:(self.guard(self.find_text),'break')[-1]); self.bind('<Control-o>',lambda e:(self.guard(self.choose_project),'break')[-1]); self.bind('<Control-g>',lambda e:(self.guard(self.goto),'break')[-1]); self.editor.bind('<Control-f>',lambda e:(self.guard(self.find_text),'break')[-1]);self.editor.bind('<Control-g>',lambda e:(self.guard(self.goto),'break')[-1]);
        for key,cmd in [('<F7>','step'),('<F8>','next'),('<Shift-F8>','out'),('<F9>','cont')]:self.bind(key,lambda e,c=cmd:self.guard(lambda:self.jdb(c)))
    def open_log_source(self,e):
        if not self.rootdir:return
        line=self.console.get(self.console.index(f'@{e.x},{e.y} linestart'),self.console.index(f'@{e.x},{e.y} lineend'))
        m=re.search(r'([\w$.-]+\.groovy):(\d+)',line)
        if not m:return
        candidates=[f for base in ('Include/scripts/groovy','Scripts','Keywords','Test Suites') for f in (self.rootdir/base).rglob(m[1])]
        if len(candidates)==1:
            self.open_file(candidates[0]);
            if self.file==candidates[0]:self.editor.mark_set('insert',m[2]+'.0');self.editor.see('insert')
    def log(self,s): self.console.insert('end',s); self.console.see('end')
    def require_project(self):
        if not self.rootdir: raise StudioError('Abre um projeto primeiro.')
        return self.rootdir
    def dirty(self): return self.file is not None and self.editor.get('1.0','end-1c')!=self.original_text
    def ask_save(self):
        if not self.dirty(): return True
        yes=messagebox.askyesnocancel('Alterações','Guardar alterações?',parent=self)
        if yes is None:return False
        if yes:self.save()
        return True
    def choose_project(self):
        path=filedialog.askdirectory(parent=self,title='Raiz do projeto (.prj)');
        if path:self.open_project(Path(path))
    def open_project(self,path):
        p.descriptor(path)
        if self.proc or self.sync_process:raise StudioError('Termina a execução/sincronização antes de trocar de projeto.')
        if not self.ask_save():return
        self.save_layout();self.rootdir=path.resolve(); self.load_layout();self.analysis_token+=1;self.analysis_last=None;self.analysis_problems=[];self.refresh_problems();self.breakpoints={}; self.run_target=None; self.run_label.set('')
        try:self.breakpoints=load_breakpoints(self.rootdir)
        except (OSError,ValueError,TypeError,KeyError) as e:self.log('[Debug] Não foi possível carregar breakpoints: '+str(e)+'\n')
        self.log(f'[Debug] {len(self.breakpoints)} breakpoints locais carregados.\n'); self.package.set('');self.alias_value.set('');self.open_tabs=[];self.tab_positions={};self.render_tabs(); self.file=None; self.original=None; self.original_text=''; self.editor.delete('1.0','end'); self.editor.edit_reset(); self.filelabel.set('Nenhum ficheiro aberto'); self.title('Native Test Studio · '+str(self.rootdir)); self.refresh_tree(); self.status.set(str(self.rootdir)); self.sync_fingerprint=None; self.after(100,lambda:self.guard(self.maybe_setup_sync))
    def layout_path(self):
        store=breakpoint_store(self.rootdir);return store.parent.parent/'layouts'/store.name
    def save_layout(self):
        if not self.rootdir:return
        try:p.atomic(self.layout_path(),json.dumps(self.dock.layout(),ensure_ascii=False,indent=2))
        except (OSError,ValueError,TypeError) as e:self.log('[Layout] '+str(e)+'\n')
    def load_layout(self):
        if not self.rootdir:return
        try:
            path=self.layout_path()
            if path.exists():self.dock.apply_layout(json.loads(path.read_text(encoding='utf-8')))
            else:self.dock.reset()
        except (OSError,ValueError,TypeError,tk.TclError) as e:self.dock.reset();self.log('[Layout] Disposição reposta: '+str(e)+'\n')
    def new(self,template,copy=False):
        src=None
        if template:
            src=filedialog.askdirectory(parent=self,title='Projeto Katalon de referência');
            if not src:return
        parent=filedialog.askdirectory(parent=self,title='Pasta onde criar o novo projeto');
        if not parent:return
        name=simpledialog.askstring('Novo projeto','Nome da nova pasta:',parent=self)
        if not name:return
        rel=p.namepath(name)
        if len(rel.parts)!=1:raise StudioError('Usa um nome simples.')
        dest=p.new_project(Path(parent)/rel,src,copy); self.open_project(dest)
    def refresh_tree(self):
        if not self.rootdir:return
        expanded={path for i,path in self.paths.items() if self.tree.exists(i) and self.tree.item(i,'open')}; selected=self.paths.get(self.tree.focus()); self.tree.delete(*self.tree.get_children()); self.paths.clear(); self.populate('',self.rootdir)
        for path in sorted(expanded,key=lambda x:len(x.parts)):
            item=next((i for i,v in self.paths.items() if v==path),None)
            if item:self.tree.focus(item);self.expand();self.tree.item(item,open=True)
        item=next((i for i,v in self.paths.items() if v==selected),None)
        if item:self.tree.focus(item);self.tree.selection_set(item);self.tree.see(item)
        self.refresh_run_targets()
    def populate(self,item,path):
        for child in sorted(path.iterdir(),key=lambda x:(not x.is_dir(),x.name.lower())):
            if child.name in ('.git','.cache','__pycache__','.native-studio.json') or child.is_symlink():continue
            i=self.tree.insert(item,'end',text=child.name); self.paths[i]=child
            if child.is_dir():self.tree.insert(i,'end',text='…')
    def expand(self,e=None):
        i=self.tree.focus(); path=self.paths.get(i)
        if path and path.is_dir():
            kids=self.tree.get_children(i)
            if len(kids)==1 and kids[0] not in self.paths:self.tree.delete(kids[0]); self.populate(i,path)
    def open_selected(self):
        path=self.paths.get(self.tree.focus())
        if path and path.is_file():
            self.open_file(path)
    def open_raw(self):
        path=self.paths.get(self.tree.focus())
        if path and path.is_file():self.open_file(path)
    def open_case_script(self):
        path=self.paths.get(self.tree.focus())
        if not path or path.suffix!='.tc':raise StudioError('Seleciona um .tc na árvore.')
        self.open_file(p.case_script(self.rootdir,path))
    def render_tabs(self):
        for child in self.tabbar.winfo_children():child.destroy()
        for path in self.open_tabs:
            frame=ttk.Frame(self.tabbar);frame.pack(side='left',padx=1)
            self.button(frame,('● ' if path==self.file else '')+path.name,lambda v=path:self.open_file(v));self.button(frame,'×',lambda v=path:self.close_tab(v))
    def close_tab(self,path):
        if path==self.file:
            if not self.ask_save():return
            self.file=None;self.original=None;self.original_text='';self.editor.configure(state='normal');self.editor.delete('1.0','end');self.editor.configure(state='disabled' if self.proc else 'normal');self.filelabel.set('Nenhum ficheiro aberto')
        self.open_tabs.remove(path);self.tab_positions.pop(path,None);self.render_tabs()
        if self.file is None and self.open_tabs:self.open_file(self.open_tabs[-1])
        else:self.schedule_analysis()
    def open_file(self,path):
        if self.file==path:self.dock.show('editor');return
        if not self.ask_save():return
        if self.file:self.tab_positions[self.file]=self.editor.index('insert')
        path=p.inside(self.require_project(),Path(path).relative_to(self.rootdir)); raw=path.read_bytes()
        if len(raw)>5_000_000 or b'\x00' in raw:raise StudioError('Ficheiro binário ou demasiado grande.')
        text=raw.decode('utf-8-sig'); self.file=path; self.original=raw; self.original_text=text.replace('\r\n','\n').replace('\r','\n'); self.editor.configure(state='normal'); self.editor.delete('1.0','end'); self.editor.insert('1.0',self.original_text); self.editor.edit_reset(); self.editor.edit_modified(False); self.modified(); self.highlight(); self.editor.configure(state='disabled' if self.proc else 'normal'); self.mark_debug_line(); self.draw_lines()
        if path not in self.open_tabs:self.open_tabs.append(path)
        self.render_tabs(); self.editor.mark_set('insert',self.tab_positions.get(path,'1.0'));self.editor.see('insert'); self.dock.show('editor');self.schedule_analysis()
        item=next((i for i,v in self.paths.items() if v==path),None)
        if item:self.tree.focus(item);self.tree.selection_set(item)
        else:self.tree.focus('');self.tree.selection_remove(self.tree.selection())
    def save(self):
        if not self.file:return
        if not self.dirty():return
        if not self.file.exists() or self.file.read_bytes()!=self.original:raise StudioError('O ficheiro mudou no disco. Reabre-o antes de guardar, para não perder alterações externas.')
        text=self.editor.get('1.0','end-1c'); encoded=text.replace('\n','\r\n' if b'\r\n' in self.original else '\n').encode('utf-8');
        if self.original.startswith(b'\xef\xbb\xbf'):encoded=b'\xef\xbb\xbf'+encoded
        p.atomic(self.file,encoded); self.original=encoded; self.original_text=text; self.editor.edit_modified(False); self.modified(); self.status.set('Guardado: '+str(self.file.relative_to(self.rootdir)))
    def modified(self,e=None):
        if self.file:self.filelabel.set(('● ' if self.dirty() else '')+str(self.file.relative_to(self.rootdir)))
        self.editor.edit_modified(False); self.after_idle(self.draw_lines)
        if getattr(self,'highlight_id',None):self.after_cancel(self.highlight_id)
        self.highlight_id=self.after(200,self.highlight)
        self.schedule_analysis()
    def highlight(self):
        self.highlight_id=None
        for tag in ('keyword','string','comment','annotation'):self.editor.tag_remove(tag,'1.0','end')
        if not self.file or self.file.suffix not in ('.groovy','.java','.feature','.py'):return
        s=self.editor.get('1.0','end-1c'); pattern=r'(?P<comment>//[^\n]*|^\s*#[^\n]*)|(?P<string>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|(?P<annotation>@\w+)|(?P<keyword>\b(?:package|import|class|def|void|public|private|static|new|if|else|for|while|return|try|catch|finally|throw|assert|true|false|null|Given|When|Then|And|But|Feature|Scenario|Background|Examples|Rule)\b)'
        for m in re.finditer(pattern,s,re.M):self.editor.tag_add(m.lastgroup,f'1.0+{m.start()}c',f'1.0+{m.end()}c')
    def draw_lines(self):
        self.lines.delete('all'); i=self.editor.index('@0,0'); i=i.split('.')[0]+'.0'
        while True:
            d=self.editor.dlineinfo(i)
            if d is None:break
            y=d[1]+d[3]/2; n=int(i.split('.')[0]); self.lines.create_text(48,y,text=str(n),fill='#a8b3c5',anchor='e',font=('DejaVu Sans Mono',10))
            if any(q.path==str(self.file) and q.line==n for q in self.analysis_problems):self.lines.create_text(35,y,text='!',fill='#e5c07b',font=('DejaVu Sans Mono',10,'bold'))
            if (str(self.file),n) in self.breakpoints:self.lines.create_oval(5,y-5,15,y+5,fill='#ef5350',outline='')
            if self.debug_location and self.debug_location==(self.file,n):self.lines.create_polygon(21,y-6,21,y+6,30,y,fill='#79b8ff',outline='')
            nxt=self.editor.index(f'{i}+1line');
            if nxt==i or self.editor.compare(nxt,'>=','end'):break
            i=nxt
    def analysis_settings(self):
        self.analysis_token+=1;self.analysis_last=None
        if self.analysis_live.get():self.schedule_analysis()
        else:
            if self.analysis_job:self.after_cancel(self.analysis_job);self.analysis_job=None
            self.analysis_status.set('Análise automática desativada. Code → Verificar código.')
    def schedule_analysis(self,force=False):
        if not hasattr(self,'analysis_status'):return
        if not force and not self.analysis_live.get():return
        if not self.file or self.file.suffix not in ('.groovy','.java') or not self.rootdir:
            if self.analysis_job:self.after_cancel(self.analysis_job);self.analysis_job=None
            self.analysis_token+=1;self.analysis_last=None;self.analysis_problems=[];self.refresh_problems();self.analysis_status.set('Abre um ficheiro Groovy ou Java.');return
        snapshot=(str(self.rootdir),str(self.file),self.editor.get('1.0','end-1c'),self.analysis_types.get())
        if not force and snapshot==self.analysis_last:return
        if self.analysis_job:self.after_cancel(self.analysis_job);self.analysis_job=None
        self.analysis_last=snapshot;self.analysis_token+=1;self.analysis_problems=[];self.refresh_problems();self.analysis_status.set('Análise pendente…')
        self.analysis_job=self.after(0 if force else 900,lambda:self.start_analysis(force))
    def check_code(self):
        self.dock.show('problems');self.schedule_analysis(force=True)
    def start_analysis(self,force=False):
        self.analysis_job=None
        if self.proc or self.sync_process:
            self.analysis_job=self.after(1200,lambda:self.start_analysis(force));return
        if self.analysis_running:
            self.analysis_pending=True;return
        if not self.analysis_last or not self.file or (not force and not self.analysis_live.get()):return
        root,path,text,strict=self.analysis_last;token=self.analysis_token;self.analysis_running=True;self.analysis_pending=False;self.analysis_status.set('A analisar com o compilador…')
        analyzer=self.analyzer;events=self.events
        def run():
            try:result=analyzer.analyze(root,path,text,strict)
            except Exception as exc:result=([],'Análise falhou: '+str(exc))
            events.put(('analysis',token,*result))
        threading.Thread(target=run,daemon=True).start()
    def analysis_finished(self,token,problems,status):
        self.analysis_running=False
        if token==self.analysis_token:
            self.analysis_problems=problems;self.refresh_problems();errors=sum(q.severity=='error' for q in problems);warnings=len(problems)-errors
            self.analysis_status.set((f'{errors} erros · {warnings} avisos — ' if problems or 'concluída' in status.lower() else '')+status)
        if self.analysis_pending:
            self.analysis_pending=False
            if self.analysis_last and not self.analysis_job:self.start_analysis(force=True)
    def refresh_problems(self):
        if not hasattr(self,'problem_tree'):return
        self.problem_tree.delete(*self.problem_tree.get_children());self.problem_rows={}
        for tag in ('analysis_error','analysis_warning'):self.editor.tag_remove(tag,'1.0','end')
        for q in self.analysis_problems:
            try:name=Path(q.path).relative_to(self.rootdir).as_posix()
            except (ValueError,TypeError):name=q.path
            item=self.problem_tree.insert('','end',values=('Erro' if q.severity=='error' else 'Aviso',name,q.line,q.message+' ['+q.source+']'),tags=(q.severity,));self.problem_rows[item]=q
            if q.path==str(self.file) and q.line>0:self.editor.tag_add('analysis_'+q.severity,f'{q.line}.0',f'{q.line}.end')
        self.draw_lines()
    def open_problem(self):
        selected=self.problem_tree.selection()
        if not selected:return
        q=self.problem_rows[selected[0]];self.open_file(Path(q.path))
        self.editor.mark_set('insert',f'{q.line}.{max(0,q.column-1)}');self.editor.see('insert');self.editor.focus_set()
    def goto(self):
        n=simpledialog.askinteger('Linha','Número de linha:',minvalue=1,parent=self)
        if n:self.editor.mark_set('insert',f'{n}.0'); self.editor.see('insert'); self.editor.focus_set()
    def find_text(self):
        s=simpledialog.askstring('Procurar','Texto:',parent=self)
        if not s:return
        self.editor.tag_remove('search','1.0','end'); i=self.editor.search(s,'insert+1c',stopindex='end',nocase=True) or self.editor.search(s,'1.0',stopindex='end',nocase=True)
        if i:self.editor.tag_add('search',i,f'{i}+{len(s)}c'); self.editor.mark_set('insert',i); self.editor.see(i)
    def new_file(self,folder=None,suffix=''):
        root=self.require_project(); s=simpledialog.askstring('Novo ficheiro','Nome do ficheiro:',parent=self)
        if not s:return
        if suffix and not s.endswith(suffix):s+=suffix
        dest=p.inside(root,(folder or root)/p.namepath(s))
        if dest.exists():raise StudioError('Já existe.')
        if not self.ask_save():return
        p.atomic(dest,''); self.refresh_tree(); self.open_file(dest)
    def new_case(self,folder=None):
        root=self.require_project(); s=simpledialog.askstring('Novo Test Case','Nome:',parent=self)
        if not s:return
        feature=None
        if messagebox.askyesno('BDD','Associar a um .feature existente?',parent=self):
            f=filedialog.askopenfilename(parent=self,initialdir=root/'Include/features',filetypes=[('Gherkin','*.feature')]);
            if not f:return
            feature=f
        if not self.ask_save():return
        if folder:s=(folder.relative_to(root/'Test Cases')/p.namepath(s)).as_posix()
        dest=p.create_case(root,s,feature); self.refresh_tree(); self.open_file(dest)
    def new_suite(self,folder=None):
        root=self.require_project(); cases=sorted((root/'Test Cases').rglob('*.tc'))
        if not cases:raise StudioError('Cria Test Cases primeiro.')
        name=simpledialog.askstring('Nova Test Suite','Nome/caminho:',parent=self)
        if not name:return
        if folder:name=(folder.relative_to(root/'Test Suites')/p.namepath(name)).as_posix()
        win=tk.Toplevel(self); win.title('Selecionar Test Cases'); win.transient(self); win.geometry('600x450'); box=tk.Listbox(win,selectmode='extended',exportselection=False); box.pack(fill='both',expand=True)
        for c in cases:box.insert('end',str(c.relative_to(root)))
        def finish():
            selected=[cases[i] for i in box.curselection()]
            if not selected:raise StudioError('Seleciona pelo menos um caso.')
            if not self.ask_save():return
            dest=p.create_suite(root,name,selected); win.destroy(); self.refresh_tree(); self.open_file(dest)
        self.button(win,'Criar suite',finish,side='bottom'); win.grab_set()
    def validate(self):
        issues=p.validate(self.require_project()); self.log('\nValidação estrutural (não compila Groovy):\n'+('\n'.join(issues) if issues else 'Sem problemas detetados.')+'\n')
    def copy(self,s): self.clipboard_clear(); self.clipboard_append(s)
    def work(self,fn,done):
        if self.busy:raise StudioError('Já existe uma operação Android em curso.')
        self.busy=True
        def run():
            try:self.events.put(('done',done,fn()))
            except Exception as e:self.events.put(('error',str(e)))
        threading.Thread(target=run,daemon=True).start()
    def poll(self):
        try:
            while True:
                ev=self.events.get_nowait(); kind=ev[0]
                if kind=='done':self.busy=False; self.guard(lambda:ev[1](ev[2]))
                elif kind=='error':self.busy=False; self.status.set(ev[1]); self.log('ANDROID: '+ev[1]+'\n')
                elif kind=='capture':self.capture_result(*ev[1:])
                elif kind=='analysis':self.analysis_finished(*ev[1:])
                elif kind=='log':
                    line,source=ev[1:]
                    if source is self.debugproc:
                        message=protocol_event(line,'@DEBUG')
                        if message:
                            try:self.handle_debug(*message)
                            except Exception as e:
                                self.log('[Debug UI] '+str(e)+'\n')
                                if message[0]=='READY':self.stop_process()
                            continue
                    if source is self.proc:
                        message=protocol_event(line,'@NATIVE')
                        if message:
                            try:self.handle_native(*message)
                            except Exception as e:self.log('[Inspector] '+str(e)+'\n')
                            continue
                    self.log(line)
                    if self.debug_port and source is self.proc and 'Listening for transport dt_socket' in line and not self.debugproc and not self.debug_attaching:
                        self.debug_attaching=True
                        try:self.auto_attach_debug()
                        except Exception as e:self.log('[Debug] '+str(e)+'\n');self.stop_process()
                elif kind=='exit':
                    if self.sync_process is ev[1]:
                        self.sync_process=None
                        if ev[2]==0 and self.rootdir:
                            self.guard(self.update_inspector_alias)
                            try:self.sync_fingerprint=sync.fingerprint(self.rootdir,sync.load_config(self.rootdir))
                            except OSError:self.sync_fingerprint=None
                    if self.proc is ev[1]:
                        self.proc=None;self.debug_port=None;self.debug_attaching=False;self.debug_state='idle';self.update_debug_buttons();self.pause_capture_pending=False;self.debug_location=None;self.active_target=None;self.keyword_active=False;self.active_xpath='';self.devices.configure(state='readonly');self.run_picker.configure(state='readonly');self.launch_run_button.configure(state='normal');self.launch_debug_button.configure(state='normal');self.launch_mode.set('Sem execução');self.refresh_run_targets()
                        self.debug_status.set('Terminado' if ev[2]==0 else 'Falhou / interrompido');self.mark_debug_line();self.editor.configure(state='normal');self.invalidate_capture();self.request_capture('tree');self.schedule_analysis()
                        if self.debugproc and self.debugproc.poll() is None:
                            try:os.killpg(self.debugproc.pid,signal.SIGTERM)
                            except ProcessLookupError:pass
                    if self.debugproc is ev[1]:
                        self.debugproc=None;self.debug_attaching=False;self.debug_controls.pack_forget();self.input_target.set('Processo')
                        if self.proc and not self.debug_ended and self.debug_state!='idle':
                            self.log('[Debug] Ligação perdida; execução interrompida.\n');self.stop_process()
                    self.log(f'\n[Processo terminou: {ev[2]}]\n'); self.refresh_tree()
        except queue.Empty:pass
        if not self.closing:self.after(80,self.poll)
    def list_devices(self):
        if self.proc or self.busy:return
        self.work(adb_devices,self.show_devices)
    def show_devices(self,devices):
        self.devices['values']=devices
        if self.serial.get() not in devices:self.serial.set(devices[0] if devices else '')
        if len(devices)==1:self.set_device(devices[0]);self.status.set('Android ligado automaticamente.')
        elif devices:self.status.set('Seleciona o dispositivo e carrega Ligar.')
        else:self.status.set('Sem dispositivos ADB autorizados.')
    def set_device(self,serial):
        if self.device and self.device.serial==serial:return
        self.device=Device('adb',serial);self.serial.set(serial);self.invalidate_capture(clear_image=True);self.request_capture('tree')
    def connect(self):
        if self.proc:raise StudioError('O dispositivo está reservado pela execução.')
        if not self.serial.get():raise StudioError('Seleciona um dispositivo autorizado.')
        self.set_device(self.serial.get());self.capture()
    def invalidate_capture(self,clear_image=False):
        self.capture_epoch+=1;self.pause_frozen=False;self.hierarchy=None;self.node=None;self.selected_node=None;self.frame_time=0;self.next_screen=0;self.next_tree=0
        if clear_image:self.img=None
        self.capture_label.set('A atualizar captura e testIDs…');self.inspect.set('A aguardar hierarquia atualizada.');self.render();self.update_xpath_matches()
    def request_capture(self,kind):
        if not self.device or self.busy or kind in self.capture_tasks or self.closing:return False
        epoch=self.capture_epoch;device=self.device;token=object();self.capture_tasks[kind]=token
        if kind=='tree':self.next_tree=time.monotonic()+2.5
        else:self.next_screen=time.monotonic()+.45
        def run():
            try:
                result=inspect_snapshot(device) if kind=='tree' else Capture(device.screen(),None,time.monotonic())
                self.events.put(('capture',kind,token,epoch,result,None))
            except Exception as e:self.events.put(('capture',kind,token,epoch,None,e))
        threading.Thread(target=run,daemon=True).start();return True
    def capture_result(self,kind,token,epoch,result,error):
        if self.capture_tasks.get(kind) is not token:return
        del self.capture_tasks[kind]
        if epoch!=self.capture_epoch or (self.pause_frozen and kind=='screen'):return
        if error:
            if kind=='tree':
                self.capture_label.set(str(error));self.next_tree=time.monotonic()+1
            else:
                self.hierarchy=None;self.node=None;self.selected_node=None;self.capture_label.set('Captura indisponível: '+str(error));self.render();self.refresh_hover();self.update_xpath_matches()
            return
        same=same_frame(self.img,result.image)
        if result.timestamp<self.frame_time and not same:return
        if kind=='tree' and result.hierarchy is not None:self.pause_capture_pending=False
        if not same:
            self.hierarchy=None;self.node=None;self.selected_node=None;self.inspect.set('Ecrã mudou — a atualizar testIDs.');self.next_tree=min(self.next_tree,time.monotonic()+.25)
        self.img=result.image;self.frame_time=max(self.frame_time,result.timestamp)
        if kind=='tree':
            self.hierarchy=result.hierarchy;self.node=None;self.selected_node=None
            if result.hierarchy is None:self.next_tree=time.monotonic()+.7
            elif self.debug_state=='paused':self.pause_frozen=True
        self.capture_label.set((f'{len(self.hierarchy.nodes)} elementos · hover disponível' if self.hierarchy else result.note or 'Captura atual · hierarquia a atualizar')+(' · PAUSADO / captura fixada' if self.pause_frozen else ' · PAUSADO' if self.debug_state=='paused' else ''))
        if not same or kind=='tree':self.render();self.update_xpath_matches();self.refresh_hover()
    def capture(self):
        if not self.device:raise StudioError('Liga um dispositivo primeiro.')
        if self.pause_frozen:self.invalidate_capture()
        self.next_tree=0
        if not self.keyword_active:self.request_capture('tree')
        self.request_capture('screen')
    def show_snapshot(self,result):
        # Manual Android actions use the same coherent inspection path.
        self.img=result.image;self.hierarchy=result.hierarchy;self.frame_time=result.timestamp;self.node=None;self.selected_node=None;self.render();self.update_xpath_matches();self.refresh_hover()
        self.capture_label.set(f'{len(self.hierarchy.nodes)} elementos · hover disponível' if self.hierarchy else result.note)
    def auto_refresh(self):
        if not self.closing:
            if self.pause_capture_pending and time.monotonic()>=self.pause_deadline:
                self.pause_capture_pending=False;self.log('[Inspector] Ainda sem hierarquia estável; podes avançar ou pedir nova captura.\n')
            if self.device and not self.busy and not self.pause_frozen and (self.live.get() or self.proc or self.pause_capture_pending):
                now=time.monotonic()
                if now>=self.next_screen:self.request_capture('screen')
                if now>=self.next_tree and (not self.keyword_active or self.debug_state=='paused'):self.request_capture('tree')
            self.after(250,self.auto_refresh)
    def render(self):
        self.canvas.delete('all'); self.rect=None;self.action_overlay=None
        if self.img is None:return
        w,h=self.img.size; W=max(1,self.canvas.winfo_width()); H=max(1,self.canvas.winfo_height()); self.scale=min(W/w,H/h); size=(max(1,int(w*self.scale)),max(1,int(h*self.scale))); self.offset=((W-size[0])/2,(H-size[1])/2); self.photo=ImageTk.PhotoImage(self.img.resize(size)); self.canvas.create_image(*self.offset,image=self.photo,anchor='nw');self.draw_action_target()
    def draw_action_target(self):
        if self.action_overlay:self.canvas.delete(self.action_overlay);self.action_overlay=None
        if not self.keyword_active or not self.active_xpath or not self.hierarchy:return
        try:nodes=self.hierarchy.matches(self.active_xpath)
        except StudioError:return
        if len(nodes)!=1:return
        x,y,X,Y=nodes[0].bounds;ox,oy=self.offset;s=self.scale
        self.action_overlay=self.canvas.create_rectangle(ox+x*s,oy+y*s,ox+X*s,oy+Y*s,outline='#f4bf75',width=3,dash=(5,3))
    def point(self,e):return int((e.x-self.offset[0])/self.scale),int((e.y-self.offset[1])/self.scale)
    def hits(self,e):return self.hierarchy.hits(*self.point(e)) if self.hierarchy else []
    def show_node(self,n):
        self.canvas.delete('hover-tip')
        if self.rect:self.canvas.delete(self.rect)
        self.rect=None
        if n is None:
            self.inspect.set('Passa o rato sobre um elemento.' if self.hierarchy else 'A aguardar hierarquia atualizada.');return
        x,y,X,Y=n.bounds; ox,oy=self.offset; s=self.scale; self.rect=self.canvas.create_rectangle(ox+x*s,oy+y*s,ox+X*s,oy+Y*s,outline='#56e79b',width=2)
        a=n.attrs; ident=a.get('resource-id') or '—';self.inspect.set(f"testID / resource-id: {ident}\nTexto: {a.get('text') or '—'} | Desc: {a.get('content-desc') or '—'}\n{a.get('class','')} | {n.bounds}")
        if self.hover_point:
            # Keep the tooltip inside the phone canvas, independent of pixel scaling.
            label='testID: '+ident if ident!='—' else 'Sem testID exposto'
            W=max(1,self.canvas.winfo_width());H=max(1,self.canvas.winfo_height());px,py=self.hover_point
            tip=self.canvas.create_text(0,0,text=label,fill='#e6edf3',font=('DejaVu Sans Mono',9),anchor='nw',width=max(80,W-16),tags='hover-tip')
            x0,y0,x1,y1=self.canvas.bbox(tip); tw=x1-x0;th=y1-y0
            tx=max(5,min(px+12,W-tw-8));ty=py+16 if py+16+th+5<H else max(3,py-th-10)
            self.canvas.coords(tip,tx,ty);bb=self.canvas.bbox(tip);bg=self.canvas.create_rectangle(bb[0]-3,bb[1]-3,bb[2]+3,bb[3]+3,fill='#25282e',outline='#56e79b',tags='hover-tip');self.canvas.tag_lower(bg,tip)

    def hover(self,e):
        self.hover_point=(e.x,e.y); self.refresh_hover()
    def refresh_hover(self):
        if self.hover_point and self.hierarchy:
            from types import SimpleNamespace
            self.node=preferred_hit(self.hits(SimpleNamespace(x=self.hover_point[0],y=self.hover_point[1])));self.show_node(self.node)
        else:self.show_node(self.selected_node if self.hierarchy else None)
    def clear_hover(self):self.hover_point=None;self.node=None;self.show_node(self.selected_node if self.hierarchy else None)
    def select_node(self,e):
        if not self.hierarchy:return
        if self.control.get() and not self.proc:
            x,y=self.point(e)
            if self.img and 0<=x<self.img.width and 0<=y<self.img.height:self.guard(lambda:self.device_action(lambda d:d.tap(x,y)))
            return
        self.hover(e); n=self.node
        if n:self.selected_node=n; self.package.set(n.attrs.get('package','') or self.package.get());self.testid.set(n.attrs.get('resource-id','')); self.xp.set(self.hierarchy.locator(n)[0]); self.show_node(n); self.update_inspector_alias()
    def update_inspector_alias(self):
        self.alias_value.set('')
        if not self.rootdir:return
        if not (self.rootdir/sync.ALIAS_PATH).exists():return
        mapping,_=sync.aliases(self.rootdir); ident=self.testid.get(); xp=self.xp.get(); matches=[k for k,(loc,strategy) in sync.repo_entries(self.rootdir).items() if strategy=='XPATH' and loc==xp]
        if len(matches)==1:self.alias_value.set(sync.preferred_alias(self.rootdir,matches[0]))
        elif ident in mapping:self.alias_value.set(ident)
        elif ':id/' in ident and ident.split(':id/',1)[1] in mapping:self.alias_value.set(ident.split(':id/',1)[1])
    def copy_inspector_alias(self):
        if not self.alias_value.get():raise StudioError('Sem alias identificado; gera os aliases ou guarda o objeto primeiro.')
        self.copy('nativeobjects.Objects.obj('+groovy_string(self.alias_value.get())+')')
    def copy_repository_alias(self,path):
        root=self.require_project(); key=path.relative_to(root/'Object Repository').as_posix()[:-3]
        self.generate_aliases()
        mapping,amb=sync.aliases(root);alias=sync.preferred_alias(root,key)
        if mapping.get(alias)!=key:raise StudioError('Alias ambíguo ou objeto sem locator suportado: '+key)
        self.copy('nativeobjects.Objects.obj('+groovy_string(alias)+')');self.status.set('Alias copiado: '+alias)
    def generate_xpath(self):self.xp.set(p.testid_xpath(self.testid.get(),self.package.get()))
    def update_xpath_matches(self):
        if not self.hierarchy or not self.xp.get():self.match_label.set('');return
        try:self.match_label.set(f'{len(self.hierarchy.matches(self.xp.get()))} correspondências na última captura')
        except Exception:self.match_label.set('XPath inválido')
    def check_xpath(self):
        if not self.hierarchy:raise StudioError('Captura primeiro a hierarquia Android.')
        nodes=self.hierarchy.matches(self.xp.get()); self.log(f'XPath: {len(nodes)} elementos na última captura.\n'); self.status.set(f'{len(nodes)} correspondências (1 = único nesta captura).');
        if len(nodes)==1:self.show_node(nodes[0])
    def save_object(self):
        root=self.require_project(); name=simpledialog.askstring('Objeto nativo .rs','Caminho dentro do Object Repository:',initialvalue='AutoReact/Manual/'+(self.testid.get().split('/')[-1] or 'element'),parent=self)
        if not name:return
        obj=p.make_object(root,name,self.xp.get()); self.refresh_tree(); self.log(f'Objeto criado: {obj.relative_to(root)}\n'); self.copy('findTestObject('+groovy_string(obj.relative_to(root/'Object Repository').with_suffix('').as_posix())+')'); self.sync_fingerprint=None
    def device_action(self,fn):
        if self.proc and self.proc.poll() is None:raise StudioError('Para a execução antes de controlar o telefone manualmente.')
        if not self.device:raise StudioError('Liga o Android primeiro.')
        d=self.device
        self.invalidate_capture()
        def go():fn(d); return inspect_snapshot(d)
        self.work(go,self.show_snapshot)
    def test_action(self):
        a={'kind':self.action.get(),'xpath':self.xp.get(),'value':self.value.get(),'timeout':10}; validate_action(a); self.device_action(lambda d:d.execute(a)); self.log('Ação ADB: '+a['kind']+'\n')
    def insert_groovy(self):
        if self.proc:raise StudioError('Termina a execução antes de editar o código.')
        if not self.file or self.file.suffix!='.groovy':raise StudioError('Abre um ficheiro Groovy primeiro.')
        a={'kind':self.action.get(),'xpath':self.xp.get(),'value':self.value.get(),'timeout':10}; validate_action(a)
        import uuid
        var='nativeTarget_'+uuid.uuid4().hex[:8]
        k=a['kind']; xp=groovy_string(a['xpath']); v=groovy_string(a['value']); prefix=''; target=''
        if k in ('tap','set text','verify visible','verify absent','long press','scroll and tap'):
            if k=='scroll and tap':raise StudioError('Para scroll and tap usa o teu helper existente; não é inserido um helper oculto.')
            # Fully qualified names avoid altering the user's imports or helper APIs.
            cls='com.kms.katalon.core.testobject.MobileTestObject'; ls='com.kms.katalon.core.enums.mobile.LocatorStrategy.XPATH'; target='new '+cls+'('+groovy_string(var)+')'; prefix=f'def {var} = {target}\n{var}.setLocatorStrategy({ls})\n{var}.setLocatorValue({ls}, {xp})\n'
        M='com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords'; FH='com.kms.katalon.core.model.FailureHandling.STOP_ON_FAILURE'; calls={'tap':f'{M}.tap({var}, 10, {FH})','set text':f'{M}.setText({var}, {v}, 10, {FH})','verify visible':f'assert {M}.verifyElementVisible({var}, 10, {FH})','verify absent':f'assert {M}.verifyElementNotExist({var}, 10, {FH})','long press':f'{M}.tapAndHold({var}, 2, 10, {FH})','back':f'{M}.pressBack({FH})','launch':f'{M}.startExistingApplication({v})','wait':f'sleep({int(float(a["value"])*1000)}L)' if k=='wait' else ''}
        if k.startswith('scroll '):raise StudioError('Usa o teu helper scrollUp()/scrollDown() no código.')
        code=prefix+calls[k]; self.editor.insert('insert',code+'\n')
    def maybe_setup_sync(self):
        if not self.rootdir:return
        cfg=sync.load_config(self.rootdir)
        if cfg.get('package'):self.package.set(cfg['package'])
        if not cfg:
            candidate=self.rootdir.parent/'code/mobile'
            if (candidate/'src').is_dir() or (candidate/'app').is_dir():
                if messagebox.askyesno('React Native',f'Ativar sincronização automática de {candidate}?\nObjetos existentes serão preservados.',parent=self):
                    sync.save_config(self.rootdir,{'enabled':True,'react':str(candidate),'package':self.package.get() or sync.android_package(candidate),'exclude':[],'ignore':[],'strict':False})
                else:sync.save_config(self.rootdir,{'enabled':False})
        self.guard(self.maybe_sync)
    def configure_sync(self):
        root=self.require_project()
        if self.proc or self.sync_process:raise StudioError('Termina a execução/sincronização primeiro.')
        cfg=sync.load_config(root); win=tk.Toplevel(self);win.title('React Native / avisos');win.transient(self);win.geometry('700x420');win.grab_set()
        enabled=tk.BooleanVar(value=cfg.get('enabled',True));react=tk.StringVar(value=cfg.get('react',str(root.parent/'code/mobile')));pkg=tk.StringVar(value=cfg.get('package',self.package.get()));exclude=tk.StringVar(value=', '.join(cfg.get('exclude',[])));ignore=tk.StringVar(value=', '.join(cfg.get('ignore',[])));strict=tk.BooleanVar(value=cfg.get('strict',False));legacy=tk.StringVar(value=cfg.get('legacy_parser',''))
        ttk.Checkbutton(win,text='Sincronizar ao abrir, quando o TSX mudar e antes de Run',variable=enabled).pack(anchor='w',padx=12,pady=8)
        for label,var in [('Raiz React Native',react),('Package Android (vazio = deteção automática)',pkg),('Ignorar avisos nestes globs (vírgulas)',exclude),('Ignorar códigos de aviso (vírgulas)',ignore),('Parser tsx_inventory.cjs original (opcional)',legacy)]:
            row=ttk.Frame(win);row.pack(fill='x',padx=10,pady=3);ttk.Label(row,text=label).pack(anchor='w');ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True)
            if var is react:self.button(row,'…',lambda:react.set(filedialog.askdirectory(parent=win) or react.get()))
            elif var is legacy:self.button(row,'…',lambda:legacy.set(filedialog.askopenfilename(parent=win,filetypes=[('Node parser','*.cjs')]) or legacy.get()))
        ttk.Checkbutton(win,text='Modo estrito: bloquear geração se houver avisos ativos',variable=strict).pack(anchor='w',padx=12,pady=6)
        ttk.Label(win,text='CLICKABLE_MISSING_TESTID · CLICKABLE_DYNAMIC_TESTID · NAME_COLLISION').pack(anchor='w',padx=12)
        def save():
            if enabled.get() and not Path(react.get()).is_dir():raise StudioError('Raiz React inválida.')
            sync.save_config(root,{'enabled':enabled.get(),'react':str(Path(react.get()).expanduser().resolve()),'package':pkg.get().strip(),'exclude':[v.strip() for v in exclude.get().split(',') if v.strip()],'ignore':[v.strip() for v in ignore.get().split(',') if v.strip()],'strict':strict.get(),'legacy_parser':legacy.get().strip()});win.destroy();self.sync_fingerprint=None;self.maybe_sync()
        self.button(win,'Guardar',save,side='bottom')
    def generate_aliases(self):
        root=self.require_project()
        if self.proc or self.sync_process:raise StudioError('Termina a execução/sincronização primeiro.')
        if self.dirty():raise StudioError('Guarda primeiro o ficheiro aberto.')
        mapping,amb=sync.write_aliases(root);self.log(f'[Aliases] {len(mapping)} únicos; {len(amb)} ambíguos.\n');self.refresh_tree()
    def maybe_sync(self):
        if not self.rootdir or self.proc or self.sync_process or self.dirty():return
        cfg=sync.load_config(self.rootdir)
        if not cfg.get('enabled') or not cfg.get('react'):return
        fingerprint=sync.fingerprint(self.rootdir,cfg)
        if fingerprint==self.sync_fingerprint:return
        self.sync_fingerprint=fingerprint
        args=[sys.executable,str(Path(__file__).with_name('object_sync.py')),'--project',str(self.rootdir),'--react',cfg['react'],'--package',cfg.get('package','')]
        for v in cfg.get('exclude',[]):args+=['--exclude',v]
        for v in cfg.get('ignore',[]):args+=['--ignore',v]
        if cfg.get('strict'):args+=['--strict']
        if cfg.get('legacy_parser'):args+=['--tsx-parser',cfg['legacy_parser']]
        self.start_process(args,cwd=self.rootdir,syncing=True)
    def auto_sync_tick(self):
        if self.closing:return
        try:self.maybe_sync()
        except Exception as e:self.log('[Sync] '+str(e)+'\n')
        self.after(5000,self.auto_sync_tick)
    def refresh_run_targets(self):
        if not self.rootdir:return
        from execution import run_configurations
        choices=run_configurations(self.rootdir)
        if self.run_target and self.run_target.is_file() and self.run_target not in choices:
            choices.append(self.run_target)
        elif self.run_target and not self.run_target.is_file():
            self.run_target=None
        self.run_picker['values']=[v.relative_to(self.rootdir).as_posix() for v in choices]
        self.run_label.set(self.run_target.relative_to(self.rootdir).as_posix() if self.run_target else '')
    def set_run_target(self,path):
        from execution import artifact, is_cucumber_steps
        kind,path=artifact(self.require_project(),path)
        if kind=='groovy' and is_cucumber_steps(path):
            raise StudioError('Este Groovy contém steps Cucumber. Seleciona o Test Case (.tc) ou a Feature (.feature) na configuração Run/Debug.')
        self.run_target=path; self.refresh_run_targets()
        return kind,path
    def pick_run_target(self):
        if self.proc:return
        self.set_run_target(self.rootdir/self.run_label.get())
    def tree_selected(self,e=None):
        # Only selecting a native test in the project tree changes configuration.
        # Opening a source/feature in an editor tab must not change the launch target.
        if self.proc:return
        path=self.paths.get(self.tree.focus())
        if path and path.is_file() and path.suffix in ('.tc','.ts'):
            try:self.set_run_target(path)
            except StudioError as exc:self.status.set(str(exc))
    def new_folder(self,folder):
        name=simpledialog.askstring('Nova pasta','Nome:',parent=self)
        if name:p.inside(self.require_project(),folder/p.namepath(name)).mkdir(parents=False,exist_ok=False);self.refresh_tree()
    def run_context(self,event):
        item=self.tree.identify_row(event.y); path=self.paths.get(item) if item else self.rootdir
        if not path:return
        if item:self.tree.selection_set(item);self.tree.focus(item)
        menu=tk.Menu(self,tearoff=False)
        if path.is_dir():
            new=tk.Menu(menu,tearoff=False);menu.add_cascade(label='New',menu=new)
            new.add_command(label='Directory',command=lambda:self.guard(lambda:self.new_folder(path)))
            new.add_command(label='File',command=lambda:self.guard(lambda:self.new_file(path)))
            if path.is_relative_to(self.rootdir/'Test Cases'):new.add_command(label='Test Case',command=lambda:self.guard(lambda:self.new_case(path)))
            elif path.is_relative_to(self.rootdir/'Test Suites'):new.add_command(label='Test Suite',command=lambda:self.guard(lambda:self.new_suite(path)))
            elif path.is_relative_to(self.rootdir/'Include/features'):new.add_command(label='Gherkin Feature',command=lambda:self.guard(lambda:self.new_file(path,'.feature')))
            else:new.add_command(label='Groovy File',command=lambda:self.guard(lambda:self.new_file(path,'.groovy')))
            menu.add_command(label='Refresh',command=self.refresh_tree)
        elif path.is_file():
            if path.suffix=='.rs' and path.is_relative_to(self.rootdir/'Object Repository'):menu.add_command(label='Copy Groovy alias',command=lambda:self.guard(lambda:self.copy_repository_alias(path)))
            menu.add_command(label='Open',command=lambda:self.guard(self.open_selected))
            if path.suffix in ('.tc','.ts','.groovy','.feature'):
                from execution import is_cucumber_steps
                if path.suffix=='.groovy' and is_cucumber_steps(path):
                    menu.add_command(label='Debug configuração (.tc / .feature)',command=lambda:self.guard(lambda:self.run_native(True)))
                else:
                    menu.add_command(label='Run',command=lambda:self.guard(lambda:self.run_native(target=path)));menu.add_command(label='Debug',command=lambda:self.guard(lambda:self.run_native(True,target=path)));menu.add_command(label='Run com fontes explícitas…',command=lambda:self.guard(lambda:self.run_native(select_sources=True,target=path)))
            menu.add_command(label='Copy relative path',command=lambda:self.copy(path.relative_to(self.rootdir).as_posix()))
        menu.tk_popup(event.x_root,event.y_root)
    def run_native(self,debug=False,select_sources=False,target=None):
        root=self.require_project()
        if self.busy or self.sync_process: raise StudioError('Espera pela operação Android/sincronização atual.')
        if self.proc and self.proc.poll() is None: raise StudioError('Já existe uma execução.')
        self.save()
        if debug and not self.breakpoints:
            raise StudioError('Sem breakpoints neste projeto. Abre o Groovy dos steps e clica na margem de uma linha executável.')
        # Explicit context target, or the independent Run/Debug configuration.
        # Never use the current editor tab as an implicit entry point.
        if target is None:target=self.run_target
        if target is None:
            selected=self.paths.get(self.tree.focus())
            if selected and selected.suffix in ('.tc','.ts') and selected.is_file():target=selected
        if target is None:raise StudioError('Seleciona um Test Case ou Feature na configuração Run/Debug, ou usa Run/Debug no menu de contexto do ficheiro executável.')
        kind,path=self.set_run_target(target)
        serial=self.serial.get().strip()
        cmd=[sys.executable,str(Path(__file__).with_name('runner.py')),'--project',str(root),'--target',str(path)]
        if serial: cmd+=['--serial',serial]
        if select_sources:
            sources=filedialog.askopenfilenames(parent=self,initialdir=root/'Include'/'scripts'/'groovy',title='Seleciona todos os steps, hooks e dependências necessários',filetypes=[('Groovy','*.groovy')])
            if not sources:return
            for source in sources: cmd+=['--source',str(source)]
        if debug:
            self.debug_armed=False
            if not shutil.which('java'):raise StudioError('Instala um JDK com o módulo jdk.jdi.')
            import socket
            with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            self.debug_port=port;self.debug_attaching=False;self.debug_ended=False;cmd+=['--debug','--port',str(port)]
        else:
            self.debug_port=None;self.debug_attaching=False
        mode='DEBUG' if debug else 'RUN'
        self.active_target=path;self.debug_state='starting' if debug else 'running';self.update_debug_buttons();self.launch_mode.set(mode+' · ativo');self.debug_status.set(mode+' · A compilar…');self.debug_location=None;self.mark_debug_line();self.clear_debug_panels()
        self.log(f'\n[Native MVP 0.6 · {mode} · {kind} · {path.relative_to(root)}]\n')
        if debug:self.log(f'[DEBUG] {len(self.breakpoints)} breakpoint(s) locais; JDWP ativado na porta {self.debug_port}.\n')
        elif self.breakpoints:self.log(f'[RUN] {len(self.breakpoints)} breakpoint(s) serão ignorados. Para parar no código, usa Debug (F6).\n')
        self.keyword_active=False;self.active_xpath='';self.mobile_action_label.set('');self.start_process(cmd,cwd=root);self.editor.configure(state='disabled');self.devices.configure(state='disabled');self.run_picker.configure(state='disabled');self.launch_run_button.configure(state='disabled');self.launch_debug_button.configure(state='disabled');self.invalidate_capture()
    def run_external(self):
        root=self.require_project();
        if not self.ask_save():return
        s=simpledialog.askstring('Executar comando','Comando local (sem shell). Ex.: groovyc -cp ... ficheiro.groovy ou comando KRE:',parent=self)
        if s:self.start_process(shlex.split(s),cwd=root)
    def start_process(self,args,cwd=None,debug=False,syncing=False):
        active=self.sync_process if syncing else self.debugproc if debug else self.proc
        if active and active.poll() is None:raise StudioError('Já existe um processo deste tipo em curso.')
        if not args:raise StudioError('Comando vazio.')
        self.log('\n[Iniciar processo: '+Path(args[0]).name+']\n'); proc=subprocess.Popen(args,cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0,start_new_session=True)
        if syncing:self.sync_process=proc
        elif debug:self.debugproc=proc; self.input_target.set('Debugger'); self.debug_controls.pack(side='left')
        else:self.proc=proc; self.input_target.set('Processo')
        def reader():
            import codecs
            decoder=codecs.getincrementaldecoder('utf-8')('replace');pending=''
            while True:
                data=proc.stdout.read(4096)
                if not data:break
                pending+=decoder.decode(data)
                while '\n' in pending:
                    line,pending=pending.split('\n',1);self.events.put(('log',line+'\n',proc))
            pending+=decoder.decode(b'',final=True)
            if pending:self.events.put(('log',pending,proc))
            self.events.put(('exit',proc,proc.wait()))
        threading.Thread(target=reader,daemon=True).start()
    def auto_attach_debug(self):
        controller=Path(__file__).with_name('runtime')/'debug'/'DebugController.java'
        self.start_process(['java','--add-modules','jdk.jdi',str(controller),str(self.debug_port)],cwd=self.rootdir,debug=True)
    def send_breakpoints(self):
        # Compute the source key again from the saved code, not from stale class names.
        commands={breakpoint_command(path,line) for path,line in self.breakpoints}
        if not commands:raise StudioError('Sem breakpoints: execução Debug cancelada.')
        for command in sorted(commands):self.send(command,self.debugproc)
        self.log(f'[Debug] A registar {len(commands)} breakpoint(s); JVM ainda suspensa.\n')
        self.send(f'arm {len(commands)}',self.debugproc)
    def update_debug_buttons(self):
        for button in self.debug_buttons:button.configure(state='normal' if self.debug_state=='paused' else 'disabled')
    def panel(self,widget,text):
        widget.configure(state='normal');widget.delete('1.0','end');widget.insert('1.0',text);widget.configure(state='disabled')
    def clear_debug_panels(self):
        self.panel(self.variables,'');self.panel(self.stack_view,'')
    def mark_debug_line(self):
        self.editor.tag_remove('debugline','1.0','end')
        if self.debug_location and self.debug_location[0]==self.file:
            line=self.debug_location[1];self.editor.tag_add('debugline',f'{line}.0',f'{line+1}.0');self.editor.see(f'{line}.0')
        self.draw_lines()
    def handle_native(self,kind,fields):
        if kind=='DEVICE' and fields:
            self.set_device(fields[0]);self.log('[Android] Captura ligada ao mesmo dispositivo do runtime.\n')
        elif kind=='ACTION_START':
            self.keyword_active=True;self.active_xpath=fields[1];self.mobile_action_label.set('Mobile · '+fields[0]+(' · '+fields[1] if fields[1] else ''));self.draw_action_target()
        elif kind=='TARGET':
            self.active_xpath=fields[0];self.mobile_action_label.set('Alvo Mobile · '+(fields[1] or fields[0]));self.draw_action_target()
        elif kind=='ACTION_END':
            self.keyword_active=False;self.active_xpath='';self.mobile_action_label.set('Última ação: '+fields[0]+' · '+fields[1]);self.draw_action_target();self.next_tree=0

    def handle_debug(self,kind,fields):
        if kind=='READY':
            self.debug_attaching=False;self.send_breakpoints()
        elif kind=='ARMED':
            self.debug_armed=True;self.log(f'[Debug] {fields[0]} breakpoint(s) registado(s); a iniciar execução.\n')
        elif kind=='ARM_FAILED':
            self.log('[Debug] '+fields[0]+'; execução cancelada.\n');self.stop_process()
        elif kind=='BOUND':self.log(f'[Debug] Breakpoint confirmado: {fields[2]}:{fields[1]}\n')
        elif kind=='UNBOUND':self.log(f'[Debug] Aviso: breakpoint não atingível/sem bytecode nesta execução: {fields[0]}:{fields[1]}\n')
        elif kind=='UNHIT':self.log(f'[Debug] Breakpoint confirmado mas não atingido: {fields[0]}:{fields[1]}\n')
        elif kind=='REGISTERED':self.log(f'[Debug] Breakpoint registado: {fields[0]}:{fields[1]}\n')
        elif kind=='REMOVED':self.log(f'[Debug] Breakpoint removido: {fields[0]}:{fields[1]}\n')
        elif kind=='RUNNING':
            self.debug_state='running';self.update_debug_buttons();self.debug_status.set('DEBUG · A executar…');self.debug_location=None;self.pause_capture_pending=False;self.mark_debug_line();self.clear_debug_panels();self.invalidate_capture()
        elif kind=='PAUSED':
            reason,cls,src,line,method=fields;line=int(line);self.debug_state='paused';self.update_debug_buttons();self.keyword_active=False;self.active_xpath='';self.debug_status.set(f'Pausado · {src.rsplit("/",1)[-1]}:{line}');self.log(f'[Debug] {reason} · {cls}.{method} ({src}:{line}) — antes da instrução.\n')
            self.invalidate_capture();self.pause_capture_pending=bool(self.device);self.pause_deadline=time.monotonic()+8;self.request_capture('screen');self.request_capture('tree')
            path=source_file(self.rootdir,cls,src)
            self.debug_location=(path,line) if path else None
            if path and not self.dirty():
                selected=self.tree.focus();self.open_file(path)
                if selected and self.tree.exists(selected):self.tree.focus(selected);self.tree.selection_set(selected)
            elif not path:self.log('[Debug] Fonte não encontrada ou ambígua: '+src+'\n')
            self.mark_debug_line()
        elif kind=='LOCALS':self.panel(self.variables,fields[0])
        elif kind=='STACK':self.panel(self.stack_view,fields[0])
        elif kind=='ENDED':self.debug_ended=True;self.debug_state='ended';self.update_debug_buttons();self.debug_status.set('JVM terminou')
        elif kind in ('INFO','ERROR'):
            self.log('[Debug] '+fields[0]+'\n')
            if kind=='ERROR' and self.debug_state=='resuming':self.debug_state='paused';self.update_debug_buttons();self.debug_status.set('Pausado · erro no comando')
            elif kind=='ERROR' and not self.debug_armed:self.stop_process()
    def jdb(self,cmd):
        if not self.debugproc or self.debug_state!='paused':
            self.status.set('Step/Resume disponível quando o debugger estiver pausado.');self.log('[Debug] Comando '+cmd+' ignorado: execução não está pausada.\n');return
        if cmd in ('cont','step','next','out'):
            # Capture is read-only and must never silently block a VM command.
            if self.pause_capture_pending:self.log('[Inspector] Captura pendente; a avançar sem esperar pela hierarquia.\n')
            self.pause_capture_pending=False;self.invalidate_capture()
            location=f'{self.debug_location[0].name}:{self.debug_location[1]}' if self.debug_location else 'linha atual'
            self.log(f'[Debug] {cmd} solicitado em {location}; a executar.\n')
            self.debug_state='resuming';self.update_debug_buttons();self.debug_status.set('A retomar…')
        self.send(cmd,self.debugproc)
    def breakpoint(self,line=None):
        if not self.file or self.file.suffix!='.groovy':raise StudioError('Abre um ficheiro Groovy.')
        line=line or int(self.editor.index('insert').split('.')[0]); key=(str(self.file),line)
        remove=key in self.breakpoints
        if remove:self.breakpoints.pop(key)
        else:
            text=self.editor.get(f'{line}.0',f'{line}.end').strip()
            if not text or text.startswith(('//','/*','*','package ','import ')) or text in ('{','}'):
                self.status.set('Escolhe uma linha Groovy executável.');return
            self.breakpoints[key]=source_key(self.file)
        try:save_breakpoints(self.rootdir,self.breakpoints)
        except (OSError,ValueError) as e:self.log('[Debug] Não foi possível guardar breakpoints: '+str(e)+'\n')
        self.draw_lines(); self.log(f'[Breakpoint local] {"removido" if remove else "adicionado"}: {self.file.name}:{line} ({len(self.breakpoints)} no projeto)\n')
        if self.debugproc and self.debugproc.poll() is None and not self.debug_attaching:
            self.send(breakpoint_command(self.file,line,remove),self.debugproc)
        else:self.log('Breakpoint guardado para a próxima execução Debug.\n')
    def send(self,s,proc=None):
        proc=proc or (self.debugproc if self.input_target.get()=='Debugger' else self.proc)
        if not proc or proc.poll() is not None:raise StudioError('Não há processo ativo.')
        proc.stdin.write((s+'\n').encode()); proc.stdin.flush()
    def stop_process(self):
        for proc in (self.debugproc,self.proc,self.sync_process):
            if proc and proc.poll() is None:
                try: os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError: pass
    def close(self):
        if not self.guard(self.ask_save):return
        self.save_layout();self.closing=True; self.stop_process();
        if not self.analysis_running:self.analyzer.close()
        self.destroy()

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('project',nargs='?'); ap.add_argument('--new',type=Path); ap.add_argument('--template',type=Path); ap.add_argument('--clone',action='store_true'); ap.add_argument('--validate',action='store_true'); args=ap.parse_args()
    if args.new:
        root=p.new_project(args.new,args.template,args.clone); print(root)
    elif args.validate:
        if not args.project:ap.error('--validate requer um projeto')
        issues=p.validate(Path(args.project)); print('\n'.join(issues) if issues else 'Estrutura válida (sem compilação)'); raise SystemExit(bool(issues))
    else:Studio(args.project).mainloop()
