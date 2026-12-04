package com.kms.katalon.core.testobject;
public class TestObjectProperty {
 private String name,value; private ConditionType condition; private boolean active;
 public TestObjectProperty(String n,ConditionType c,String v){this(n,c,v,true);}
 public TestObjectProperty(String n,ConditionType c,String v,boolean a){name=n;condition=c;value=v;active=a;}
 public String getName(){return name;} public void setName(String n){name=n;}
 public String getValue(){return value;} public void setValue(String v){value=v;}
 public ConditionType getCondition(){return condition;} public void setCondition(ConditionType c){condition=c;}
 public boolean isActive(){return active;} public void setActive(boolean a){active=a;}
}
