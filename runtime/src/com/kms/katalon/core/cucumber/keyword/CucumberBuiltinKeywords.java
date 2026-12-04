package com.kms.katalon.core.cucumber.keyword;
import nativebridge.Bridge; import java.nio.file.*; import java.lang.reflect.*; import java.util.*; import com.kms.katalon.core.model.FailureHandling;
public class CucumberBuiltinKeywords {
 public static void runFeatureFile(String path){runFeatureFile(path,FailureHandling.STOP_ON_FAILURE);}
 public static void runFeatureFile(String path,FailureHandling f){
  try{Path root=Path.of(System.getenv("NATIVE_PROJECT")).toRealPath(); Path feature=root.resolve(path).normalize().toRealPath(); if(!feature.startsWith(root)||!feature.toString().endsWith(".feature"))throw new IllegalArgumentException("Feature inválida");
  List<String> args=new ArrayList<>(List.of("--plugin","pretty","--monochrome")); String report=System.getenv("NATIVE_REPORT");if(report!=null){args.add("--plugin");args.add("json:"+Path.of(report,"cucumber-"+UUID.randomUUID()+".json"));} String glue=System.getenv().getOrDefault("NATIVE_GLUE","repo");for(String g:glue.split(",")){if(!g.isBlank()){args.add("--glue");args.add(g);}} args.add(feature.toString()); Class<?> c=Class.forName("io.cucumber.core.cli.Main"); Object rc=c.getMethod("run",String[].class,ClassLoader.class).invoke(null,args.toArray(String[]::new),Thread.currentThread().getContextClassLoader()); if(((Number)rc).intValue()!=0)Bridge.failure("Cucumber returned "+rc,f);
  }catch(ReflectiveOperationException|java.io.IOException e){Bridge.failure("Cucumber: "+e,f);}
 }
}
