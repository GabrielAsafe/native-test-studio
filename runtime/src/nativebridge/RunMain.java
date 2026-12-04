package nativebridge;
import java.lang.reflect.*; import com.kms.katalon.core.cucumber.keyword.CucumberBuiltinKeywords;
public class RunMain {public static void main(String[] args){try{if(args[0].equals("feature")){CucumberBuiltinKeywords.runFeatureFile(args[1]);}else{Class<?> cls=Class.forName(args[1]);cls.getMethod("main",String[].class).invoke(null,(Object)new String[0]);} if(Bridge.failures>0)System.exit(1);}catch(Throwable e){if(e instanceof InvocationTargetException&&e.getCause()!=null)e=e.getCause();e.printStackTrace();System.exit(1);}}}
