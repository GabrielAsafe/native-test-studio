package com.kms.katalon.core.mobile.helper;
import com.kms.katalon.core.testobject.TestObject;
import com.kms.katalon.core.mobile.keyword.MobileBuiltInKeywords;
import nativebridge.Bridge;
public class MobileElementCommonHelper {
 public static void tapAndHold(TestObject o,Number duration,int timeout){MobileBuiltInKeywords.tapAndHold(o,duration,timeout);}
 public static void tapAtPosition(Number x,Number y){Bridge.call("tapPoint",Integer.toString(x.intValue()),Integer.toString(y.intValue()));}
 public static void tapAndHold(Number x,Number y,Number duration){Bridge.call("swipe",Integer.toString(x.intValue()),Integer.toString(y.intValue()),Integer.toString(x.intValue()),Integer.toString(y.intValue()),Long.toString((long)(duration.doubleValue()*1000)));}
 public static void checkElement(TestObject o,int t){MobileBuiltInKeywords.verifyElementExist(o,t);}
}
