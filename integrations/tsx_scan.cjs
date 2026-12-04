// Static TSX inventory. Resolve TypeScript from the React project, not the IDE.
const fs=require('fs'), path=require('path');
const root=path.resolve(process.argv[2]);
const ts=require(require.resolve('typescript',{paths:[root]}));
const rows=[]; const diagnostics=[];
function walk(dir){for(const e of fs.readdirSync(dir,{withFileTypes:true})){if(e.isSymbolicLink())continue;const p=path.join(dir,e.name);if(e.isDirectory()){if(!e.name.startsWith('.')&&!['node_modules','build','dist','android','ios','coverage','vendor','web-build'].includes(e.name))walk(p)}else if(/\.[jt]sx$/.test(e.name)) scan(p)}}
function scan(file){
 const sf=ts.createSourceFile(file,fs.readFileSync(file,'utf8'),ts.ScriptTarget.Latest,true, file.endsWith('.tsx')?ts.ScriptKind.TSX:ts.ScriptKind.JSX);
 const source=path.relative(root,file).split(path.sep).join('/');
 for(const d of sf.parseDiagnostics||[]) diagnostics.push({source,line:sf.getLineAndCharacterOfPosition(d.start||0).line+1,message:ts.flattenDiagnosticMessageText(d.messageText,' ')});
 function str(n){if(!n)return null;if(ts.isStringLiteral(n)||ts.isNoSubstitutionTemplateLiteral(n))return n.text;return null}
 function visit(n){
  if(ts.isJsxOpeningElement(n)||ts.isJsxSelfClosingElement(n)){
   const tag=n.tagName.getText(sf).split('.').pop(), attrs={}, dynamic=[];
   for(const a of n.attributes.properties){if(ts.isJsxAttribute(a)){const k=a.name.getText(sf); const v=a.initializer;const lit=str(v&&ts.isJsxExpression(v)?v.expression:v);attrs[k]=lit===null?(v?null:true):lit;if(v&&lit===null)dynamic.push(k)}}
   const clickable=/^(Button|Pressable|Touchable\w*|.*Button|.*Pressable|.*Touchable|Link|Switch|Checkbox|RadioButton|IconButton)$/i.test(tag)||['onPress','onLongPress','onClick','onValueChange','onTouchStart','onTouchEnd','onPressIn','onPressOut','onAccessibilityTap'].some(k=>k in attrs)||['button','link','checkbox','switch','radio','tab','menuitem'].includes(attrs.accessibilityRole||attrs.role);
   const textTag=/^(Text|Label|Heading|Title|Paragraph|.*Text)$/i.test(tag), input=/^(TextInput|.*Input|TextField)$/i.test(tag);
   function texts(node){let out=[];if(ts.isJsxText(node)){if(node.text.trim())out.push(node.text.trim())}else if(ts.isJsxExpression(node)){const s=str(node.expression);if(s!==null)out.push(s)}else if(ts.isJsxElement(node)){for(const c of node.children)out.push(...texts(c))}return out}
   const text=ts.isJsxOpeningElement(n)&&ts.isJsxElement(n.parent)?n.parent.children.flatMap(texts).join(' ').replace(/\s+/g,' ').trim():'';
   if(clickable||textTag||input||'testID' in attrs||'accessibilityLabel' in attrs)rows.push({source,line:sf.getLineAndCharacterOfPosition(n.getStart(sf)).line+1,screen:path.basename(file,path.extname(file)),tag,attrs,dynamic,clickable,kind:clickable?'button':input?'input':textTag?'text':'element',text: textTag||clickable?text:''});
  }ts.forEachChild(n,visit)
 }visit(sf)
}
walk(root);
console.log(JSON.stringify({elements:rows,diagnostics}));
