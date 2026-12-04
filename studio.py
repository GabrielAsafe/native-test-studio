#!/usr/bin/env python3
"""Native Katalon workspace, Android inspector and independent MVP runtime."""
import argparse, os, queue, re, shlex, subprocess, threading, traceback, sys, signal
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from PIL import ImageTk
from lxml import etree
from android import Device, adb_devices, StudioError, validate_action, groovy_string, xpath_literal
import project as p

TEXT_EXT={'.groovy','.feature','.tc','.rs','.ts','.prj','.glbl','.xml','.json','.md','.txt','.properties','.py','.cjs','.js','.yaml','.yml','.gradle','.csv','.dat','.log','.sh','.ps1','.gitignore'}
BG='#161b22'; FG='#e6edf3'

class Studio(tk.Tk):
    def __init__(self,root=None):
        super().__init__(); self.title('Native Test Studio · Katalon workspace'); self.geometry('1500x900'); self.minsize(1000,650)
        self.rootdir=None; self.file=None; self.original=None; self.original_text=''; self.device=None; self.img=None; self.hierarchy=None; self.photo=None; self.node=None; self.selected_node=None; self.rect=None; self.scale=1; self.offset=(0,0); self.busy=False; self.proc=None; self.debugproc=None; self.events=queue.Queue(); self.breakpoints={}; self.closing=False
        self.style=ttk.Style(self); self.style.theme_use('clam'); self.style.configure('Treeview',background='#202832',foreground=FG,fieldbackground='#202832',rowheight=24); self.style.map('Treeview',background=[('selected','#365b83')]); self.style.configure('TButton',padding=5)
        self.build(); self.bind('<F5>',lambda e:self.guard(self.run_native)); self.bind('<F6>',lambda e:self.guard(lambda:self.run_native(True))); self.protocol('WM_DELETE_WINDOW',self.close); self.after(80,self.poll); self.after(2500,self.auto_refresh)
        if root: self.open_project(Path(root))
    def guard(self,fn):
        try: return fn()
        except Exception as e: self.log('ERRO: '+str(e)+'\n'); messagebox.showerror('Native Test Studio',str(e),parent=self)
    def button(self,frame,text,fn,side='left',**kw): return ttk.Button(frame,text=text,command=lambda:self.guard(fn),**kw).pack(side=side,padx=2,pady=2)
    def build(self):
        menu=tk.Menu(self); self.config(menu=menu)
        file=tk.Menu(menu,tearoff=False); menu.add_cascade(label='Projeto',menu=file)
        for name,fn in [('Novo projeto vazio',lambda:self.new(False)),('Novo a partir de template',lambda:self.new(True)),('Clonar projeto existente',lambda:self.new(True,True)),('Abrir projeto',self.choose_project),('Novo ficheiro',self.new_file),('Novo Test Case',self.new_case),('Nova Test Suite',self.new_suite),('Abrir ficheiro original',self.open_raw),('Guardar',self.save),('Validar estrutura',self.validate),('Atualizar árvore',self.refresh_tree)]: file.add_command(label=name,command=lambda f=fn:self.guard(f))
        run=tk.Menu(menu,tearoff=False); menu.add_cascade(label='Executar / Debug',menu=run)
        for name,fn in [('Run selecionado (F5)',self.run_native),('Debug selecionado (F6)',lambda:self.run_native(True)),('Executar comando externo…',self.run_external),('Ligar JDB a JVM JDWP…',self.attach_jdb),('Breakpoint na linha atual…',self.breakpoint),('Enviar breakpoints locais',self.send_breakpoints),('Continuar (cont)',lambda:self.jdb('cont')),('Step into (step)',lambda:self.jdb('step')),('Step over (next)',lambda:self.jdb('next')),('Variáveis locais',lambda:self.jdb('locals')),('Stack trace',lambda:self.jdb('where')),('Terminar processo',self.stop_process)]: run.add_command(label=name,command=lambda f=fn:self.guard(f))
        bar=ttk.Frame(self); bar.pack(fill='x');
        for name,fn in [('Abrir',self.choose_project),('Novo',lambda:self.new(False)),('Guardar',self.save),('+ Test Case',self.new_case),('+ Suite',self.new_suite),('+ Ficheiro',self.new_file),('Validar',self.validate),('Sync React',self.sync_dialog),('▶ Run',self.run_native),('Debug',lambda:self.run_native(True)),('Stop',self.stop_process),('JDB',self.attach_jdb)]: self.button(bar,name,fn)
        self.status=tk.StringVar(value='Abre ou cria um projeto Katalon.'); ttk.Label(self,textvariable=self.status,anchor='w').pack(side='bottom',fill='x')
        outer=ttk.Panedwindow(self,orient='vertical'); outer.pack(fill='both',expand=True)
        main=ttk.Panedwindow(outer,orient='horizontal'); outer.add(main,weight=5)
        left=ttk.Frame(main,width=270); main.add(left,weight=1); ttk.Label(left,text='PROJETO NATIVO').pack(anchor='w',padx=5,pady=4)
        self.tree=ttk.Treeview(left,show='tree'); sb=ttk.Scrollbar(left,orient='vertical',command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); self.tree.pack(fill='both',expand=True); self.tree.bind('<<TreeviewOpen>>',self.expand); self.tree.bind('<Double-1>',lambda e:self.guard(self.open_selected)); self.paths={}
        self.tree.bind('<Button-3>',self.run_context)
        middle=ttk.Frame(main,width=700); main.add(middle,weight=4); self.filelabel=tk.StringVar(value='Nenhum ficheiro aberto'); ttk.Label(middle,textvariable=self.filelabel).pack(anchor='w',padx=4,pady=4)
        editbar=ttk.Frame(middle); editbar.pack(fill='x'); self.button(editbar,'Ir para linha',self.goto); self.button(editbar,'Procurar',self.find_text); self.button(editbar,'Breakpoint',self.breakpoint); self.button(editbar,'Abrir script do .tc',self.open_case_script)
        ed=ttk.Frame(middle); ed.pack(fill='both',expand=True); self.lines=tk.Canvas(ed,width=58,background='#222b36',highlightthickness=0); self.lines.pack(side='left',fill='y'); self.lines.bind('<Button-1>',lambda e:self.guard(lambda:self.breakpoint(int(self.editor.index('@0,'+str(e.y)).split('.')[0]))))
        self.editor=tk.Text(ed,undo=True,wrap='none',font=('DejaVu Sans Mono',11),bg=BG,fg=FG,insertbackground='white',selectbackground='#365b83',tabs=('4c',)); self.editor.pack(side='left',fill='both',expand=True)
        y=ttk.Scrollbar(ed,command=self.editor.yview); y.pack(side='right',fill='y'); self.editor.configure(yscrollcommand=lambda a,b:(y.set(a,b),self.draw_lines())); x=ttk.Scrollbar(middle,orient='horizontal',command=self.editor.xview); x.pack(fill='x'); self.editor.configure(xscrollcommand=x.set)
        self.editor.bind('<<Modified>>',self.modified); self.editor.bind('<Configure>',lambda e:self.draw_lines()); self.editor.bind('<KeyRelease>',lambda e:self.draw_lines()); self.editor.bind('<MouseWheel>',lambda e:self.after_idle(self.draw_lines)); self.editor.bind('<Button-4>',lambda e:self.after_idle(self.draw_lines)); self.editor.bind('<Button-5>',lambda e:self.after_idle(self.draw_lines))
        for tag,color in [('keyword','#ff9bce'),('string','#a5d6a7'),('comment','#8392a5'),('annotation','#d2a8ff'),('search','#f3be57')]: self.editor.tag_configure(tag,foreground=color)
        right=ttk.Frame(main,width=440); main.add(right,weight=2); top=ttk.Frame(right); top.pack(fill='x'); self.serial=tk.StringVar(); self.devices=ttk.Combobox(top,textvariable=self.serial,state='readonly',width=22); self.devices.pack(side='left',fill='x',expand=True); self.button(top,'ADB',self.list_devices); self.button(top,'Ligar',self.connect)
        buttons=ttk.Frame(right); buttons.pack(fill='x'); self.button(buttons,'Capturar',self.capture); self.button(buttons,'Voltar',lambda:self.device_action(lambda d:d.key(4))); self.button(buttons,'↑',lambda:self.device_action(lambda d:d.swipe('up'))); self.button(buttons,'↓',lambda:self.device_action(lambda d:d.swipe('down'))); self.live=tk.BooleanVar(); ttk.Checkbutton(buttons,text='Auto',variable=self.live).pack(side='left'); self.control=tk.BooleanVar(); ttk.Checkbutton(buttons,text='Clique envia tap',variable=self.control).pack(side='left')
        self.canvas=tk.Canvas(right,bg='#11161d',height=350,highlightthickness=0); self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:self.render()); self.canvas.bind('<Motion>',self.hover); self.canvas.bind('<Button-1>',self.select_node); self.canvas.bind('<Leave>',lambda e:self.clear_hover())
        self.inspect=tk.StringVar(value='Passa o rato sobre o ecrã. Clica para fixar.'); ttk.Label(right,textvariable=self.inspect,wraplength=415,justify='left').pack(fill='x',padx=4,pady=4)
        self.package=tk.StringVar(value='com.simpdabelle.smartpantry'); self.xp=tk.StringVar(); self.testid=tk.StringVar(); self.value=tk.StringVar(); self.action=tk.StringVar(value='tap');
        for title,var in [('Package',self.package),('testID',self.testid),('XPath',self.xp),('Valor',self.value)]:
            row=ttk.Frame(right); row.pack(fill='x',padx=3,pady=1); ttk.Label(row,text=title,width=9).pack(side='left'); ttk.Entry(row,textvariable=var).pack(side='left',fill='x',expand=True)
        r=ttk.Frame(right); r.pack(fill='x'); self.button(r,'Gerar XPath',self.generate_xpath); self.button(r,'Copiar',lambda:self.copy(self.xp.get())); self.button(r,'Guardar .rs',self.save_object); self.button(r,'Validar XPath',self.check_xpath)
        r=ttk.Frame(right); r.pack(fill='x'); ttk.Combobox(r,textvariable=self.action,state='readonly',values=['tap','set text','verify visible','verify absent','long press','scroll and tap','scroll down','scroll up','back','wait','launch'],width=15).pack(side='left'); self.button(r,'Testar ação',self.test_action); self.button(r,'Inserir Groovy',self.insert_groovy)
        console=ttk.Frame(outer); outer.add(console,weight=1); cb=ttk.Frame(console); cb.pack(fill='x'); ttk.Label(cb,text='CONSOLA / JDB / SYNC').pack(side='left'); self.button(cb,'Limpar',lambda:self.console.delete('1.0','end')); self.button(cb,'Parar',self.stop_process); self.input_target=tk.StringVar(value='JDB'); ttk.Combobox(cb,textvariable=self.input_target,values=['JDB','Processo'],state='readonly',width=9).pack(side='left'); self.command=tk.StringVar(); entry=ttk.Entry(cb,textvariable=self.command); entry.pack(side='left',fill='x',expand=True,padx=5); entry.bind('<Return>',lambda e:self.guard(self.send_command)); self.button(cb,'Enviar stdin',self.send_command)
        self.console=tk.Text(console,height=8,bg='#10161d',fg='#d6e0e9',font=('DejaVu Sans Mono',10),wrap='word'); self.console.pack(fill='both',expand=True)
        self.bind('<Control-s>',lambda e:(self.guard(self.save),'break')[-1]); self.bind('<Control-f>',lambda e:(self.guard(self.find_text),'break')[-1]); self.bind('<Control-o>',lambda e:(self.guard(self.choose_project),'break')[-1]);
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
        if not self.ask_save():return
        self.rootdir=path.resolve(); self.file=None; self.original=None; self.original_text=''; self.editor.delete('1.0','end'); self.editor.edit_reset(); self.filelabel.set('Nenhum ficheiro aberto'); self.title('Native Test Studio · '+str(self.rootdir)); self.refresh_tree(); self.status.set(str(self.rootdir))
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
        self.tree.delete(*self.tree.get_children()); self.paths.clear(); self.populate('',self.rootdir)
    def populate(self,item,path):
        for child in sorted(path.iterdir(),key=lambda x:(not x.is_dir(),x.name.lower())):
            if child.name in ('.git','.cache','__pycache__') or child.is_symlink():continue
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
            if path.suffix=='.tc':self.open_file(p.case_script(self.rootdir,path))
            else:self.open_file(path)
    def open_raw(self):
        path=self.paths.get(self.tree.focus())
        if path and path.is_file():self.open_file(path)
    def open_case_script(self):
        path=self.paths.get(self.tree.focus())
        if not path or path.suffix!='.tc':raise StudioError('Seleciona um .tc na árvore.')
        self.open_file(p.case_script(self.rootdir,path))
    def open_file(self,path):
        if not self.ask_save():return
        path=p.inside(self.require_project(),Path(path).relative_to(self.rootdir)); raw=path.read_bytes()
        if len(raw)>5_000_000 or b'\x00' in raw:raise StudioError('Ficheiro binário ou demasiado grande.')
        text=raw.decode('utf-8-sig'); self.file=path; self.original=raw; self.original_text=text.replace('\r\n','\n').replace('\r','\n'); self.editor.delete('1.0','end'); self.editor.insert('1.0',self.original_text); self.editor.edit_reset(); self.editor.edit_modified(False); self.modified(); self.highlight(); self.draw_lines()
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
    def highlight(self):
        self.highlight_id=None
        for tag in ('keyword','string','comment','annotation'):self.editor.tag_remove(tag,'1.0','end')
        if not self.file or self.file.suffix not in ('.groovy','.feature','.py'):return
        s=self.editor.get('1.0','end-1c'); pattern=r'(?P<comment>//[^\n]*|^\s*#[^\n]*)|(?P<string>"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')|(?P<annotation>@\w+)|(?P<keyword>\b(?:package|import|class|def|void|public|private|static|new|if|else|for|while|return|try|catch|finally|throw|assert|true|false|null|Given|When|Then|And|But|Feature|Scenario|Background|Examples|Rule)\b)'
        for m in re.finditer(pattern,s,re.M):self.editor.tag_add(m.lastgroup,f'1.0+{m.start()}c',f'1.0+{m.end()}c')
    def draw_lines(self):
        self.lines.delete('all'); i=self.editor.index('@0,0'); i=i.split('.')[0]+'.0'
        while True:
            d=self.editor.dlineinfo(i)
            if d is None:break
            y=d[1]+d[3]/2; n=int(i.split('.')[0]); self.lines.create_text(48,y,text=str(n),fill='#a8b3c5',anchor='e',font=('DejaVu Sans Mono',10))
            if (str(self.file),n) in self.breakpoints:self.lines.create_oval(5,y-5,15,y+5,fill='#ef5350',outline='')
            nxt=self.editor.index(f'{i}+1line');
            if nxt==i or self.editor.compare(nxt,'>=','end'):break
            i=nxt
    def goto(self):
        n=simpledialog.askinteger('Linha','Número de linha:',minvalue=1,parent=self)
        if n:self.editor.mark_set('insert',f'{n}.0'); self.editor.see('insert'); self.editor.focus_set()
    def find_text(self):
        s=simpledialog.askstring('Procurar','Texto:',parent=self)
        if not s:return
        self.editor.tag_remove('search','1.0','end'); i=self.editor.search(s,'insert+1c',stopindex='end',nocase=True) or self.editor.search(s,'1.0',stopindex='end',nocase=True)
        if i:self.editor.tag_add('search',i,f'{i}+{len(s)}c'); self.editor.mark_set('insert',i); self.editor.see(i)
    def new_file(self):
        root=self.require_project(); s=simpledialog.askstring('Novo ficheiro','Caminho relativo (ex. Include/features/US3.feature):',parent=self)
        if not s:return
        dest=p.inside(root,p.namepath(s))
        if dest.exists():raise StudioError('Já existe.')
        if not self.ask_save():return
        p.atomic(dest,''); self.refresh_tree(); self.open_file(dest)
    def new_case(self):
        root=self.require_project(); s=simpledialog.askstring('Novo Test Case','Nome/caminho (ex. Inventario/TC18_US3):',parent=self)
        if not s:return
        feature=None
        if messagebox.askyesno('BDD','Associar a um .feature existente?',parent=self):
            f=filedialog.askopenfilename(parent=self,initialdir=root/'Include/features',filetypes=[('Gherkin','*.feature')]);
            if not f:return
            feature=f
        if not self.ask_save():return
        dest=p.create_case(root,s,feature); self.refresh_tree(); self.open_file(dest)
    def new_suite(self):
        root=self.require_project(); cases=sorted((root/'Test Cases').rglob('*.tc'))
        if not cases:raise StudioError('Cria Test Cases primeiro.')
        name=simpledialog.askstring('Nova Test Suite','Nome/caminho:',parent=self)
        if not name:return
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
                elif kind=='log':self.log(ev[1])
                elif kind=='exit':
                    if self.proc is ev[1]:self.proc=None
                    if self.debugproc is ev[1]:self.debugproc=None
                    self.log(f'\n[Processo terminou: {ev[2]}]\n'); self.refresh_tree()
        except queue.Empty:pass
        if not self.closing:self.after(80,self.poll)
    def list_devices(self):self.work(adb_devices,self.show_devices)
    def show_devices(self,devices):
        self.devices['values']=devices
        if devices:self.serial.set(devices[0]); self.status.set('Seleciona o dispositivo e carrega Ligar.')
        else:self.status.set('Sem dispositivos ADB autorizados.')
    def connect(self):
        if not self.serial.get():raise StudioError('Seleciona um dispositivo autorizado.')
        if self.busy:raise StudioError('Operação Android em curso.')
        self.device=Device('adb',self.serial.get()); self.capture()
    def capture(self):
        if not self.device:raise StudioError('Liga um dispositivo primeiro.')
        self.status.set('A capturar ecrã e hierarquia…'); self.work(self.device.snapshot,self.show_snapshot)
    def show_snapshot(self,result):
        self.img,self.hierarchy=result; self.node=None; self.selected_node=None; self.render(); self.status.set(f'Android: {len(self.hierarchy.nodes)} elementos; captura atualizada.')
    def auto_refresh(self):
        if not self.closing:
            if self.live.get() and self.device and not self.busy and not self.proc and not self.debugproc:self.guard(self.capture)
            self.after(2500,self.auto_refresh)
    def render(self):
        self.canvas.delete('all'); self.rect=None
        if self.img is None:return
        w,h=self.img.size; W=max(1,self.canvas.winfo_width()); H=max(1,self.canvas.winfo_height()); self.scale=min(W/w,H/h); size=(max(1,int(w*self.scale)),max(1,int(h*self.scale))); self.offset=((W-size[0])/2,(H-size[1])/2); self.photo=ImageTk.PhotoImage(self.img.resize(size)); self.canvas.create_image(*self.offset,image=self.photo,anchor='nw')
    def point(self,e):return int((e.x-self.offset[0])/self.scale),int((e.y-self.offset[1])/self.scale)
    def hits(self,e):return self.hierarchy.hits(*self.point(e)) if self.hierarchy else []
    def show_node(self,n):
        if self.rect:self.canvas.delete(self.rect)
        if n is None:return
        x,y,X,Y=n.bounds; ox,oy=self.offset; s=self.scale; self.rect=self.canvas.create_rectangle(ox+x*s,oy+y*s,ox+X*s,oy+Y*s,outline='#56e79b',width=2)
        a=n.attrs; self.inspect.set(f"ID: {a.get('resource-id') or '—'}\nTexto: {a.get('text') or '—'} | Desc: {a.get('content-desc') or '—'}\n{a.get('class','')} | {n.bounds}")
    def hover(self,e):
        hits=self.hits(e); self.node=next((n for n in hits if n.attrs.get('resource-id')),hits[0] if hits else None); self.show_node(self.node)
    def clear_hover(self):self.show_node(self.selected_node)
    def select_node(self,e):
        if not self.hierarchy:return
        if self.control.get():
            x,y=self.point(e)
            if self.img and 0<=x<self.img.width and 0<=y<self.img.height:self.guard(lambda:self.device_action(lambda d:d.tap(x,y)))
            return
        self.hover(e); n=self.node
        if n:self.selected_node=n; self.testid.set(n.attrs.get('resource-id','')); self.xp.set(self.hierarchy.locator(n)[0]); self.show_node(n)
    def generate_xpath(self):self.xp.set(p.testid_xpath(self.testid.get(),self.package.get()))
    def check_xpath(self):
        if not self.hierarchy:raise StudioError('Captura primeiro a hierarquia Android.')
        nodes=self.hierarchy.matches(self.xp.get()); self.log(f'XPath: {len(nodes)} elementos na última captura.\n'); self.status.set(f'{len(nodes)} correspondências (1 = único nesta captura).');
        if len(nodes)==1:self.show_node(nodes[0])
    def save_object(self):
        root=self.require_project(); name=simpledialog.askstring('Objeto nativo .rs','Caminho dentro do Object Repository:',initialvalue='AutoReact/Manual/'+(self.testid.get().split('/')[-1] or 'element'),parent=self)
        if not name:return
        obj=p.make_object(root,name,self.xp.get()); self.refresh_tree(); self.log(f'Objeto criado: {obj.relative_to(root)}\n'); self.copy('findTestObject('+groovy_string(obj.relative_to(root/'Object Repository').with_suffix('').as_posix())+')')
    def device_action(self,fn):
        if self.proc and self.proc.poll() is None:raise StudioError('Para a execução antes de controlar o telefone manualmente.')
        if not self.device:raise StudioError('Liga o Android primeiro.')
        d=self.device
        def go():fn(d); return d.snapshot()
        self.work(go,self.show_snapshot)
    def test_action(self):
        a={'kind':self.action.get(),'xpath':self.xp.get(),'value':self.value.get(),'timeout':10}; validate_action(a); self.device_action(lambda d:d.execute(a)); self.log('Ação ADB: '+a['kind']+'\n')
    def insert_groovy(self):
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
    def sync_dialog(self):
        root=self.require_project();
        if not self.ask_save():return
        script=filedialog.askopenfilename(parent=self,title='sync_katalon_objects.py original (com dependências)',filetypes=[('Python','*.py')],initialdir=Path(__file__).parent/'integrations')
        if not script:return
        react=filedialog.askdirectory(parent=self,title='Raiz React Native (src + node_modules)')
        if not react:return
        write=messagebox.askyesno('Sincronização','Escrever .rs em AutoReact? Não = apenas preview.',parent=self)
        common=write and messagebox.askyesno('CommonSteps','Gerar também CommonSteps.groovy? Pode substituir o ficheiro (o script faz backup).',parent=self)
        ui=None
        if self.hierarchy and messagebox.askyesno('Hierarquia','Validar contra a última captura XML? O relatório pode conter dados do ecrã.',parent=self):
            ui=root/'Reports/NativeStudio/hierarchy.xml'; p.atomic(ui,etree.tostring(self.hierarchy.root,encoding='utf-8'))
        self.start_process(p.sync_command(script,react,root,write,common,ui),cwd=root)
    def run_context(self,event):
        item=self.tree.identify_row(event.y)
        if not item:return
        self.tree.selection_set(item); self.tree.focus(item)
        path=self.paths.get(item)
        if not path or not path.is_file() or path.suffix not in ('.tc','.ts','.groovy','.feature'):return
        menu=tk.Menu(self,tearoff=False); menu.add_command(label='Run',command=lambda:self.guard(self.run_native)); menu.add_command(label='Debug',command=lambda:self.guard(lambda:self.run_native(True))); menu.add_command(label='Run com fontes explícitas…',command=lambda:self.guard(lambda:self.run_native(select_sources=True))); menu.tk_popup(event.x_root,event.y_root)
    def run_native(self,debug=False,select_sources=False):
        from execution import artifact
        root=self.require_project()
        if self.busy: raise StudioError('Espera pela operação Android atual.')
        if self.proc and self.proc.poll() is None: raise StudioError('Já existe uma execução.')
        self.save()
        selected=self.paths.get(self.tree.focus())
        path=selected if selected and selected.is_file() and selected.suffix in ('.tc','.ts','.feature','.groovy') else self.file
        kind,path=artifact(root,path)
        serial=self.serial.get().strip()
        cmd=[sys.executable,str(Path(__file__).with_name('runner.py')),'--project',str(root),'--target',str(path)]
        if serial: cmd+=['--serial',serial]
        if select_sources:
            sources=filedialog.askopenfilenames(parent=self,initialdir=root/'Include'/'scripts'/'groovy',title='Seleciona todos os steps, hooks e dependências necessários',filetypes=[('Groovy','*.groovy')])
            if not sources:return
            for source in sources: cmd+=['--source',str(source)]
        if debug:
            port=simpledialog.askinteger('Debug JVM','Porta local JDWP:',initialvalue=5005,minvalue=1024,maxvalue=65535,parent=self)
            if not port:return
            cmd+=['--debug','--port',str(port)]
        self.log(f'\n[Native MVP 0.3.1 · {kind} · {path.relative_to(root)}]\n')
        self.start_process(cmd,cwd=root)
    def run_external(self):
        root=self.require_project();
        if not self.ask_save():return
        s=simpledialog.askstring('Executar comando','Comando local (sem shell). Ex.: groovyc -cp ... ficheiro.groovy ou comando KRE:',parent=self)
        if s:self.start_process(shlex.split(s),cwd=root)
    def start_process(self,args,cwd=None,debug=False):
        active=self.debugproc if debug else self.proc
        if active and active.poll() is None:raise StudioError('Já existe um processo deste tipo em curso.')
        if not args:raise StudioError('Comando vazio.')
        self.log('\n[Iniciar processo: '+Path(args[0]).name+']\n'); proc=subprocess.Popen(args,cwd=cwd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,bufsize=0,start_new_session=True)
        if debug:self.debugproc=proc; self.input_target.set('JDB')
        else:self.proc=proc; self.input_target.set('Processo')
        def reader():
            import codecs
            decoder=codecs.getincrementaldecoder('utf-8')('replace')
            while True:
                data=proc.stdout.read(4096)
                if not data:break
                self.events.put(('log',decoder.decode(data)))
            self.events.put(('log',decoder.decode(b'',final=True))); self.events.put(('exit',proc,proc.wait()))
        threading.Thread(target=reader,daemon=True).start()
    def attach_jdb(self):
        port=simpledialog.askinteger('JDB','Porta JDWP de uma JVM local já iniciada com debug (não é porta ADB):',initialvalue=5005,minvalue=1,maxvalue=65535,parent=self)
        if port:self.start_process(['jdb','-attach',f'127.0.0.1:{port}'],cwd=self.rootdir,debug=True); self.log('JDB: usa stop at pacote.Classe:linha, cont, next, step, locals, where.\n')
    def send_breakpoints(self):
        if not self.debugproc:raise StudioError('Liga JDB primeiro.')
        for (_,line),cls in self.breakpoints.items():self.jdb(f'stop at {cls}:{line}')
    def jdb(self,cmd):
        if not self.debugproc:raise StudioError('Liga primeiro o JDB a uma JVM com JDWP.')
        self.send(cmd,self.debugproc)
    def breakpoint(self,line=None):
        if not self.file or self.file.suffix!='.groovy':raise StudioError('Abre um ficheiro Groovy.')
        line=line or int(self.editor.index('insert').split('.')[0]); key=(str(self.file),line)
        if key in self.breakpoints:
            cls=self.breakpoints.pop(key); cmd=f'clear {cls}:{line}'
        else:
            txt=self.editor.get('1.0','end-1c'); pm=re.search(r'^\s*package\s+([\w.]+)',txt,re.M); cm=re.search(r'\bclass\s+(\w+)',txt); default=((pm[1]+'.') if pm else '')+(cm[1] if cm else self.file.stem); cls=simpledialog.askstring('Breakpoint JVM','Classe compilada (nome qualificado):',initialvalue=default,parent=self)
            if not cls:return
            if not re.fullmatch(r'[\w.$]+',cls):raise StudioError('Nome de classe inválido.')
            self.breakpoints[key]=cls; cmd=f'stop at {cls}:{line}'
        self.draw_lines(); self.log('[Breakpoint local] '+cmd+'\n');
        if self.debugproc:self.jdb(cmd)
        else:self.log('Ainda não ativo na JVM. Liga JDB e envia o comando acima.\n')
    def send(self,s,proc=None):
        proc=proc or (self.debugproc if self.input_target.get()=='JDB' else self.proc)
        if not proc or proc.poll() is not None:raise StudioError('Não há processo ativo.')
        proc.stdin.write((s+'\n').encode()); proc.stdin.flush()
    def send_command(self):
        s=self.command.get();
        if s:self.send(s); self.command.set('')
    def stop_process(self):
        for proc in (self.debugproc,self.proc):
            if proc and proc.poll() is None:
                try: os.killpg(proc.pid,signal.SIGTERM)
                except ProcessLookupError: pass
    def close(self):
        if not self.guard(self.ask_save):return
        self.closing=True; self.stop_process(); self.destroy()

if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('project',nargs='?'); ap.add_argument('--new',type=Path); ap.add_argument('--template',type=Path); ap.add_argument('--clone',action='store_true'); ap.add_argument('--validate',action='store_true'); args=ap.parse_args()
    if args.new:
        root=p.new_project(args.new,args.template,args.clone); print(root)
    elif args.validate:
        if not args.project:ap.error('--validate requer um projeto')
        issues=p.validate(Path(args.project)); print('\n'.join(issues) if issues else 'Estrutura válida (sem compilação)'); raise SystemExit(bool(issues))
    else:Studio(args.project).mainloop()
