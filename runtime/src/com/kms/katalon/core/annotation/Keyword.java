package com.kms.katalon.core.annotation;
import java.lang.annotation.*;
@Retention(RetentionPolicy.RUNTIME) @Target(ElementType.METHOD)
public @interface Keyword {String keywordObject() default "";}
