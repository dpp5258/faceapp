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

void main() {
  testWidgets('渲染390×844真实组件供人工视觉检查', (tester) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.runAsync(() async {
      final bytes = File('C:/Windows/Fonts/msyh.ttc').readAsBytesSync();
      await (FontLoader('PreviewSans')
            ..addFont(Future.value(ByteData.sublistView(bytes))))
          .load();
      final icons = File(
              'C:/dev/flutter/bin/cache/artifacts/material_fonts/MaterialIcons-Regular.otf')
          .readAsBytesSync();
      await (FontLoader('MaterialIcons')
            ..addFont(Future.value(ByteData.sublistView(icons))))
          .load();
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
