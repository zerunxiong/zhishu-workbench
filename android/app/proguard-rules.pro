# Zhishu Android Release R8 rules
# Keep only minimal rules proven necessary; rely on library consumer ProGuard rules for Room, OkHttp, WorkManager, and Coil.

-keepattributes SourceFile,LineNumberTable
-renamesourcefileattribute SourceFile

# Kotlinx Serialization generated serializers for Relay DTOs and E2EE envelopes
-keep,includedescriptorclasses class cn.zhishu.knowledge.core.network.**$$serializer { *; }
-keepclassmembers class cn.zhishu.knowledge.core.network.** {
    *** Companion;
}
-keep,includedescriptorclasses class cn.zhishu.knowledge.core.crypto.**$$serializer { *; }
-keepclassmembers class cn.zhishu.knowledge.core.crypto.** {
    *** Companion;
}

# WorkManager worker instantiated via reflection
-keep class cn.zhishu.knowledge.core.capture.UploadCaptureWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}

# Strip debug/verbose logging in Release builds so tokens or payload snippets never leak
-assumenosideeffects class android.util.Log {
    public static int v(...);
    public static int d(...);
}
