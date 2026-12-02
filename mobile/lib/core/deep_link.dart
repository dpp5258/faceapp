/// 深链接收层 — mobile/lib/core/deep_link.dart
///
/// Android 侧 `MainActivity.kt` 把 `faceapp://` 链接通过一个 MethodChannel 送进来，
/// 这里负责两件事：
///   1. **冷启动**：App 被链接拉起时，Dart 侧还没准备好，原生先存着，等这里来取一次
///   2. **热启动**：App 已在后台/前台（`launchMode=singleTop` 走 `onNewIntent`），
///      原生主动推过来
///
/// 刻意**不引入 `app_links` / `uni_links` 之类插件**：只有两条消息，
/// 自己写一个 channel 就够了，也避免再动 `pubspec.lock`（该文件的镜像地址
/// 之前被一次不带 PUB_HOSTED_URL 的 flutter 命令改写过，见 22 号文档）。
///
/// 非 Android 平台（含 `flutter test`）上 channel 不存在，所有调用都安全降级为
/// 「没有链接」，不抛异常。
library;

import 'package:flutter/services.dart';

typedef LinkHandler = void Function(String link);

class DeepLinks {
  DeepLinks({MethodChannel? channel})
      : _channel = channel ?? const MethodChannel(channelName);

  static const String channelName = 'faceapp/deeplink';

  /// 原生 → Dart 推送新链接用的方法名
  static const String onLinkMethod = 'onLink';

  /// Dart → 原生取冷启动链接用的方法名
  static const String consumeMethod = 'consumeInitialLink';

  final MethodChannel _channel;

  /// 取冷启动链接。原生侧消费后即清空，重复调用返回 null。
  Future<String?> consumeInitial() async {
    try {
      return await _channel.invokeMethod<String>(consumeMethod);
    } on MissingPluginException {
      return null; // 非 Android / 测试环境
    } on PlatformException {
      return null;
    }
  }

  /// 注册热启动推送。重复注册会覆盖上一个 handler。
  void listen(LinkHandler onLink) {
    _channel.setMethodCallHandler((call) async {
      if (call.method != onLinkMethod) return null;
      final arg = call.arguments;
      if (arg is String && arg.isNotEmpty) onLink(arg);
      return null;
    });
  }

  void dispose() {
    _channel.setMethodCallHandler(null);
  }
}
