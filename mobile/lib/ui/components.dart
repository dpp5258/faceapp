import 'dart:math' as math;
import 'package:flutter/material.dart';
import '../core/assessment.dart';
import 'skin_theme.dart';

class SurfaceCard extends StatelessWidget {
  const SurfaceCard(
      {super.key, required this.child, this.padding = 20, this.color});
  final Widget child;
  final double padding;
  final Color? color;
  @override
  Widget build(BuildContext context) => Material(
      color: color ?? Colors.white.withValues(alpha: .82),
      shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(24),
          side: BorderSide(color: Colors.white.withValues(alpha: .8))),
      clipBehavior: Clip.antiAlias,
      child: Padding(padding: EdgeInsets.all(padding), child: child));
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key, this.trailing});
  final String text;
  final Widget? trailing;
  @override
  Widget build(BuildContext context) => Padding(
      padding: const EdgeInsets.only(top: 24, bottom: 12),
      child: Row(children: [
        Expanded(
            child: Text(text,
                style: const TextStyle(
                    fontSize: 18, fontWeight: FontWeight.w600))),
        if (trailing != null) trailing!
      ]));
}

class QuietLabel extends StatelessWidget {
  const QuietLabel(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Text(text,
      style:
          const TextStyle(color: SkinTheme.muted, fontSize: 12, height: 1.6));
}

class ScoreRing extends StatelessWidget {
  const ScoreRing(this.score, {super.key, this.size = 104});
  final double? score;
  final double size;
  @override
  Widget build(BuildContext context) => Semantics(
      label: '综合评分 ${scoreText(score)}，满分100',
      child: SizedBox.square(
          dimension: size,
          child: CustomPaint(
              painter: _RingPainter(score),
              child: Padding(
                  padding: const EdgeInsets.all(17),
                  child: Center(
                      child: FittedBox(
                          fit: BoxFit.scaleDown,
                          child:
                              Column(mainAxisSize: MainAxisSize.min, children: [
                            Text(scoreText(score),
                                style: const TextStyle(
                                    fontSize: 30,
                                    fontWeight: FontWeight.w400,
                                    letterSpacing: -1.5)),
                            const Text('SKIN SCORE',
                                style: TextStyle(
                                    fontSize: 7,
                                    letterSpacing: 1,
                                    color: SkinTheme.muted))
                          ])))))));
}

class _RingPainter extends CustomPainter {
  _RingPainter(this.score);
  final double? score;
  @override
  void paint(Canvas canvas, Size size) {
    final rect = (Offset.zero & size).deflate(6);
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 10
      ..strokeCap = StrokeCap.round;
    for (int i = 0; i < 4; i++) {
      final start = -math.pi / 2 + i * math.pi / 2 + .13;
      canvas.drawArc(
          rect, start, math.pi / 2 - .26, false, paint..color = SkinTheme.soft);
      final fraction = ((score ?? 0) / 25 - i).clamp(0.0, 1.0);
      if (fraction > 0) {
        canvas.drawArc(rect, start, (math.pi / 2 - .26) * fraction, false,
            paint..color = SkinTheme.accent);
      }
    }
  }

  @override
  bool shouldRepaint(_RingPainter old) => old.score != score;
}

class ScoreSummary extends StatelessWidget {
  const ScoreSummary(this.item, {super.key, this.onTap});
  final Assessment item;
  final VoidCallback? onTap;
  @override
  Widget build(BuildContext context) {
    final details =
        Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      const QuietLabel('OVERALL CONDITION'),
      const SizedBox(height: 6),
      Text(item.score == null ? '等待有效评分' : '这一次的肌肤记录',
          style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w600)),
      const SizedBox(height: 8),
      Text(item.quality,
          style: const TextStyle(color: SkinTheme.muted, height: 1.5)),
      if (item.time != null) QuietLabel(dateText(item.time, withTime: true)),
    ]);
    return Semantics(
        button: onTap != null,
        child: InkWell(
            borderRadius: BorderRadius.circular(24),
            onTap: onTap,
            child: SurfaceCard(child: LayoutBuilder(builder: (context, box) {
              final narrow = box.maxWidth < 290 ||
                  MediaQuery.textScalerOf(context).scale(14) > 20;
              return narrow
                  ? Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                          ScoreRing(item.score),
                          const SizedBox(height: 16),
                          details
                        ])
                  : Row(children: [
                      ScoreRing(item.score),
                      const SizedBox(width: 20),
                      Expanded(child: details)
                    ]);
            }))));
  }
}

