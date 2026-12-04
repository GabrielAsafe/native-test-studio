/* Read-only analysis: compile ASTs, never execute a test or change its annotations on disk. */
import groovy.transform.TypeChecked
import org.codehaus.groovy.ast.*
import org.codehaus.groovy.ast.expr.*
import org.codehaus.groovy.ast.stmt.*
import org.codehaus.groovy.control.*
import org.codehaus.groovy.control.customizers.ASTTransformationCustomizer
import org.codehaus.groovy.control.customizers.CompilationCustomizer
import org.codehaus.groovy.classgen.GeneratorContext
import org.codehaus.groovy.transform.stc.StaticTypesMarker

class VoidUse extends ClassCodeVisitorSupport {
    SourceUnit source
    ClassNode owner
    Expression discarded
    Set seen
    protected SourceUnit getSourceUnit() { source }
    void visitExpressionStatement(ExpressionStatement statement) {
        def previous = discarded
        discarded = statement.expression
        try { super.visitExpressionStatement(statement) } finally { discarded = previous }
    }
    void checkCall(Expression call, List<MethodNode> candidates) {
        if (call.is(discarded) || call.lineNumber < 1 || !candidates || !candidates.every { it.returnType == ClassHelper.VOID_TYPE }) return
        def name = call instanceof MethodCallExpression ? call.methodAsString : call.method
        def msg = "O método ${name}() devolve void; não pode ser usado como valor, condição ou argumento."
        def key = [source.name,call.lineNumber,call.columnNumber,msg]
        if (seen.add(key)) {
            def enc = { String s -> s.getBytes('UTF-8').encodeBase64().toString() }
            println "@PROBLEM\t${enc(source.name)}\t${call.lineNumber}\t${call.columnNumber}\t${enc(msg)}"
        }
    }
    void visitMethodCallExpression(MethodCallExpression call) {
        MethodNode target = call.getNodeMetaData(StaticTypesMarker.DIRECT_METHOD_CALL_TARGET) ?: call.methodTarget
        List<MethodNode> candidates = []
        if (target) candidates = [target]
        else if (call.methodAsString) {
            def imp = call.implicitThis ? owner.module?.staticImports?.get(call.methodAsString) : null
            ClassNode type = imp ? imp.type : call.implicitThis ? owner : call.objectExpression.type
            String method = imp ? imp.fieldName : call.methodAsString
            if (type && type != ClassHelper.OBJECT_TYPE) candidates = type.getMethods(method)
        }
        checkCall(call,candidates)
        super.visitMethodCallExpression(call)
    }
    void visitStaticMethodCallExpression(StaticMethodCallExpression call) {
        MethodNode target = call.getNodeMetaData(StaticTypesMarker.DIRECT_METHOD_CALL_TARGET)
        checkCall(call,target ? [target] : call.ownerType.getMethods(call.method))
        super.visitStaticMethodCallExpression(call)
    }
}

class VoidCheck extends CompilationCustomizer {
    final Set seen = [] as Set
    VoidCheck() { super(CompilePhase.CANONICALIZATION) }
    void call(SourceUnit source, GeneratorContext context, ClassNode cls) {
        new VoidUse(source:source,owner:cls,seen:seen).visitClass(cls)
    }
}

def cp = args[0]
def files = args.drop(1)
def cfg = new CompilerConfiguration()
cfg.setClasspathList(cp.split(java.io.File.pathSeparator).toList())
def voidCheck = new VoidCheck()
cfg.addCompilationCustomizers(voidCheck, new ASTTransformationCustomizer(TypeChecked))
def loader = new GroovyClassLoader(this.class.classLoader,cfg)
def unit = new CompilationUnit(cfg,null,loader)
files.each { unit.addSource(new File(it)) }
unit.compile(Phases.INSTRUCTION_SELECTION)
unit.getAST().getModules().each { module ->
    module.getClasses().each { cls -> new VoidUse(source:module.getContext(),owner:cls,seen:voidCheck.seen).visitClass(cls) }
}
