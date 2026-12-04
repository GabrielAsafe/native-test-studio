package com.kms.katalon.core.testobject;
import java.nio.file.*; import java.util.Map; import javax.xml.parsers.*; import org.w3c.dom.*; import com.kms.katalon.core.enums.mobile.LocatorStrategy;
public class ObjectRepository {
 public static MobileTestObject findTestObject(String id){return findTestObject(id,Map.of());}
 public static MobileTestObject findTestObject(String id,Map<?,?> params){
  try{Path root=Path.of(System.getenv("NATIVE_PROJECT"),"Object Repository").toRealPath(); String rel=id.replaceFirst("^Object Repository/",""); Path p=root.resolve(rel.endsWith(".rs")?rel:rel+".rs").normalize().toRealPath(); if(!p.startsWith(root))throw new IllegalArgumentException("Object path outside repository");
   DocumentBuilderFactory f=DocumentBuilderFactory.newInstance(); f.setFeature("http://apache.org/xml/features/disallow-doctype-decl",true); f.setExpandEntityReferences(false); Document doc=f.newDocumentBuilder().parse(p.toFile());
   String loc=doc.getElementsByTagName("locator").item(0).getTextContent(); String s=doc.getElementsByTagName("locatorStrategy").item(0).getTextContent();
   for(var e:params.entrySet())loc=loc.replace("${"+e.getKey()+"}",String.valueOf(e.getValue()));
   if(loc.contains("${"))throw new IllegalArgumentException("Unresolved locator parameter"); MobileTestObject obj=new MobileTestObject(id); LocatorStrategy st=LocatorStrategy.valueOf(s);obj.setLocatorStrategy(st);obj.setLocatorValue(st,loc);return obj;
  }catch(Exception e){throw new IllegalArgumentException("Object Repository: "+id+": "+e,e);}
 }
}
