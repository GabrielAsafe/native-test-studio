package nativebridge;
import java.util.*; import java.nio.charset.StandardCharsets; import java.io.*;
import com.kms.katalon.core.model.FailureHandling; import com.kms.katalon.core.exception.StepFailedException;
public class Bridge {
 public static int failures=0; public static String app="";
 public static String call(String op,String... args){
  String python=System.getenv("NATIVE_PYTHON"), script=System.getenv("NATIVE_BRIDGE"); if(python==null||script==null)throw new IllegalStateException("Use runner.py");
  List<String> cmd=new ArrayList<>(List.of(python,script,op)); cmd.addAll(Arrays.asList(args));
  System.out.println("[Mobile] "+op+(args.length>0 && !op.equals("set")?" "+args[0]:""));
  try {Process p=new ProcessBuilder(cmd).redirectError(ProcessBuilder.Redirect.INHERIT).start(); byte[] b=p.getInputStream().readAllBytes(); int code=p.waitFor(); if(code!=0)throw new StepFailedException("Android keyword failed: "+op); return new String(Base64.getDecoder().decode(new String(b,StandardCharsets.UTF_8).trim()),StandardCharsets.UTF_8);}
  catch(IOException e){throw new StepFailedException(e.toString());} catch(InterruptedException e){Thread.currentThread().interrupt();throw new StepFailedException("Interrupted");}
 }
 public static boolean failure(String msg,FailureHandling f){if(f==FailureHandling.OPTIONAL){System.out.println("[WARN] "+msg);return false;} failures++;if(f==FailureHandling.CONTINUE_ON_FAILURE){System.out.println("[FAIL] "+msg);return false;}throw new StepFailedException(msg);}
}
