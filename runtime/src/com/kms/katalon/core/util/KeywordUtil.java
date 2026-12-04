package com.kms.katalon.core.util;
import nativebridge.Bridge; import com.kms.katalon.core.model.FailureHandling;
public class KeywordUtil {public static void logInfo(String s){System.out.println("[INFO] "+s);} public static void markWarning(String s){System.out.println("[WARN] "+s);} public static void markPassed(String s){System.out.println("[PASS] "+s);} public static void markFailed(String s){Bridge.failure(s,FailureHandling.CONTINUE_ON_FAILURE);} public static void markFailedAndStop(String s){Bridge.failure(s,FailureHandling.STOP_ON_FAILURE);} }
