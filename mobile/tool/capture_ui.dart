// 开发用截图工具：示例数据仅存在于此处，不随 lib/main.dart 打包。
// Windows: flutter test tool/capture_ui.dart --reporter expanded
import 'dart:io';
import 'dart:ui' as ui;
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:faceapp_mobile/core/api_client.dart';
import 'package:faceapp_mobile/pages/home_page.dart';
import 'package:faceapp_mobile/pages/report_page.dart';
import 'package:faceapp_mobile/ui/skin_theme.dart';
import '../test/app_flow_test.dart' show MemoryServer;

/// 返回第一个存在的文件路径；都不存在返回 null。
String? _firstExisting(List<String?> candidates) {
  for (final c in candidates) {
    if (c == null || c.isEmpty) continue;
    if (File(c).existsSync()) return c;
  }
  return null;
}

/// 由当前 Dart 可执行文件（flutter 的 dart）反推 Flutter SDK 根目录，
/// 再拼出 MaterialIcons 的路径。推不出来就返回 null，交给候选列表兜底。
String? _flutterSdkRelativeIcons() {
  try {
    // .../flutter/bin/cache/dart-sdk/bin/dart.exe  → 往上 4 层 → .../flutter
    final dart = File(Platform.resolvedExecutable);
    final sdkRoot = dart.parent.parent.parent.parent.parent;
    final icons =
        File('${sdkRoot.path}${Platform.pathSeparator}bin${Platform.pathSeparator}'
            'cache${Platform.pathSeparator}artifacts${Platform.pathSeparator}'
            'material_fonts${Platform.pathSeparator}MaterialIcons-Regular.otf');
    return icons.existsSync() ? icons.path : null;
  } catch (_) {
    return null;
  }
}

void main() {
  testWidgets('渲染390×844真实组件供人工视觉检查', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.runAsync(() async {
      // 字体路径**不写死**：不同机器上 Flutter SDK 与系统字体位置都不一样。
      // 可用环境变量覆盖：
      //   FACEAPP_PREVIEW_FONT  中文字体（默认试几个常见系统字体）
      //   FACEAPP_MATERIAL_ICONS MaterialIcons 的 otf（默认从 flutter SDK 推导）
      final cjk = _firstExisting([
        if (Platform.environment['FACEAPP_PREVIEW_FONT'] != null)
          Platform.environment['FACEAPP_PREVIEW_FONT']!,
        r'C:\Windows\Fonts\msyh.ttc',
        r'C:\Windows\Fonts\msyh.ttf',
        '/System/Library/Fonts/PingFang.ttc',
        '/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc',
      ]);
      if (cjk != null) {
        final bytes = File(cjk).readAsBytesSync();
        await (FontLoader('PreviewSans')
              ..addFont(Future.value(ByteData.sublistView(bytes))))
            .load();
      } else {
        // 找不到中文字体不算失败：截图里中文会显示成方块，但布局照样能看
        // ignore: avoid_print
        print('[capture_ui] 未找到中文字体，截图中的中文可能不显示。'
            '可用 FACEAPP_PREVIEW_FONT 指定。');
      }

      final icons = _firstExisting([
        if (Platform.environment['FACEAPP_MATERIAL_ICONS'] != null)
          Platform.environment['FACEAPP_MATERIAL_ICONS']!,
        _flutterSdkRelativeIcons(),
      ]);
      if (icons != null) {
        final bytes = File(icons).readAsBytesSync();
        await (FontLoader('MaterialIcons')
              ..addFont(Future.value(ByteData.sublistView(bytes))))
            .load();
      }
    });
    final theme = SkinTheme.theme;
    final fontTheme = theme.copyWith(
        filledButtonTheme: FilledButtonThemeData(
            style: theme.filledButtonTheme.style!.copyWith(
                textStyle: const WidgetStatePropertyAll(TextStyle(
                    fontFamily: 'PreviewSans',
                    fontSize: 15,
                    fontWeight: FontWeight.w600)))),
        textTheme: theme.textTheme.apply(fontFamily: 'PreviewSans'),
        appBarTheme: theme.appBarTheme.copyWith(
            titleTextStyle: theme.appBarTheme.titleTextStyle
                ?.copyWith(fontFamily: 'PreviewSans')));
    final now = DateTime.now();
    final items = List.generate(
        4,
        (i) => <String, dynamic>{
              'id': 42 - i,
              'create_time':
                  now.subtract(Duration(days: i * 3)).toIso8601String(),
              'skin_score': [86.0, 82.3, 80.1, 77.5][i],
              'acne_score': 84.1,
              'pore_score': 83.7,
              'redness_score': 78.4,
              'uniform_score': 92.0,
              'quality_flag': 'ok',
              'data_status': 'ok',
              'is_demo': 0,
              'frame_count': 3,
              'capture_source': 'mobile',
              'analysis_edge': 1200,
              'algorithm_version': 'cv-1.3.0',
            });
    final report = {
      ...items.first,
      'region_metrics': {
        for (final name in ['forehead', 'right_cheek', 'left_cheek', 'chin'])
          name: {
            'valid': true,
            'total_score': 86.0,
            'acne_score': 84.1,
            'pore_score': 83.7,
            'red_score': 78.4,
            'even_score': 92.0,
          },
      }
    };
    const boundaryKey = ValueKey('capture');
    Future<void> mount(Widget page) async {
      await tester.pumpWidget(RepaintBoundary(
          key: boundaryKey,
          child: MaterialApp(
              theme: fontTheme,
              debugShowCheckedModeBanner: false,
              home: Banner(
                  message: '示例数据',
                  textStyle: const TextStyle(
                      fontFamily: 'PreviewSans',
                      fontSize: 12,
                      color: Colors.white),
                  location: BannerLocation.topEnd,
                  child: page))));
      await tester.pumpAndSettle();
    }

    Future<void> capture(String name) async {
      final boundary =
          tester.renderObject<RenderRepaintBoundary>(find.byKey(boundaryKey));
      await tester.runAsync(() async {
        final image = await boundary.toImage(pixelRatio: 2);
        final bytes = await image.toByteData(format: ui.ImageByteFormat.png);
        Directory('.ui-previews').createSync();
        File('.ui-previews/$name.png')
            .writeAsBytesSync(bytes!.buffer.asUint8List());
        image.dispose();
      });
      expect(tester.takeException(), isNull);
    }

    await mount(ReportPage(result: report));
    await capture('report');
    final adapter = MemoryServer()..items = items;
    final api = ApiClient(
        dio: Dio(BaseOptions(validateStatus: (_) => true))
          ..httpClientAdapter = adapter)
      ..setServer('192.168.1.2', 8000);
    await mount(HomePage(api: api));
    await capture('home');
    await tester.tap(find.text('记录').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('趋势'));
    await tester.pumpAndSettle();
    await capture('trend');
    await tester.tap(find.text('检测').last);
    await tester.pumpAndSettle();
    await capture('detect');
  }, skip: !Platform.isWindows);
}
