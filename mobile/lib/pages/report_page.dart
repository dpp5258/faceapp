import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../core/assessment.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';

class ReportPage extends StatelessWidget {
  const ReportPage({super.key, required this.result, this.api});

  final Map<String, dynamic> result;

  /// 可选：用于「生成 AI 建议」。为空时只是不显示该按钮，
  /// 报告其余部分（分数/区域/质量）仍然完整可用。
  final ApiClient? api;

  @override
  Widget build(BuildContext context) {
    final item = Assessment(result);
    final quality = result['quality_report'];
    final violations = quality is Map && quality['violations'] is List
        ? quality['violations'] as List
        : const [];
    return Scaffold(
        appBar: AppBar(title: const Text('检测报告')),
        body: ListView(
            padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
            children: [
              ScoreSummary(item),
              const SizedBox(height: 12),
              // 区域不全时必须明说「这个分数不能和以往比」。
              // 综合分是按**有效区域**重归一化的：缺的正好是低分区域时总分会被抬高
              // （实测缺最低分的左脸颊 58.5 → 70.7）。不提示的话，用户会以为皮肤变好了。
              if (result['quality_flag'] == 'partial' ||
                  result['quality_flag'] == 'low_quality')
                Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: MessageCard(
                        title: '这次的分数不能和以往比较',
                        icon: Icons.info_outline,
                        message: result['quality_flag'] == 'partial'
                            ? '本次只完整测到 ${result['valid_regions'] ?? '—'} 个区域（共 4 个）。'
                                '缺区域时综合分只按测到的区域重算，数值会偏高，'
                                '不会进入趋势。建议在相同光线下重拍一次。'
                            : '本次有区域或指标计算失败，分数仅供参考，不进入趋势。'
                                '建议换到均匀光线、正对镜头重拍。')),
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
              AiSuggestionCard(
                  api: api,
                  recordId: item.id,
                  initial: '${result['suggestion'] ?? ''}'.trim()),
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

/// 护肤建议卡片 —— AI 边生成边显示。
///
/// 三条硬约定：
///
/// 1. **失败不空手**：服务端保证 `done.detail` 非空（AI 挂了自动降级成本地规则
///    建议并标 `data_status='ai_failed'`），所以这里不会出现"点了却什么都没发生"。
/// 2. **标明来源**：降级时标题写「本地规则」，用户不会以为这就是 AI 写的。
/// 3. **不阻塞报告其余部分**：卡片独立管理自己的状态，报告页本身仍是同步渲染。
class AiSuggestionCard extends StatefulWidget {
  const AiSuggestionCard(
      {super.key, this.api, this.recordId, this.initial = ''});

  final ApiClient? api;
  final int? recordId;
  final String initial;

  @override
  State<AiSuggestionCard> createState() => _AiSuggestionCardState();
}

class _AiSuggestionCardState extends State<AiSuggestionCard> {
  late String _text = widget.initial;
  bool _busy = false;
  bool _fallback = false;
  bool _truncated = false;
  bool _cached = false;
  String? _error;
  int _generation = 0;

  bool get _canGenerate => widget.api != null && widget.recordId != null;

  Future<void> _generate({bool force = false}) async {
    if (_busy || !_canGenerate) return;
    final gen = ++_generation;
    setState(() {
      _busy = true;
      _error = null;
      _fallback = false;
      _truncated = false;
      _cached = false;
      _text = '';
    });

    final buf = StringBuffer();
    try {
      await for (final ev in widget.api!
          .aiSuggestion(widget.recordId!, force: force)) {
        if (!mounted || gen != _generation) return;
        final data = ev['data'] is Map<String, dynamic>
            ? ev['data'] as Map<String, dynamic>
            : <String, dynamic>{};

        if (ev['event'] == 'chunk') {
          final piece = '${data['text'] ?? ''}';
          if (piece.isEmpty) continue;
          buf.write(piece);
          setState(() => _text = buf.toString());
          continue;
        }

        if (ev['event'] == 'done') {
          // done 里的 detail 是**真正落库的那段文本**，以它为准：
          // 规则兜底模式下可能根本没有 chunk（一次推完）。
          final detail = '${data['detail'] ?? ''}'.trim();
          final text = detail.isNotEmpty ? detail : buf.toString().trim();
          setState(() {
            _text = text;
            _fallback = data['data_status'] == 'ai_failed';
            _truncated = data['truncated'] == true;
            _cached = data['cached'] == true;
            _busy = false;
          });
          return;
        }
      }
      if (!mounted || gen != _generation) return;
      setState(() => _busy = false);
    } catch (e) {
      if (!mounted || gen != _generation) return;
      setState(() {
        _busy = false;
        _error = friendlyError(e);
        _text = widget.initial;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final hasText = _text.trim().isNotEmpty;
    final String title;
    if (_busy) {
      title = hasText ? '正在生成建议…' : '正在生成建议';
    } else if (hasText) {
      title = _fallback
          ? '本条记录的建议（本地规则）'
          : (_cached ? '本条记录的建议（已生成）' : '本条记录的建议');
    } else {
      title = '保持一致，才能看见变化';
    }

    final String message;
    if (_busy && !hasText) {
      message = '电脑正在根据这次的分区数据生成建议，稍等片刻…';
    } else if (hasText) {
      message = _truncated ? '$_text\n\n（内容较长，已截断）' : _text;
    } else {
      message = _error ??
          '本次未生成 AI 建议。可在相近光线、距离和时间下复测，再观察长期变化；'
              '基础检测结果已独立保存。';
    }

    return MessageCard(
      title: title,
      icon: Icons.auto_awesome_outlined,
      message: message,
      action: _canGenerate
          ? Row(mainAxisSize: MainAxisSize.min, children: [
              if (_busy)
                const Padding(
                    padding: EdgeInsets.only(right: 8),
                    child: SizedBox.square(
                        dimension: 14,
                        child: CircularProgressIndicator(strokeWidth: 2))),
              TextButton(
                  onPressed: _busy ? null : () => _generate(force: hasText),
                  child: Text(_busy
                      ? '生成中…'
                      : (hasText ? '重新生成' : '生成 AI 建议'))),
            ])
          : null,
    );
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
