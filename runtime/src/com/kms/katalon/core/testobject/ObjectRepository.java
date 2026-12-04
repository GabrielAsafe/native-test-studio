package com.kms.katalon.core.testobject;
import java.nio.file.*; import java.util.*; import javax.xml.parsers.*; import org.w3c.dom.*; import com.kms.katalon.core.enums.mobile.LocatorStrategy;
public class ObjectRepository {
 public static MobileTestObject findTestObject(String id){return findTestObject(id,Map.of());}
 static Path resolve(Path root,String id) throws Exception {
  String rel=id.replace('\\','/').replaceFirst("^Object Repository/","");
  if(rel.isBlank()||rel.startsWith("/")||Arrays.asList(rel.split("/")).contains(".."))throw new IllegalArgumentException("Caminho inválido: "+id);
  String name=rel.endsWith(".rs")?rel:rel+".rs"; Path candidate=root.resolve(name).normalize();
  if(!candidate.startsWith(root))throw new IllegalArgumentException("Object path outside repository");
  if(Files.isRegularFile(candidate)){Path real=candidate.toRealPath();if(!real.startsWith(root))throw new IllegalArgumentException("Object path outside repository");return real;}
  if(rel.contains("/"))throw new IllegalArgumentException("Objeto inexistente: "+rel);
  try(var stream=Files.walk(root)){
   var hits=stream.filter(x->Files.isRegularFile(x,LinkOption.NOFOLLOW_LINKS)&&x.getFileName().toString().equals(name)).sorted().toList();
   if(hits.size()!=1)throw new IllegalArgumentException(hits.isEmpty()?"Objeto inexistente: "+rel:"Nome ambíguo: "+rel+" → "+hits.stream().map(root::relativize).toList());
   return hits.get(0).toRealPath();
  }
 }
 static String read(Document doc,String key){var nodes=doc.getElementsByTagName(key);return nodes.getLength()==0?"":nodes.item(0).getTextContent().trim();}
 public static MobileTestObject findTestObject(String id,Map<?,?> params){
  try{Path root=Path.of(System.getenv("NATIVE_PROJECT"),"Object Repository").toRealPath(); Path p=resolve(root,id);
   DocumentBuilderFactory f=DocumentBuilderFactory.newInstance(); f.setFeature("http://apache.org/xml/features/disallow-doctype-decl",true); f.setExpandEntityReferences(false); Document doc=f.newDocumentBuilder().parse(p.toFile());
   String loc=read(doc,"locator"), s=read(doc,"locatorStrategy"); if(loc.isEmpty())loc=read(doc,"mobileLocator");if(s.isEmpty())s=read(doc,"mobileLocatorStrategy");
   if(loc.isEmpty()||s.isEmpty())throw new IllegalArgumentException("Objeto sem locator/estratégia suportados: "+root.relativize(p));
   for(var e:params.entrySet())loc=loc.replace("${"+e.getKey()+"}",String.valueOf(e.getValue()));
   if(loc.contains("${"))throw new IllegalArgumentException("Unresolved locator parameter"); MobileTestObject obj=new MobileTestObject(id); LocatorStrategy st=LocatorStrategy.valueOf(s);obj.setLocatorStrategy(st);obj.setLocatorValue(st,loc);System.out.println("[Object] "+id+" -> "+root.relativize(p)+" ["+s+"] "+loc);return obj;
  }catch(Exception e){throw new IllegalArgumentException("Object Repository: "+id+": "+e,e);}
 }
}
