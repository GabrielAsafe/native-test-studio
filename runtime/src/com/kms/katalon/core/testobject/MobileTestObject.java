package com.kms.katalon.core.testobject;
import com.kms.katalon.core.enums.mobile.LocatorStrategy;
import java.util.*;
public class MobileTestObject extends TestObject {
 @Deprecated public enum MobileLocatorStrategy { XPATH, ID, ACCESSIBILITY, CLASS_NAME, NAME, ANDROID_UI_AUTOMATOR, IOS_PREDICATE_STRING, IOS_CLASS_CHAIN, IMAGE, ANDROID_VIEWTAG, ATTRIBUTES, CUSTOM }
 @Deprecated public void setMobileLocatorStrategy(MobileLocatorStrategy s){setLocatorStrategy(LocatorStrategy.valueOf(s.name()));}
 @Deprecated public MobileLocatorStrategy getMobileLocatorStrategy(){return MobileLocatorStrategy.valueOf(strategy.name());}
 public void setLocator(String v){setMobileLocator(v);} public String getLocator(){return getMobileLocator();}
 public Map<LocatorStrategy,String> getLocatorCollection(){return new HashMap<>(values);}
 public void setLocatorCollection(Map<LocatorStrategy,String> v){values=new HashMap<>(v);}
 private LocatorStrategy strategy=LocatorStrategy.XPATH; private Map<LocatorStrategy,String> values=new HashMap<>();
 public MobileTestObject(){super();} public MobileTestObject(String id){super(id);}
 public void setLocatorStrategy(LocatorStrategy s){strategy=s;} public LocatorStrategy getLocatorStrategy(){return strategy;}
 public void setLocatorValue(LocatorStrategy s,String v){values.put(s,v);} public String getLocatorValue(LocatorStrategy s){return values.get(s);}
 public String getMobileLocator(){return values.get(strategy);} public void setMobileLocator(String v){values.put(strategy,v);}
 public String xpath(){String v=values.get(strategy); if(strategy==LocatorStrategy.ATTRIBUTES || (v==null && !getActiveProperties().isEmpty()))return super.xpath(); if(v==null||v.isBlank())throw new IllegalArgumentException("Locator vazio: "+id); return switch(strategy){case XPATH -> v; case ID -> "//*[@resource-id="+literal(v)+"]"; case ACCESSIBILITY -> "//*[@content-desc="+literal(v)+"]"; case CLASS_NAME -> "//*[@class="+literal(v)+"]"; default -> throw new UnsupportedOperationException("Locator não suportado: "+strategy);};}
 public static String literal(String s){if(!s.contains("'"))return "'"+s+"'";if(!s.contains("\""))return "\""+s+"\""; return "concat('"+s.replace("'","', \"'\", '")+"')";}
}