class MetricGrid extends StatelessWidget {
  const MetricGrid(this.item, {super.key});
  final Assessment item;
  @override
  Widget build(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final columns = box.maxWidth < 290 ||
                MediaQuery.textScalerOf(context).scale(14) > 20
            ? 1
            : 2;
        return Wrap(spacing: 12, runSpacing: 12, children: [
          for (var i = 0; i < metrics.length; i++)
            SizedBox(
                width: (box.maxWidth - (columns - 1) * 12) / columns,
                child: SurfaceCard(
                    padding: 17,
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(children: [
                            Expanded(
                                child: Text(metrics[i].label,
                                    style: const TextStyle(
                                        color: SkinTheme.muted, fontSize: 13))),
                            Container(
                                width: 20,
                                height: 20,
                                decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    color: SkinTheme.dots[i]))
                          ]),
                          const SizedBox(height: 15),
                          Text(scoreText(item.metric(metrics[i].key)),
                              style: const TextStyle(
                                  fontSize: 30,
                                  fontWeight: FontWeight.w400,
                                  letterSpacing: -1)),
                          const SizedBox(height: 12),
                          ClipRRect(
                              borderRadius: BorderRadius.circular(3),
                              child: LinearProgressIndicator(
                                  minHeight: 3,
                                  value:
                                      (item.metric(metrics[i].key) ?? 0) / 100,
                                  color: SkinTheme.accent,
                                  backgroundColor: SkinTheme.soft)),
                          const SizedBox(height: 9),
                          QuietLabel(item.metric(metrics[i].key) == null
                              ? '暂无有效结果'
                              : '图像评分 / 100'),
                        ])))
        ]);
      });
}

class MessageCard extends StatelessWidget {
  const MessageCard(
      {super.key,
      required this.title,
      required this.message,
      this.icon = Icons.spa_outlined,
      this.action});
  final String title, message;
  final IconData icon;
  final Widget? action;
  @override
  Widget build(BuildContext context) => SurfaceCard(
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Container(
              padding: const EdgeInsets.all(10),
              decoration: const BoxDecoration(
                  color: SkinTheme.soft, shape: BoxShape.circle),
              child: Icon(icon, color: SkinTheme.accent, size: 20)),
          const SizedBox(width: 12),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                Text(title,
                    style: const TextStyle(
                        fontWeight: FontWeight.w600, fontSize: 15)),
                const SizedBox(height: 8),
                Text(message,
                    style: const TextStyle(
                        color: SkinTheme.muted, height: 1.65, fontSize: 13)),
              ]))
        ]),
        if (action != null)
          Padding(padding: const EdgeInsets.only(top: 16), child: action!),
      ]));
}

class TrendChart extends StatelessWidget {
  const TrendChart(this.items,
      {super.key, this.metric = 'skin_score', this.average = false});
  final List<Assessment> items;
  final String metric;
  final bool average;
  @override
  Widget build(BuildContext context) => Column(children: [
        SizedBox(
            height: 170,
            width: double.infinity,
            child: CustomPaint(
                painter: _ChartPainter(
                    items,
                    metric,
                    average,
                    Theme.of(context)
                        .textTheme
                        .labelSmall!
                        .copyWith(color: SkinTheme.muted, fontSize: 10)))),
        if (items.isNotEmpty)
          Wrap(
              alignment: WrapAlignment.spaceBetween,
              spacing: 16,
              runSpacing: 4,
              children: [
                QuietLabel(dateText(items.first.time)),
                if (items.length > 1) QuietLabel(dateText(items.last.time)),
              ]),
      ]);
}

class _ChartPainter extends CustomPainter {
  _ChartPainter(this.items, this.metric, this.average, this.axisStyle);
  final TextStyle axisStyle;
  final List<Assessment> items;
  final String metric;
  final bool average;
  @override
  void paint(Canvas canvas, Size size) {
    const left = 30.0, top = 8.0, bottom = 14.0;
    final width = size.width - left - 8, height = size.height - top - bottom;
    final paint = Paint()
      ..strokeWidth = 1
      ..color = SkinTheme.line;
    for (final value in [0, 25, 50, 75, 100]) {
      final y = top + height * (1 - value / 100);
      canvas.drawLine(Offset(left, y), Offset(size.width - 8, y), paint);
      final label = TextPainter(
          text: TextSpan(text: '$value', style: axisStyle),
          textDirection: TextDirection.ltr)
        ..layout();
      label.paint(canvas, Offset(0, y - 6));
    }
    if (items.isEmpty) return;
    final start = items.first.time!.millisecondsSinceEpoch,
        end = items.last.time!.millisecondsSinceEpoch;
    Offset point(int i, double value) => Offset(
        left +
            (end == start
                ? width / 2
                : (items[i].time!.millisecondsSinceEpoch - start) /
                    (end - start) *
                    width),
        top + height * (1 - value / 100));
    void draw(List<double?> values, Color color, double stroke,
        {bool dots = false}) {
      final path = Path();
      bool started = false;
      for (var i = 0; i < values.length; i++) {
        if (values[i] == null) {
          started = false;
          continue;
        }
        final p = point(i, values[i]!);
        if (started) {
          path.lineTo(p.dx, p.dy);
        } else {
          path.moveTo(p.dx, p.dy);
          started = true;
        }
        if (dots) canvas.drawCircle(p, 3.5, Paint()..color = color);
      }
      canvas.drawPath(
          path,
          Paint()
            ..color = color
            ..style = PaintingStyle.stroke
            ..strokeWidth = stroke
            ..strokeJoin = StrokeJoin.round);
    }

    draw(
        items
            .map((e) => metric == 'skin_score' ? e.score : e.metric(metric))
            .toList(),
        SkinTheme.accent,
        2.5,
        dots: true);
    if (average) {
      draw(movingAverage(items, metric), const Color(0xFF839583), 2,
          dots: true);
    }
  }

  @override
  bool shouldRepaint(_ChartPainter old) =>
      old.items != items ||
      old.metric != metric ||
      old.average != average ||
      old.axisStyle != axisStyle;
}
