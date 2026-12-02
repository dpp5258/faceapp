package com.faceapp.faceapp_mobile

import android.content.Intent
import android.os.Bundle
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

/**
 * 扫码直连的 Android 端。
 *
 * 只做一件事：把 `faceapp://connect?host=..&port=..` 转交给 Dart。
 * **不引入任何扫码库** —— 扫码由手机系统相机完成，这样就没有
 * mobile_scanner 那 6.6MB 的 Google 依赖，也不需要相机权限（见 30 号文档）。
 *
 * 两条入口：
 *   · 冷启动：链接把 App 拉起。Flutter 引擎还没起来，先存着，等 Dart 来取一次。
 *   · 热启动：manifest 里是 `launchMode="singleTop"`，所以走 onNewIntent，主动推过去。
 */
class MainActivity : FlutterActivity() {

    private var channel: MethodChannel? = null

    /** 冷启动带进来的链接，交给 Dart 后清空（只交付一次）。 */
    private var initialLink: String? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        // 必须在 super.onCreate() 之前取 intent：FlutterActivity 会在
        // super.onCreate() 内部创建引擎并回调 configureFlutterEngine。
        initialLink = extractDeepLink(intent)
        super.onCreate(savedInstanceState)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL)
        channel?.setMethodCallHandler { call, result ->
            if (call.method == "consumeInitialLink") {
                result.success(initialLink)
                initialLink = null
            } else {
                result.notImplemented()
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val link = extractDeepLink(intent)
        if (link != null) channel?.invokeMethod("onLink", link)
    }

    /**
     * 只认 `faceapp://connect`。其余一律当成"没有链接"。
     *
     * 这里**不校验 host 参数是否内网** —— 那件事由 Dart 侧
     * `core/connect_link.dart` 统一做，只在一处维护白名单，避免两边规则漂移。
     */
    private fun extractDeepLink(intent: Intent?): String? {
        val data = intent?.data ?: return null
        if (!"faceapp".equals(data.scheme, ignoreCase = true)) return null
        if (!"connect".equals(data.host, ignoreCase = true)) return null
        return data.toString()
    }

    companion object {
        /** 必须与 `lib/core/deep_link.dart` 的 channelName 保持一致。 */
        private const val CHANNEL = "faceapp/deeplink"
    }
}
