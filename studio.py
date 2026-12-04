#!/usr/bin/env python3
import argparse, json, queue, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
from PIL import Image, ImageTk
from core import (Device, StudioError, adb_devices, parse_feature, xpath_literal, ACTIONS,
                  LOCATOR_ACTIONS, validate_action, export_project, generate)

HERE=Path(__file__).resolve().parent

class Studio(tk.Tk):
    def __init__(self, adb='adb'):
        super().__init__(); self.title('Android BDD Studio · Gherkin → Katalon'); self.geometry('1370x850'); self.minsize(1000,650)
        self.adb=adb; self.device=None; self.busy=False; self.results=queue.Queue(); self.tree=None; self.image=None; self.photo=None; self.transform=(0,0,1); self.steps=[]; self.mapping={}; self.current=None; self.hit_nodes=[]; self.hit_index=0; self.hover_point=None
        self.serial=tk.StringVar(); self.status=tk.StringVar(value='Liga o Android por USB e autoriza a depuração.'); self.auto=tk.BooleanVar(value=True); self.control=tk.BooleanVar(value=False); self.kind=tk.StringVar(value='tap'); self.xpath=tk.StringVar(); self.value=tk.StringVar(); self.timeout=tk.StringVar(value='10'); self.appid=tk.StringVar(value='com.simpdabelle.smartpantry'); self.cls=tk.StringVar(value='US3Generated'); self.pkg=tk.StringVar(value='repo'); self.fname=tk.StringVar(value='US3Generated'); self.hover=tk.StringVar(value='Passa o rato sobre o ecrã para inspecionar.'); self.selected=tk.StringVar(value='Nenhum elemento selecionado.')
        self.build(); self.after(80,self.poll); self.after(1800,self.auto_tick)
        self.editor.insert('1.0',(HERE/'US3.feature').read_text(encoding='utf-8')); self.load_steps(); self.after(200,self.scan)
    def button(self,parent,text,command,**kw): return ttk.Button(parent,text=text,command=command,**kw)
    def build(self):
        top=ttk.Frame(self,padding=7); top.pack(fill='x')
        ttk.Label(top,text='Android BDD Studio',font=('TkDefaultFont',15,'bold')).pack(side='left',padx=(0,15))
        self.devices=ttk.Combobox(top,textvariable=self.serial,state='readonly',width=22); self.devices.pack(side='left'); self.button(top,'Dispositivos',self.scan).pack(side='left',padx=3); self.button(top,'Ligar',self.connect).pack(side='left'); self.button(top,'Atualizar ecrã',self.refresh).pack(side='left',padx=5); ttk.Checkbutton(top,text='Auto',variable=self.auto).pack(side='left'); ttk.Label(top,textvariable=self.status,wraplength=430).pack(side='left',padx=10)
        panes=ttk.Panedwindow(self,orient='horizontal'); panes.pack(fill='both',expand=True,padx=8,pady=4)
        left=ttk.Frame(panes,padding=5); middle=ttk.Frame(panes,padding=5); right=ttk.Frame(panes,padding=5); panes.add(left,weight=3); panes.add(middle,weight=3); panes.add(right,weight=4)
        ttk.Label(left,text='1  ·  Gherkin',font=('TkDefaultFont',12,'bold')).pack(anchor='w'); bar=ttk.Frame(left); bar.pack(fill='x'); self.button(bar,'Abrir .feature',self.open_feature).pack(side='left'); self.button(bar,'Ler passos',self.load_steps).pack(side='left',padx=4)
        self.editor=tk.Text(left,height=12,wrap='none',undo=True,font=('TkFixedFont',10)); self.editor.pack(fill='both',expand=True,pady=5)
        ttk.Label(left,text='Passos · seleciona onde gravar ações').pack(anchor='w'); self.step_list=ttk.Treeview(left,columns=('step','count'),show='headings',selectmode='browse',height=12); self.step_list.heading('step',text='Passo / cenário'); self.step_list.heading('count',text='Ações'); self.step_list.column('step',width=265); self.step_list.column('count',width=50,stretch=False); self.step_list.pack(fill='both',expand=True); self.step_list.bind('<<TreeviewSelect>>',self.select_step)
        ttk.Label(middle,text='2  ·  Ecrã Android',font=('TkDefaultFont',12,'bold')).pack(anchor='w'); ttk.Checkbutton(middle,text='Controlar por clique (desligado = inspecionar)',variable=self.control).pack(anchor='w'); self.canvas=tk.Canvas(middle,bg='#20242b',highlightthickness=0,width=330,height=530); self.canvas.pack(fill='both',expand=True,pady=4); self.canvas.bind('<Configure>',lambda e:self.draw()); self.canvas.bind('<Motion>',self.on_hover); self.canvas.bind('<Leave>',lambda e:self.canvas.delete('hover')); self.canvas.bind('<Button-1>',self.on_click); self.canvas.bind('<Button-3>',self.next_hit)
        ttk.Label(middle,textvariable=self.hover,wraplength=330,justify='left').pack(fill='x'); nav=ttk.Frame(middle); nav.pack(fill='x'); self.button(nav,'Voltar',lambda:self.navigate('back')).pack(side='left'); self.button(nav,'Descer',lambda:self.navigate('scroll down')).pack(side='left',padx=3); self.button(nav,'Subir',lambda:self.navigate('scroll up')).pack(side='left'); self.button(nav,'Elemento pai',self.next_hit).pack(side='left',padx=3)
        ttk.Label(right,text='3  ·  Inspecionar e gravar',font=('TkDefaultFont',12,'bold')).pack(anchor='w'); ttk.Label(right,textvariable=self.selected,wraplength=400,justify='left').pack(fill='x',pady=4)
        form=ttk.Frame(right); form.pack(fill='x'); form.columnconfigure(1,weight=1)
        for row,(label,var) in enumerate([('Ação',self.kind),('XPath',self.xpath),('Valor / texto',self.value),('Timeout (s)',self.timeout)]):
            ttk.Label(form,text=label).grid(row=row,column=0,sticky='w',pady=3)
            if row==0: ttk.Combobox(form,textvariable=var,values=ACTIONS,state='readonly').grid(row=row,column=1,sticky='ew',padx=4)
            else: ttk.Entry(form,textvariable=var).grid(row=row,column=1,sticky='ew',padx=4)
        quick=ttk.Frame(right); quick.pack(fill='x'); self.button(quick,'XPath por texto',self.text_xpath).pack(side='left'); self.button(quick,'Copiar XPath',lambda:self.copy(self.xpath.get())).pack(side='left',padx=3); self.button(quick,'Copiar ID',lambda:self.copy(getattr(self,'selected_id',''))).pack(side='left')
        bar=ttk.Frame(right); bar.pack(fill='x',pady=4); self.button(bar,'Adicionar',self.add_action).pack(side='left'); self.button(bar,'Executar ação',self.test_action).pack(side='left',padx=3); self.button(bar,'Gravar + executar',lambda:self.add_action(True)).pack(side='left')
        self.step_label=ttk.Label(right,text='Seleciona um passo',wraplength=400); self.step_label.pack(fill='x',pady=4); self.action_list=tk.Listbox(right,height=8,font=('TkFixedFont',9)); self.action_list.pack(fill='both',expand=True); self.action_list.bind('<<ListboxSelect>>',self.edit_action)
        edits=ttk.Frame(right); edits.pack(fill='x'); self.button(edits,'Remover',self.remove_action).pack(side='left'); self.button(edits,'↑',lambda:self.move(-1)).pack(side='left'); self.button(edits,'↓',lambda:self.move(1)).pack(side='left'); self.button(edits,'Substituir',self.replace_action).pack(side='left'); self.button(edits,'Testar passo',self.test_step).pack(side='left',padx=3)
        self.button(right,'Testar cenário selecionado (ADB)',self.test_scenario).pack(fill='x',pady=4)
        export=ttk.LabelFrame(right,text='4  ·  Guardar / exportar',padding=5); export.pack(fill='x',pady=5); export.columnconfigure(1,weight=1)
        for i,(label,var) in enumerate([('App ID',self.appid),('Classe',self.cls),('Package',self.pkg),('Feature',self.fname)]): ttk.Label(export,text=label).grid(row=i,column=0,sticky='w'); ttk.Entry(export,textvariable=var).grid(row=i,column=1,sticky='ew',pady=1)
        bar=ttk.Frame(export); bar.grid(row=4,column=0,columnspan=2,sticky='ew',pady=4); self.button(bar,'Guardar projeto',self.save).pack(side='left'); self.button(bar,'Abrir projeto',self.open_project).pack(side='left',padx=3); self.button(bar,'Exportar Katalon',self.export).pack(side='left')
        self.log=tk.Text(right,height=4,state='disabled',wrap='word',font=('TkFixedFont',9)); self.log.pack(fill='both',expand=False)
    def error(self,e): self.status.set(str(e)); self.write_log('ERRO: '+str(e)); messagebox.showerror('Android BDD Studio',str(e),parent=self)
    def write_log(self,msg): self.log.configure(state='normal'); self.log.insert('end',msg+'\n'); self.log.see('end'); self.log.configure(state='disabled')
    def job(self,func,done=None,quiet=False):
        if self.busy:
            if not quiet: self.status.set('Já há uma operação ADB em curso; tenta novamente quando terminar.')
            return False
        self.busy=True
        def run():
            try: self.results.put((True,func(),done,quiet))
            except Exception as e: self.results.put((False,e,done,quiet))
        threading.Thread(target=run,daemon=True).start(); return True
    def poll(self):
        try:
            while True:
                ok,data,done,quiet=self.results.get_nowait(); self.busy=False
                if ok:
                    if done: done(data)
                elif quiet: self.status.set(str(data))
                else: self.error(data)
        except queue.Empty: pass
        finally: self.after(80,self.poll)
    def scan(self):
        def done(devs):
            self.devices['values']=devs
            if len(devs)==1: self.serial.set(devs[0]); self.connect()
            elif devs: self.status.set('Escolhe um dispositivo e clica Ligar.')
            else: self.status.set('Sem dispositivos ADB autorizados.')
        self.job(lambda:adb_devices(self.adb),done)
    def connect(self):
        if self.busy: return
        if not self.serial.get(): return self.error('Escolhe um dispositivo autorizado.')
        self.device=Device(self.adb,self.serial.get()); self.tree=None; self.image=None; self.draw(); self.refresh()
    def refresh(self,quiet=False):
        if not self.device:
            if not quiet: self.status.set('Liga um dispositivo primeiro.')
            return
        device=self.device
        def done(data):
            self.image,self.tree=data; self.hover_point=None; self.hit_nodes=[]; self.draw(); self.status.set(f'Ecrã atualizado · {len(self.tree.nodes)} elementos')
        self.job(device.snapshot,done,quiet)
    def auto_tick(self):
        if self.auto.get() and self.device and not self.busy: self.refresh(True)
        self.after(1800,self.auto_tick)
    def draw(self):
        self.canvas.delete('all')
        if self.image is None: return
        w,h=self.image.size; cw,ch=max(1,self.canvas.winfo_width()),max(1,self.canvas.winfo_height()); s=min(cw/w,ch/h); sw,sh=max(1,round(w*s)),max(1,round(h*s)); x,y=(cw-sw)/2,(ch-sh)/2; self.transform=(x,y,s); self.photo=ImageTk.PhotoImage(self.image.resize((sw,sh),Image.Resampling.LANCZOS)); self.canvas.create_image(x,y,image=self.photo,anchor='nw')
    def coords(self,e):
        if self.image is None: return None
        x,y,s=self.transform; p=(int((e.x-x)/s),int((e.y-y)/s)); w,h=self.image.size
        return p if 0<=p[0]<w and 0<=p[1]<h else None
    def on_hover(self,e):
        p=self.coords(e)
        if p is None or self.tree is None: return
        self.hit_nodes=self.tree.hits(*p); self.hit_index=0; self.hover_point=p; self.show_hit(False)
    def show_hit(self,select):
        self.canvas.delete('hover')
        if not self.hit_nodes: self.hover.set('Nenhum elemento acessível nesta posição.'); return
        n=self.hit_nodes[self.hit_index]; a=n.attrs; x,y,s=self.transform; x1,y1,x2,y2=n.bounds; self.canvas.create_rectangle(x+x1*s,y+y1*s,x+x2*s,y+y2*s,outline='#54e6a1',width=2,tags='hover')
        label=f"ID: {a.get('resource-id') or '—'}\nTexto: {a.get('text') or '—'} | Desc: {a.get('content-desc') or '—'}\n{a.get('class','')} · {self.hit_index+1}/{len(self.hit_nodes)}"
        self.hover.set(label)
        if select:
            xp,quality=self.tree.locator(n); self.selected_id=a.get('resource-id',''); self.xpath.set(xp); self.selected.set(label+'\nLocator: '+quality)
    def next_hit(self,e=None):
        if self.hit_nodes: self.hit_index=(self.hit_index+1)%len(self.hit_nodes); self.show_hit(True)
    def on_click(self,e):
        p=self.coords(e)
        if p is None or not self.tree: return
        self.hit_nodes=self.tree.hits(*p); self.hit_index=0; self.show_hit(True)
        if self.control.get() and self.device:
            dev=self.device; self.job(lambda:dev.tap(*p),lambda _:self.after(300,self.refresh))
    def navigate(self,k):
        if not self.device: return self.error('Liga o Android primeiro.')
        dev=self.device; self.job(lambda:dev.execute({'kind':k}),lambda _:self.after(250,self.refresh))
    def copy(self,s): self.clipboard_clear(); self.clipboard_append(s); self.status.set('Copiado.')
    def text_xpath(self): self.xpath.set('//*[@text='+xpath_literal(self.value.get())+']'); self.kind.set('verify visible')
    def source(self): return self.editor.get('1.0','end-1c')
    def open_feature(self):
        p=filedialog.askopenfilename(filetypes=[('Gherkin','*.feature'),('Todos','*')]);
        if p:
            try:
                src=Path(p).read_text(encoding='utf-8-sig'); parse_feature(src); self.editor.delete('1.0','end'); self.editor.insert('1.0',src); self.fname.set(Path(p).stem); self.load_steps()
            except Exception as e: self.error(e)
    def load_steps(self):
        try: self.steps=parse_feature(self.source()); self.current=None; self.render_steps(); self.render_actions(); self.status.set(f'{len(self.steps)} passos lidos.')
        except Exception as e: self.error(e)
    def render_steps(self):
        selection=self.step_list.selection(); self.step_list.delete(*self.step_list.get_children()); prev=None
        for i,s in enumerate(self.steps):
            if s.scenario!=prev:
                self.step_list.insert('','end',iid='header'+str(i),values=(s.scenario,'')); prev=s.scenario
            self.step_list.insert('','end',iid=str(i),values=(f'{s.keyword} {s.text}',len(self.mapping.get(s.text,[]))))
        if selection and self.step_list.exists(selection[0]): self.step_list.selection_set(selection[0])
    def select_step(self,e=None):
        sel=self.step_list.selection()
        if sel and sel[0].isdigit(): self.current=int(sel[0]); self.render_actions()
        else: self.current=None; self.render_actions()
    def actions(self): return self.mapping.setdefault(self.steps[self.current].text,[]) if self.current is not None else []
    def render_actions(self):
        self.action_list.delete(0,'end'); self.step_label.config(text=self.steps[self.current].text if self.current is not None else 'Seleciona um passo')
        for i,a in enumerate(self.actions(),1): self.action_list.insert('end',f"{i:02} {a['kind']} {a.get('xpath','')} {a.get('value','')}")
    def action(self):
        k=self.kind.get(); v=self.value.get()
        if k=='launch' and not v: v=self.appid.get()
        try: t=int(self.timeout.get())
        except ValueError: raise StudioError('Timeout deve ser um inteiro.')
        a={'kind':k,'xpath':self.xpath.get().strip() if k in LOCATOR_ACTIONS else '', 'value':v if k in ('set text','launch','wait') else '', 'timeout':t}; validate_action(a); return a
    def add_action(self,execute=False):
        try:
            if self.current is None: raise StudioError('Seleciona um passo Gherkin.')
            if execute and (not self.device or self.busy): raise StudioError('Liga um dispositivo e termina a operação em curso.')
            a=self.action(); self.actions().append(a); self.render_actions(); self.render_steps()
            if execute: self.run_actions([a])
        except Exception as e: self.error(e)
    def edit_action(self,e=None):
        sel=self.action_list.curselection()
        if sel:
            a=self.actions()[sel[0]]; self.kind.set(a['kind']); self.xpath.set(a.get('xpath','')); self.value.set(a.get('value','')); self.timeout.set(str(a.get('timeout',10)))
    def remove_action(self):
        sel=self.action_list.curselection()
        if sel: self.actions().pop(sel[0]); self.render_actions(); self.render_steps()
    def replace_action(self):
        sel=self.action_list.curselection()
        if sel:
            try: self.actions()[sel[0]]=self.action(); self.render_actions()
            except Exception as e: self.error(e)
    def move(self,d):
        sel=self.action_list.curselection(); a=self.actions()
        if sel and 0<=sel[0]+d<len(a):
            i=sel[0]; a[i],a[i+d]=a[i+d],a[i]; self.render_actions(); self.action_list.selection_set(i+d)
    def test_action(self):
        try: self.run_actions([self.action()])
        except Exception as e: self.error(e)
    def test_step(self): self.run_actions(list(self.actions()))
    def test_scenario(self):
        if self.current is None: return self.error('Seleciona um passo do cenário.')
        try:
            steps=parse_feature(self.source()); scenario=self.steps[self.current].scenario
            wanted=[s for s in steps if s.scenario==scenario or s.scenario.startswith(('Background:','Contexto:','Fundo:'))]
            if not wanted: raise StudioError('Lê os passos novamente.')
            missing=[s.text for s in wanted if not self.mapping.get(s.text)]
            if missing: raise StudioError('Passos por configurar: '+', '.join(missing))
            self.run_actions([a for s in wanted for a in self.mapping[s.text]])
        except Exception as e: self.error(e)
    def run_actions(self,actions):
        if not actions: return self.error('Não há ações.')
        if not self.device: return self.error('Liga o Android primeiro.')
        dev=self.device
        def task():
            for i,a in enumerate(actions,1):
                try: dev.execute(a)
                except Exception as e: raise StudioError(f'Ação {i}/{len(actions)} ({a["kind"]}): {e}') from e
            return len(actions)
        def done(n): self.write_log(f'ADB: {n} ações concluídas.'); self.status.set('Execução ADB concluída.'); self.refresh(True)
        if self.job(task,done): self.status.set('A executar ações no Android…')
    def save(self):
        p=filedialog.asksaveasfilename(defaultextension='.json',filetypes=[('Projeto BDD','*.json')]);
        if p:
            try: Path(p).write_text(json.dumps({'feature':self.source(),'mapping':self.mapping,'appid':self.appid.get(),'class':self.cls.get(),'package':self.pkg.get(),'name':self.fname.get()},ensure_ascii=False,indent=2),encoding='utf-8'); self.status.set('Projeto guardado localmente.')
            except Exception as e: self.error(e)
    def open_project(self):
        p=filedialog.askopenfilename(filetypes=[('Projeto BDD','*.json')]);
        if p:
            try:
                data=json.loads(Path(p).read_text(encoding='utf-8')); parse_feature(data['feature']); mappings=data['mapping'];
                for actions in mappings.values():
                    for a in actions: validate_action(a)
                self.mapping=mappings; self.editor.delete('1.0','end'); self.editor.insert('1.0',data['feature']); self.appid.set(data.get('appid','')); self.cls.set(data.get('class','US3Generated')); self.pkg.set(data.get('package','repo')); self.fname.set(data.get('name','US3Generated')); self.load_steps()
            except Exception as e: self.error(e)
    def export(self):
        try:
            generate(self.source(),self.mapping,self.cls.get(),self.pkg.get())
            p=filedialog.askdirectory(title='Pasta de exportação (idealmente vazia)')
            if p:
                files=export_project(p,self.source(),self.mapping,self.cls.get(),self.pkg.get(),self.fname.get()); self.status.set('Exportado.'); messagebox.showinfo('Exportação','\n'.join(str(x) for x in files),parent=self)
        except Exception as e: self.error(e)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--adb',default='adb'); args=p.parse_args(); Studio(args.adb).mainloop()
