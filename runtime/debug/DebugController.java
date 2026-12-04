import com.sun.jdi.*;
import com.sun.jdi.connect.*;
import com.sun.jdi.event.*;
import com.sun.jdi.request.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.*;

/** Structured JDWP/JDI debugger. Never evaluates user expressions or invokes debuggee methods. */
public class DebugController {
    record BP(String cls, int line, boolean bySource) {}
    private final VirtualMachine vm;
    private final EventRequestManager requests;
    private final Set<BP> breaks = new LinkedHashSet<>(), bound = new HashSet<>(), hit = new HashSet<>();
    private final BlockingQueue<String> commands = new LinkedBlockingQueue<>();
    private EventSet pausedSet;
    private ThreadReference pausedThread;
    private boolean started, alive = true;
    private static String enc(String x) { return Base64.getEncoder().encodeToString(x.getBytes(StandardCharsets.UTF_8)); }
    private static void emit(String event, String... fields) {
        StringBuilder s = new StringBuilder("@DEBUG\t" + event);
        for (String f : fields) s.append('\t').append(enc(f == null ? "" : f));
        System.out.println(s); System.out.flush();
    }
    private DebugController(int port) throws Exception {
        AttachingConnector c = Bootstrap.virtualMachineManager().attachingConnectors().stream()
            .filter(x -> x.name().equals("com.sun.jdi.SocketAttach")).findFirst().orElseThrow();
        var a = c.defaultArguments(); a.get("hostname").setValue("127.0.0.1");
        a.get("port").setValue(Integer.toString(port)); a.get("timeout").setValue("10000");
        vm = c.attach(a); requests = vm.eventRequestManager();
        ClassPrepareRequest prep = requests.createClassPrepareRequest();
        for (String p : new String[]{"java.*","javax.*","jdk.*","sun.*","com.sun.*","groovy.*","org.codehaus.groovy.*","org.apache.groovy.*","io.cucumber.*","com.kms.katalon.*","nativebridge.*"}) prep.addClassExclusionFilter(p);
        prep.setSuspendPolicy(EventRequest.SUSPEND_ALL); prep.enable();
    }
    private static boolean matches(BP bp, ReferenceType type) {
        if (!bp.bySource()) return type.name().equals(bp.cls()) || type.name().startsWith(bp.cls()+"$");
        if (!type.isPrepared()) return false;
        String key=bp.cls(), name=type.name(); int slash=key.lastIndexOf('/');
        String pkg=slash<0?"":key.substring(0,slash).replace('/','.');
        int dot=name.lastIndexOf('.'); if (!pkg.equals(dot<0?"":name.substring(0,dot))) return false;
        try {
            for(String path:type.sourcePaths(null)) {String normalized=path.replace('\\','/');if(normalized.equals(key)||normalized.endsWith("/"+key))return true;}
            // Some compilers expose only SourceFile, without a package-qualified path.
            for(String file:type.sourceNames(null)){String normalized=file.replace('\\','/');if(normalized.substring(normalized.lastIndexOf('/')+1).equals(key.substring(slash+1)))return true;}
            return false;
        } catch(AbsentInformationException ex) { return false; }
    }
    private void install(BP bp, ReferenceType type) {
        if (!matches(bp,type) || !type.isPrepared()) return;
        try {
            Set<Method> methods = new HashSet<>();
            for (Location loc : type.locationsOfLine(bp.line())) {
                if (!methods.add(loc.method())) continue;
                if (requests.breakpointRequests().stream().anyMatch(r -> r.location().equals(loc) && bp.equals(r.getProperty("bp")))) continue;
                BreakpointRequest r = requests.createBreakpointRequest(loc); r.putProperty("bp",bp);
                r.setSuspendPolicy(EventRequest.SUSPEND_ALL); r.enable();
                bound.add(bp); emit("BOUND",bp.cls(),Integer.toString(bp.line()),type.name());
            }
        } catch (AbsentInformationException ex) { emit("INFO","Sem informação de linhas: "+type.name()); }
    }
    private void add(BP bp) {
        breaks.add(bp); for (ReferenceType t : vm.allClasses()) if(matches(bp,t)) install(bp,t);
        emit("REGISTERED",bp.cls(),Integer.toString(bp.line()));
    }
    private void remove(BP bp) {
        breaks.remove(bp); bound.remove(bp); hit.remove(bp); for (BreakpointRequest r : new ArrayList<>(requests.breakpointRequests())) if(bp.equals(r.getProperty("bp"))) requests.deleteEventRequest(r);
        emit("REMOVED",bp.cls(),Integer.toString(bp.line()));
    }
    private void clearSteps() { requests.deleteEventRequests(new ArrayList<>(requests.stepRequests())); }
    private static String source(Location loc) { try{return loc.sourcePath();}catch(AbsentInformationException e){return "";} }
    private static String value(Value v) {
        if(v==null)return "null";
        if(v instanceof StringReference s){String x=s.value();return '"'+(x.length()>300?x.substring(0,300)+"…":x)+'"';}
        if(v instanceof ArrayReference a)return a.referenceType().name()+"["+a.length()+"]";
        if(v instanceof ObjectReference o)return o.referenceType().name()+" @"+o.uniqueID();
        return v.toString();
    }
    private void locals() throws Exception {
        if(pausedThread==null)throw new IllegalStateException("Execução não está pausada");
        StackFrame f=pausedThread.frame(0); StringBuilder b=new StringBuilder();
        try { for(LocalVariable v:f.visibleVariables()) b.append(v.name()).append(" = ").append(value(f.getValue(v))).append('\n'); }
        catch(AbsentInformationException e){b.append("Sem informação de variáveis locais.\n");}
        ObjectReference obj=f.thisObject(); if(obj!=null){for(Field field:obj.referenceType().allFields()) {
            if(!field.isStatic()&&!field.isSynthetic()&&!field.name().startsWith("$")) b.append("this.").append(field.name()).append(" = ").append(value(obj.getValue(field))).append('\n');
        }}
        emit("LOCALS",b.toString());
    }
    private void stack() throws Exception {
        if(pausedThread==null)throw new IllegalStateException("Execução não está pausada");
        StringBuilder b=new StringBuilder(); for(StackFrame f:pausedThread.frames()) {Location l=f.location(); b.append(l.declaringType().name()).append('.').append(l.method().name()).append(" (").append(source(l)).append(':').append(l.lineNumber()).append(")\n");}
        emit("STACK",b.toString());
    }
    private void resume(String command) {
        if(!started){if(!command.equals("cont"))throw new IllegalStateException("Inicia a execução primeiro"); started=true; if(pausedSet!=null){pausedSet.resume();pausedSet=null;}else vm.resume(); emit("RUNNING");return;}
        if(pausedThread==null||pausedSet==null)throw new IllegalStateException("Execução não está pausada");
        clearSteps();
        if(!command.equals("cont")){
            int depth=command.equals("step")?StepRequest.STEP_INTO:command.equals("out")?StepRequest.STEP_OUT:StepRequest.STEP_OVER;
            StepRequest step=requests.createStepRequest(pausedThread,StepRequest.STEP_LINE,depth);
            for(String p:new String[]{"java.*","javax.*","jdk.*","sun.*","com.sun.*","groovy.*","org.codehaus.groovy.*","org.apache.groovy.*","io.cucumber.*","com.kms.katalon.*","nativebridge.*","org.apiguardian.*","org.seleniumhq.*","org.openqa.selenium.*"})step.addClassExclusionFilter(p);
            step.setSuspendPolicy(EventRequest.SUSPEND_ALL);step.enable();
        }
        EventSet event=pausedSet;pausedSet=null;pausedThread=null;emit("RUNNING");event.resume();
    }
    private void pause(EventSet set, LocatableEvent event, String reason) throws Exception {
        clearSteps(); pausedSet=set;pausedThread=event.thread();Location loc=event.location();
        emit("PAUSED",reason,loc.declaringType().name(),source(loc),Integer.toString(loc.lineNumber()),loc.method().name());
        try{locals();}catch(Exception e){emit("INFO","Variáveis: "+e);}
        try{stack();}catch(Exception e){emit("INFO","Stack: "+e);}
    }
    private void events(EventSet set) throws Exception {
        LocatableEvent stop=null;String reason="step";boolean initial=false;
        for(Event event:set){
            if(event instanceof VMDeathEvent || event instanceof VMDisconnectEvent){alive=false;for(BP bp:breaks)if(!bound.contains(bp))emit("UNBOUND",bp.cls(),Integer.toString(bp.line()));else if(!hit.contains(bp))emit("UNHIT",bp.cls(),Integer.toString(bp.line()));emit("ENDED");return;}
            if(event instanceof VMStartEvent){initial=true;}
            if(event instanceof ClassPrepareEvent e){for(BP bp:breaks)install(bp,e.referenceType());}
            if(event instanceof BreakpointEvent e){stop=e;reason="breakpoint";Object bp=e.request().getProperty("bp");if(bp instanceof BP b)hit.add(b); }
            if(event instanceof StepEvent e && stop==null){String path=source(e.location());if(path.endsWith(".groovy")||path.endsWith(".java")){stop=e;}}
        }
        if(stop!=null){pause(set,stop,reason);return;}
        if(initial&&!started){pausedSet=set;return;}
        set.resume();
    }
    private void command(String cmd) throws Exception {
        String[] parts=cmd.strip().split("\\s+");
        switch(parts[0]){
            case "break","clear","break-source","clear-source" -> {
                if(parts.length!=3)throw new IllegalArgumentException("break/clear alvo linha");
                boolean bySource=parts[0].endsWith("-source");
                String target=bySource?new String(Base64.getDecoder().decode(parts[1]),StandardCharsets.UTF_8):parts[1];
                int line=Integer.parseInt(parts[2]);if(line<1||target.isBlank())throw new IllegalArgumentException("Breakpoint inválido");
                BP bp=new BP(target,line,bySource);if(parts[0].startsWith("break"))add(bp);else remove(bp);
            }
            case "arm" -> {
                if(parts.length!=2||started||breaks.isEmpty()||breaks.size()!=Integer.parseInt(parts[1])) {
                    emit("ARM_FAILED","Breakpoints não registados conforme esperado: "+breaks.size());break;
                }
                emit("ARMED",Integer.toString(breaks.size()));resume("cont");
            }
            case "cont","step","next","out" -> resume(parts[0]);
            case "locals" -> locals(); case "where" -> stack();
            case "quit" -> {alive=false;vm.exit(130);}
            default -> throw new IllegalArgumentException("Comando desconhecido: "+parts[0]);
        }
    }
    private void run() throws Exception {
        Thread reader=new Thread(()->{try(BufferedReader br=new BufferedReader(new InputStreamReader(System.in,StandardCharsets.UTF_8))){String s;while((s=br.readLine())!=null)commands.put(s);}catch(Exception e){}finally{commands.offer("quit");}});reader.setDaemon(true);reader.start();
        // Drain the VMStart event before READY; avoids resuming a suspended VM twice.
        EventSet initial=vm.eventQueue().remove(200);if(initial!=null)events(initial);
        emit("READY");
        while(alive){
            String s=commands.poll(30,TimeUnit.MILLISECONDS);
            if(s!=null){try{command(s);}catch(VMDisconnectedException e){throw e;}catch(Exception e){emit("ERROR",e.toString());}}
            if(!alive)break;
            EventSet set=vm.eventQueue().remove(30);if(set!=null)events(set);
        }
    }
    public static void main(String[] args) {
        DebugController d=null;
        try {d=new DebugController(Integer.parseInt(args[0]));d.run();}
        catch(VMDisconnectedException e){emit("ENDED");}
        catch(Exception e){emit("ERROR",e.toString());System.exit(1);}
        finally {if(d!=null)try{d.vm.dispose();}catch(Exception ignored){}}
    }
}
