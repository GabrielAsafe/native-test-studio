package com.kms.katalon.core.mobile.keyword;
import com.kms.katalon.core.testobject.*; import com.kms.katalon.core.model.FailureHandling; import nativebridge.Bridge;
public class MobileBuiltInKeywords {
 static String invoke(String op,TestObject o,int t,FailureHandling f,String... extra){try{if(!(o instanceof MobileTestObject m))throw new UnsupportedOperationException("MobileTestObject necessário");String[] a=new String[2+extra.length];a[0]=m.xpath();a[1]=String.valueOf(t);System.arraycopy(extra,0,a,2,extra.length);return Bridge.call(op,a);}catch(RuntimeException e){Bridge.failure(e.getMessage(),f);return null;}}
 static boolean checked(String s,FailureHandling f,String label){if(s==null)return false;if(s.equals("true"))return true;return Bridge.failure(label+": elemento não satisfaz condição",f);}
 static void action(String op,FailureHandling f,String... a){try{Bridge.call(op,a);}catch(RuntimeException e){Bridge.failure(e.getMessage(),f);}}
 public static void startExistingApplication(String app){startExistingApplication(app,FailureHandling.STOP_ON_FAILURE);} public static void startExistingApplication(String app,FailureHandling f){action("launch",f,app);Bridge.app=app;}
 public static void closeApplication(){closeApplication(FailureHandling.STOP_ON_FAILURE);} public static void closeApplication(FailureHandling f){if(!Bridge.app.isEmpty())action("close",f,Bridge.app);}
 public static void pressBack(){pressBack(FailureHandling.STOP_ON_FAILURE);} public static void pressBack(FailureHandling f){action("back",f);}
 public static void hideKeyboard(){hideKeyboard(FailureHandling.STOP_ON_FAILURE);} public static void hideKeyboard(FailureHandling f){action("hideKeyboard",f);}
 public static int getDeviceWidth(){return Integer.parseInt(Bridge.call("size","0"));} public static int getDeviceHeight(){return Integer.parseInt(Bridge.call("size","1"));}
 public static void swipe(int x,int y,int X,int Y){swipe(x,y,X,Y,FailureHandling.STOP_ON_FAILURE);} public static void swipe(int x,int y,int X,int Y,FailureHandling f){action("swipe",f,""+x,""+y,""+X,""+Y,"350");}
 public static void delay(Number s){try{Thread.sleep((long)(s.doubleValue()*1000));}catch(InterruptedException e){Thread.currentThread().interrupt();throw new RuntimeException(e);}}
public static void tap(TestObject o,int t){tap(o,t,FailureHandling.STOP_ON_FAILURE);}
public static void tap(TestObject o,int t,FailureHandling f){invoke("tap",o,t,f);}
public static boolean verifyElementVisible(TestObject o,int t){return verifyElementVisible(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean verifyElementVisible(TestObject o,int t,FailureHandling f){return checked(invoke("visible",o,t,f),f,"verifyElementVisible");}
public static boolean verifyElementExist(TestObject o,int t){return verifyElementExist(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean verifyElementExist(TestObject o,int t,FailureHandling f){return checked(invoke("visible",o,t,f),f,"verifyElementExist");}
public static boolean waitForElementPresent(TestObject o,int t){return waitForElementPresent(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean waitForElementPresent(TestObject o,int t,FailureHandling f){return checked(invoke("visible",o,t,f),f,"waitForElementPresent");}
public static boolean waitForElementVisible(TestObject o,int t){return waitForElementVisible(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean waitForElementVisible(TestObject o,int t,FailureHandling f){return checked(invoke("visible",o,t,f),f,"waitForElementVisible");}
public static boolean verifyElementNotExist(TestObject o,int t){return verifyElementNotExist(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean verifyElementNotExist(TestObject o,int t,FailureHandling f){return checked(invoke("absent",o,t,f),f,"verifyElementNotExist");}
public static boolean verifyElementNotVisible(TestObject o,int t){return verifyElementNotVisible(o,t,FailureHandling.STOP_ON_FAILURE);}
public static boolean verifyElementNotVisible(TestObject o,int t,FailureHandling f){return checked(invoke("absent",o,t,f),f,"verifyElementNotVisible");}
public static void clearText(TestObject o,int t){clearText(o,t,FailureHandling.STOP_ON_FAILURE);}
public static void clearText(TestObject o,int t,FailureHandling f){invoke("clear",o,t,f);}
public static String getText(TestObject o,int t){return getText(o,t,FailureHandling.STOP_ON_FAILURE);}
public static String getText(TestObject o,int t,FailureHandling f){return invoke("text",o,t,f);}
public static void setText(TestObject o,String value,int t){setText(o,value,t,FailureHandling.STOP_ON_FAILURE);}
public static void setText(TestObject o,String value,int t,FailureHandling f){invoke("set",o,t,f,value);}
public static void tapAndHold(TestObject o,Number duration,int t){tapAndHold(o,duration,t,FailureHandling.STOP_ON_FAILURE);}
public static void tapAndHold(TestObject o,Number duration,int t,FailureHandling f){invoke("hold",o,t,f,String.valueOf(duration.doubleValue()<=0?2:duration.doubleValue()));}
public static String getAttribute(TestObject o,String attr,int t){return getAttribute(o,attr,t,FailureHandling.STOP_ON_FAILURE);}
public static String getAttribute(TestObject o,String attr,int t,FailureHandling f){return invoke("attribute",o,t,f,attr);}
}
