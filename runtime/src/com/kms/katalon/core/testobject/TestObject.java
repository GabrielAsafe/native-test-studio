package com.kms.katalon.core.testobject;
import java.util.*;
public class TestObject {
 protected String id; private List<TestObjectProperty> properties=new ArrayList<>();
 public TestObject(){this("");} public TestObject(String id){this.id=id;} public String getObjectId(){return id;}
 public TestObject addProperty(String name,ConditionType condition,String value){return addProperty(name,condition,value,true);}
 public TestObject addProperty(String name,ConditionType condition,String value,boolean active){return addProperty(new TestObjectProperty(name,condition,value,active));}
 public TestObject addProperty(TestObjectProperty p){properties.add(p);return this;}
 public List<TestObjectProperty> getProperties(){return properties;} public void setProperties(List<TestObjectProperty> p){properties=new ArrayList<>(p);}
 public List<TestObjectProperty> getActiveProperties(){return properties.stream().filter(TestObjectProperty::isActive).toList();}
 public TestObjectProperty findProperty(String n){return properties.stream().filter(p->p.getName().equals(n)).findFirst().orElse(null);}
 public String findPropertyValue(String n){var p=findProperty(n);return p==null?null:p.getValue();}
 public String xpath(){
  var ps=getActiveProperties(); if(ps.isEmpty())throw new IllegalArgumentException("Locator vazio: "+id);
  List<String> conditions=new ArrayList<>(); String xp=null;
  for(var p:ps){String n=p.getName(); String v=p.getValue(); if(n.equalsIgnoreCase("xpath")){if(p.getCondition()!=ConditionType.EQUALS || xp!=null)throw new UnsupportedOperationException("XPath property condition");xp=v;continue;}
   n=switch(n){case "resourceId" -> "resource-id";case "contentDescription","contentDescriptionText","content-desc" -> "content-desc";case "className" -> "class";default -> n;};
   if(!n.matches("[A-Za-z_][A-Za-z0-9_.-]*"))throw new IllegalArgumentException("Atributo XPath inválido: "+n);
   String a="@"+n,l=MobileTestObject.literal(v);
   conditions.add(switch(p.getCondition()){case EQUALS -> a+"="+l;case NOT_EQUAL -> a+"!="+l;case CONTAINS -> "contains("+a+","+l+")";case NOT_CONTAIN -> "not(contains("+a+","+l+"))";case STARTS_WITH -> "starts-with("+a+","+l+")";case ENDS_WITH -> "substring("+a+",string-length("+a+")-string-length("+l+")+1)="+l;default -> throw new UnsupportedOperationException("Condição não suportada: "+p.getCondition());});
  }
  if(xp!=null && !conditions.isEmpty())throw new UnsupportedOperationException("XPath combinado com propriedades não suportado");
  if(xp!=null){if(xp.isBlank())throw new IllegalArgumentException("XPath vazio");return xp;}return "//*["+String.join(" and ",conditions)+"]";
 }
}
