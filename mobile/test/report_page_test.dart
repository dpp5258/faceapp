// 冒烟测试：报告页能按接口返回结构正确渲染
//
// 这个测试不启动网络：ReportPage 只依赖传进来的 result map，
// 所以它同时验证了「后端响应字段 → 界面」这段映射没写错。

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:faceapp_mobile/pages/report_page.dart';
import 'package:faceapp_mobile/core/assessment.dart';
import 'package:faceapp_mobile/ui/components.dart';

void main() {
  testWidgets('两个时间点的趋势在320宽和2倍字号下不溢出', (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
        builder: (context, child) => MediaQuery(
            data: MediaQuery.of(context)
                .copyWith(textScaler: const TextScaler.linear(2)),
            child: child!),
        home: const Scaffold(
            body: Padding(
                padding: EdgeInsets.all(40),
                child: TrendChart([
                  Assessment({'create_time': '2026-12-01', 'skin_score': 60}),
                  Assessment({'create_time': '2026-12-02', 'skin_score': 70}),
                ])))));
    expect(tester.takeException(), isNull);
  });
  testWidgets('缺失总分显示破折号，窄屏和大字号没有溢出', (tester) async {
    tester.view.physicalSize = const Size(320, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(MaterialApp(
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: const TextScaler.linear(1.6)),
        child: child!,
      ),
      home: const ReportPage(result: {'quality_flag': 'partial'}),
    ));
    expect(find.text('—'), findsWidgets);
    expect(find.text('0.0'), findsNothing);
    expect(tester.takeException(), isNull);
  });
  const sample = {
    'id': 42,
    'skin_score': 54.8,
    'quality_flag': 'ok',
    'algorithm_version': 'cv-1.2.0',
    'analysis_edge': 1200,
    'gender': 'female',
    'metrics': {
      'acne_score': 41.1,
      'pore_score': 63.7,
      'redness_score': 43.4,
      'uniform_score': 73.5,
    },
    'regions': {
      'forehead': {
        'valid': true,
        'total_score': 88.8,
        'acne_score': 83.1,
        'pore_score': 83.7,
        'red_score': 100.0,
        'even_score': 93.7,
      },
      'right_cheek': {'valid': false},
      'left_cheek': {'valid': false},
      'chin': {'valid': false},
    },
    'quality_report': {
      'ok': false,
      'thresholds_calibrated': false,
      'violations': [
        {'code': 'IMAGE_BLURRY', 'message': '照片偏糊，请拿稳手机重拍'}
      ],
    },
  };

  testWidgets('报告页渲染综合分、四区域与拍摄质量提示', (tester) async {
    // 报告是多张卡片的长页面，默认 800x600 视口会裁掉下半部分（ListView 懒加载），
    // 所以这里把测试视口调高，避免"找不到"其实是"没滚到"。
    tester.view.physicalSize = const Size(1200, 3200);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    await tester
        .pumpWidget(const MaterialApp(home: ReportPage(result: sample)));

    expect(find.text('54.8'), findsOneWidget); // 综合分
    expect(find.text('四区域完整'), findsOneWidget); // 质量徽标
    expect(find.text('记录 #42'), findsOneWidget);
    expect(find.text('四区域明细'), findsOneWidget);
    expect(find.text('额头'), findsOneWidget);
    expect(find.text('未检测到'), findsWidgets); // 三个无效区域
    expect(find.text('拍摄质量提示'), findsOneWidget); // 拍摄质量块
    expect(find.textContaining('照片偏糊'), findsOneWidget);
  });

  testWidgets('历史详情（平铺字段）也能渲染', (tester) async {
    tester.view.physicalSize = const Size(1200, 3200);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    const detail = {
      'id': 7,
      'skin_score': 61.2,
      'quality_flag': 'partial',
      'algorithm_version': 'cv-1.2.0',
      'acne_score': 50.0,
      'pore_score': 60.0,
      'redness_score': 70.0,
      'uniform_score': 80.0,
      'region_metrics': {
        'forehead': {'valid': true, 'total_score': 65.0}
      },
    };
    await tester
        .pumpWidget(const MaterialApp(home: ReportPage(result: detail)));
    expect(find.text('61.2'), findsOneWidget);
    expect(find.text('部分区域无效'), findsOneWidget);
  });
}
