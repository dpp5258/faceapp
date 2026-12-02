import 'package:flutter/material.dart';
import '../core/assessment.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';

class ReportPage extends StatelessWidget {
  const ReportPage({super.key, required this.result});
  final Map<String, dynamic> result;
  @override
  Widget build(BuildContext context) {
    final item = Assessment(result);
    final quality = result['quality_report'];
    final violations = quality is Map && quality['violations'] is List
        ? quality['violations'] as List
        : const [];
    final suggestion = '${result['suggestion'] ?? ''}'.trim();
    return Scaffold(
        appBar: AppBar(title: const Text('检测报告')),
        body: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
            children: [
              ScoreSummary(item),
              const SizedBox(height: 12),
              Wrap(spacing: 12, runSpacing: 4, children: [
                QuietLabel('记录 #${item.id ?? '—'}'),
                QuietLabel('${result['frame_count'] ?? 1} 帧采集'),
                QuietLabel(item.id == null ? '保存状态未知' : '已保存至电脑')
              ]),
              const SectionTitle('四项指标'),
              MetricGrid(item),
              const SizedBox(height: 12),
              const QuietLabel('分数越高，表示本次图像中的相关特征越少或越均匀。纹理是图像代理指标，不代表真实毛孔尺寸。'),
              const SectionTitle('四区域明细'),
              SurfaceCard(
                  child: Column(children: [
                const Icon(Icons.face_outlined,
                    size: 72, color: SkinTheme.accent),
                const SizedBox(height: 12),
                for (final entry in const {
                  'forehead': '额头',
                  'right_cheek': '右脸颊',
                  'left_cheek': '左脸颊',
                  'chin': '下巴'
                }.entries)
                  _RegionLine(entry.value, item.regions[entry.key]),
              ])),
              if (violations.isNotEmpty) ...[
                const SectionTitle('拍摄质量提示'),
                MessageCard(
                    title: '留意这次的拍摄条件',
                    icon: Icons.wb_sunny_outlined,
                    message: violations
                        .whereType<Map>()
                        .map((e) => '${e['message'] ?? ''}')
                        .join('\n')),
              ],
              const SectionTitle('护肤建议'),
              MessageCard(
                  title: suggestion.isEmpty ? '保持一致，才能看见变化' : '本条记录的建议',
                  icon: Icons.auto_awesome_outlined,
                  message: suggestion.isEmpty
                      ? '本次未生成 AI 建议。可在相近光线、距离和时间下复测，再观察长期变化；基础检测结果已独立保存。'
                      : suggestion),
              const SizedBox(height: 20),
              ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: const Text('检测说明', style: TextStyle(fontSize: 14)),
                  children: [
                    Align(
                        alignment: Alignment.centerLeft,
                        child: QuietLabel(
                            '算法 ${result['algorithm_version'] ?? '未知'} · 分析长边 ${result['analysis_edge'] ?? '未知'}\n${(result['frame_count'] as num? ?? 1) > 1 ? '${result['frame_count']} 帧中位数合成\n' : ''}图像评分会受光线和拍摄方式影响，仅用于个人观察，不是医学诊断。')),
                  ]),
            ]));
  }
}

class _RegionLine extends StatelessWidget {
  const _RegionLine(this.label, this.data);
  final String label;
  final dynamic data;
  @override
  Widget build(BuildContext context) {
    final valid = data is Map && data['valid'] == true;
    final value = valid ? Assessment.number(data['total_score']) : null;
    return Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Column(children: [
          Row(children: [
            Expanded(child: Text(label)),
            Text(valid ? scoreText(value) : '未检测到',
                style: const TextStyle(color: SkinTheme.muted))
          ]),
          const SizedBox(height: 8),
          LinearProgressIndicator(
              value: (value ?? 0) / 100,
              minHeight: 3,
              color: SkinTheme.accent,
              backgroundColor: SkinTheme.soft),
          if (valid)
            Align(
                alignment: Alignment.centerLeft,
                child: Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: QuietLabel(
                        '痘 ${scoreText(Assessment.number(data['acne_score']))} · 纹理 ${scoreText(Assessment.number(data['pore_score']))} · 红 ${scoreText(Assessment.number(data['red_score']))} · 匀 ${scoreText(Assessment.number(data['even_score']))}'))),
        ]));
  }
}
