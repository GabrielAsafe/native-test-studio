"""Dockable Tk notebooks. Panels keep their original widgets and state on moves."""
import tkinter as tk
from tkinter import ttk

ZONES={'left':'Esquerda','top':'Topo','center':'Centro','bottom':'Fundo','right':'Direita'}

class DockWorkspace(ttk.Frame):
    def __init__(self,parent,menu):
        super().__init__(parent); self.menu=menu; self.panels={}; self.locations={}; self.hidden={}; self.maximized=None; self.max_sizes=None; self.drag=None
        self.horizontal=ttk.Panedwindow(self,orient='horizontal');self.horizontal.pack(fill='both',expand=True)
        self.vertical=ttk.Panedwindow(self.horizontal,orient='vertical')
        self.books={z:ttk.Notebook(self.horizontal if z in ('left','right') else self.vertical) for z in ZONES}
        self.groups=[(self.horizontal,['left','vertical','right']),(self.vertical,['top','center','bottom'])]
        for zone,book in self.books.items():
            book.bind('<ButtonPress-1>',lambda e,z=zone:self.press(e,z),add='+')
            book.bind('<ButtonRelease-1>',lambda e,z=zone:self.release(e,z),add='+')
            book.bind('<Button-3>',lambda e,z=zone:self.context(e,z))
            book.bind('<Double-1>',lambda e,z=zone:self.double(e,z),add='+')
        self.menu.add_command(label='Repor disposição',command=self.reset)
        self.menu.add_command(label='Restaurar painel maximizado',command=self.restore)
        self.menu.add_separator()
    def panel(self,key,title,zone,**kw):
        frame=ttk.Frame(self,**kw);self.panels[key]=(frame,title,zone);self.locations[key]=zone
        self.books[zone].add(frame,text=title);self.menu.add_command(label=title,command=lambda:self.show(key));self.reflow();return frame
    def reflow(self):
        active={z:bool(b.tabs()) for z,b in self.books.items()}
        if self.maximized:
            active={z:z==self.locations[self.maximized] for z in ZONES}
        for parent,order in reversed(self.groups):
            wanted=[]
            for z in order:
                if z=='vertical':
                    if any(active[k] for k in ('top','center','bottom')):wanted.append((self.vertical,4))
                elif active[z]:wanted.append((self.books[z],4 if z=='center' else 1))
            # Keep existing sashes when membership/order did not change.
            if list(parent.panes())==[str(w) for w,_ in wanted]:continue
            for child in parent.panes():parent.forget(child)
            for child,weight in wanted:parent.add(child,weight=weight)
    def key_at(self,book,event):
        try:
            # ttk themes can identify the tab's text area as 'focus', 'padding', or 'label'.
            # Notebook.index(@x,y) itself validates that the coordinates hit a tab.
            name=book.tabs()[book.index('@%d,%d'%(event.x,event.y))]
        except (tk.TclError,IndexError):return None
        return next((k for k,(w,_,_) in self.panels.items() if str(w)==name),None)
    def move(self,key,zone,index=None):
        if zone not in self.books or key not in self.panels:return
        self.restore();frame,title,_=self.panels[key];old=self.books[self.locations[key]]
        if str(frame) in old.tabs():old.forget(frame)
        self.hidden.pop(key,None);self.locations[key]=zone;book=self.books[zone]
        if index is None or index>=len(book.tabs()):book.add(frame,text=title)
        else:book.insert(index,frame,text=title)
        book.select(frame);self.reflow()
    def show(self,key):
        if self.maximized and self.maximized!=key:self.restore()
        if key in self.hidden:self.move(key,self.hidden[key])
        else:self.books[self.locations[key]].select(self.panels[key][0])
        self.reflow()
    def hide(self,key):
        self.restore();zone=self.locations[key];self.hidden[key]=zone;self.books[zone].forget(self.panels[key][0]);self.reflow()
    def maximize(self,key):
        if self.maximized==key:self.restore();return
        self.show(key);self.max_sizes=self.sizes();self.maximized=key;self.reflow()
    def restore(self):
        if self.maximized:
            self.maximized=None;self.reflow();sizes=self.max_sizes;self.max_sizes=None
            if sizes:self.after_idle(lambda:self.apply_sizes(sizes))
    def reset(self):
        self.restore()
        for k,(_,_,zone) in self.panels.items():self.move(k,zone)
        for book in self.books.values():
            if book.tabs():book.select(0)
        self.after_idle(self.default_sizes)
    def default_sizes(self):
        try:
            w=self.horizontal.winfo_width();h=self.vertical.winfo_height()
            if len(self.horizontal.panes())==3:self.horizontal.sashpos(0,int(w*.19));self.horizontal.sashpos(1,int(w*.72))
            if len(self.vertical.panes())==2:self.vertical.sashpos(0,int(h*.70))
        except tk.TclError:pass
    def sizes(self):
        sizes={}
        for name,pane,extent in [('horizontal',self.horizontal,self.horizontal.winfo_width()),('vertical',self.vertical,self.vertical.winfo_height())]:
            if extent>1:sizes[name]=[pane.sashpos(i)/extent for i in range(len(pane.panes())-1)]
        return sizes
    def apply_sizes(self,sizes):
        for name,pane,extent in [('horizontal',self.horizontal,self.horizontal.winfo_width()),('vertical',self.vertical,self.vertical.winfo_height())]:
            values=sizes.get(name,[])
            if len(values)!=len(pane.panes())-1 or extent<=1:continue
            for i,v in enumerate(values):
                if isinstance(v,(int,float)) and 0<v<1:
                    try:pane.sashpos(i,int(v*extent))
                    except tk.TclError:pass
    def layout(self):
        keys={str(w):k for k,(w,_,_) in self.panels.items()}
        return {'zones':{z:[keys[w] for w in b.tabs()] for z,b in self.books.items()},'selected':{z:keys.get(b.select()) for z,b in self.books.items()},'hidden':dict(self.hidden),'sizes':self.max_sizes if self.maximized else self.sizes()}
    def apply_layout(self,state):
        if not isinstance(state,dict):return self.reset()
        zones=state.get('zones',{});hidden=state.get('hidden',{});selected=state.get('selected',{})
        if not all(isinstance(v,dict) for v in (zones,hidden,selected)):return self.reset()
        self.restore();used=set()
        for z,keys in zones.items():
            if z not in self.books or not isinstance(keys,list):continue
            for key in keys:
                if isinstance(key,str) and key in self.panels and key not in used:self.move(key,z);used.add(key)
        for key,z in hidden.items():
            if key in self.panels and isinstance(z,str) and z in self.books and key not in used:self.move(key,z);self.hide(key);used.add(key)
        for key,(_,_,z) in self.panels.items():
            if key not in used:self.move(key,z)
        for z,key in selected.items():
            if z in self.books and isinstance(key,str) and key in self.panels and key not in self.hidden and self.locations[key]==z:self.books[z].select(self.panels[key][0])
        sizes=state.get('sizes',{})
        if isinstance(sizes,dict):self.after_idle(lambda:self.apply_sizes(sizes))
    def press(self,e,z):
        k=self.key_at(self.books[z],e);self.drag=(k,e.x_root,e.y_root) if k else None
    def release(self,e,z):
        drag=self.drag;self.drag=None
        if not drag or abs(e.x_root-drag[1])+abs(e.y_root-drag[2])<12:return
        k=drag[0];x=e.x_root-self.winfo_rootx();y=e.y_root-self.winfo_rooty();w=self.winfo_width();h=self.winfo_height()
        if not (0<=x<w and 0<=y<h):return
        for zone,book in self.books.items():
            bx=e.x_root-book.winfo_rootx();by=e.y_root-book.winfo_rooty()
            if book.winfo_ismapped() and 0<=bx<book.winfo_width() and 0<=by<36:
                try:index=book.index('@%d,%d'%(bx,by))
                except tk.TclError:index=None
                self.move(k,zone,index);return 'break'
        zone='left' if x<w*.20 else 'right' if x>w*.80 else 'top' if y<h*.20 else 'bottom' if y>h*.80 else 'center'
        self.move(k,zone);return 'break'
    def context(self,e,z):
        key=self.key_at(self.books[z],e)
        if not key:return
        m=tk.Menu(self,tearoff=False);move=tk.Menu(m,tearoff=False)
        for zone,label in ZONES.items():move.add_command(label=label,command=lambda v=zone:self.move(key,v))
        m.add_cascade(label='Ancorar em',menu=move);m.add_command(label='Maximizar / Restaurar',command=lambda:self.maximize(key));m.add_command(label='Recolher painel',command=lambda:self.hide(key))
        try:m.tk_popup(e.x_root,e.y_root)
        finally:m.grab_release()
    def double(self,e,z):
        key=self.key_at(self.books[z],e)
        if key:self.maximize(key);return 'break'
