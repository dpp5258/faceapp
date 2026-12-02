import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import '../core/api_client.dart';
import '../ui/components.dart';
import '../ui/skin_theme.dart';
import 'report_page.dart';

class DetectPage extends StatefulWidget {
  const DetectPage(
      {super.key,
      required this.api,
      required this.onSaved,
      this.onBusy,
      this.picker});
  final ApiClient api;
  final VoidCallback onSaved;
  final ValueChanged<bool>? onBusy;
  final ImagePicker? picker;
  @override
  State<DetectPage> createState() => _DetectPageState();
}

class _DetectPageState extends State<DetectPage> {
  late final _picker = widget.picker ?? ImagePicker();
  final _scroll = ScrollController();
  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  void _top() => WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted && _scroll.hasClients) _scroll.jumpTo(0);
      });
  List<XFile> _files = [];
  List<Uint8List> _previews = [];
  bool _picking = false, _uploading = false;
  double? _progress;
  String? _error;
  String _captureHint = '';
  String? _key;
  Future<void> _pick(ImageSource source, {int count = 1}) async {
    if (_picking || _uploading) return;
    setState(() {
      _picking = true;
      _error = null;
    });
    widget.onBusy?.call(true);
    final files = <XFile>[];
    try {
      for (var i = 0; i < count; i++) {
        if (!mounted) return;
        setState(() => _captureHint =
            count > 1 ? '保持相同姿势，拍摄第 ${i + 1}/$count 张' : '正在打开相机或相册…');
        final file = await _picker.pickImage(
            source: source,
            maxWidth: 1600,
            maxHeight: 1600,
            imageQuality: 92,
            preferredCameraDevice: CameraDevice.front);
        if (!mounted) return;
        if (file == null) {
          setState(() =>
              _captureHint = count > 1 ? '本次采集已取消。三帧检测需要完整的 3 张照片。' : '已取消选择');
          return;
        }
        files.add(file);
      }
      final previews = await Future.wait(files.map((e) => e.readAsBytes()));
      if (!mounted) return;
      setState(() {
        _files = files;
        _previews = previews;
        _key = ApiClient.newRequestKey();
        _captureHint = '';
      });
      _top();
    } on PlatformException {
      if (mounted) setState(() => _error = '无法访问相机或相册。请在手机的应用权限设置中允许访问，然后重试。');
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) {
        setState(() => _picking = false);
        widget.onBusy?.call(false);
      }
    }
  }

  Future<void> _submit() async {
    if (_uploading || _files.isEmpty) return;
    setState(() {
      _uploading = true;
      _progress = null;
      _error = null;
    });
    widget.onBusy?.call(true);
    void progress(int sent, int total) {
      if (mounted && total > 0) {
        setState(() => _progress = (sent / total).clamp(0.0, 1.0));
      }
    }

    _top();

    try {
      final paths = _files.map((e) => e.path).toList();
      final data = paths.length > 1
          ? await widget.api
              .analyzeBurst(paths, idempotencyKey: _key, onProgress: progress)
          : await widget.api
              .analyze(paths.first, idempotencyKey: _key, onProgress: progress);
      if (!mounted) return;
      setState(() {
        _files = [];
        _previews = [];
        _key = null;
        _uploading = false;
      });
      widget.onBusy?.call(false);
      widget.onSaved();
      await Navigator.of(context)
          .push(MaterialPageRoute(builder: (_) => ReportPage(result: data, api: widget.api)));
    } catch (e) {
      if (mounted) setState(() => _error = friendlyError(e));
    } finally {
      if (mounted) {
        setState(() => _uploading = false);
        widget.onBusy?.call(false);
      }
    }
  }

  void _discard() => setState(() {
        _files = [];
        _previews = [];
        _key = null;
        _error = null;
      });
  @override
  Widget build(BuildContext context) => PopScope(
      canPop: !_uploading && !_picking,
      child: ListView(
          controller: _scroll,
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            if (_uploading) ...[
              const SizedBox(height: 40),
              const Center(
                  child: Icon(Icons.auto_awesome_outlined,
                      size: 52, color: SkinTheme.accent)),
              const SizedBox(height: 28),
              Text(_progress != null && _progress! >= 1 ? '电脑正在分析照片' : '正在发送照片',
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 24)),
              const SizedBox(height: 16),
              const QuietLabel('请保持电脑服务运行。结果完成后会自动保存到电脑，并打开检测报告。'),
              const SizedBox(height: 28),
              LinearProgressIndicator(
                  value: _progress != null && _progress! < 1 ? _progress : null,
                  color: SkinTheme.accent,
                  backgroundColor: SkinTheme.soft),
              const SizedBox(height: 12),
              QuietLabel(_progress != null && _progress! < 1
                  ? '已上传 ${(_progress! * 100).round()}%'
                  : '等待分析结果…'),
            ] else if (_files.isNotEmpty) ...[
              const Text('确认这次的照片',
                  style: TextStyle(fontSize: 26, fontWeight: FontWeight.w500)),
              const SizedBox(height: 12),
              QuietLabel(_files.length > 1
                  ? '已采集 ${_files.length} 张。保持光线、距离和姿势一致，再提交检测。'
                  : '确认人脸清晰、额头与下巴完整可见。'),
              const SizedBox(height: 20),
              ClipRRect(
                  borderRadius: BorderRadius.circular(24),
                  child: AspectRatio(
                      aspectRatio: 3 / 4,
                      child: PageView(children: [
                        for (final bytes in _previews)
                          Image.memory(bytes,
                              fit: BoxFit.contain,
                              gaplessPlayback: true,
                              errorBuilder: (_, __, ___) =>
                                  const Center(child: Text('照片预览不可用，请重新选择')))
                      ]))),
              if (_files.length > 1)
                const Padding(
                    padding: EdgeInsets.only(top: 8),
                    child: QuietLabel('左右滑动，检查全部照片')),
              const SizedBox(height: 20),
              FilledButton.icon(
                  onPressed: _submit,
                  icon: const Icon(Icons.auto_awesome_outlined),
                  label: Text(_error == null ? '确认并开始检测' : '使用本次照片重试')),
              const SizedBox(height: 12),
              OutlinedButton(onPressed: _discard, child: const Text('重新选择照片')),
              const SizedBox(height: 12),
              const QuietLabel('仅在确认后上传。手机不建立照片或检测结果数据库。'),
            ] else ...[
              const QuietLabel('A MOMENT FOR YOUR SKIN'),
              const SizedBox(height: 16),
              const Text('留下一次，\n清晰的记录。',
                  style: TextStyle(fontSize: 32, height: 1.3)),
              const SizedBox(height: 24),
              SurfaceCard(
                  child: Column(children: [
                Container(
                    width: 140,
                    height: 170,
                    decoration: BoxDecoration(
                        border: Border.all(
                            color: SkinTheme.accent.withValues(alpha: .5),
                            width: 1.5),
                        borderRadius: BorderRadius.circular(80)),
                    child: const Icon(Icons.face_outlined,
                        size: 96, color: SkinTheme.accent)),
                const SizedBox(height: 16),
                const QuietLabel('正对镜头 · 完整露脸 · 保持自然表情'),
              ])),
              const SectionTitle('拍摄前的三个小准备'),
              const MessageCard(
                  title: '01  柔和、均匀的光线',
                  message: '面向窗户或均匀的室内光源，避免逆光与强烈阴影。',
                  icon: Icons.wb_sunny_outlined),
              const SizedBox(height: 12),
              const MessageCard(
                  title: '02  露出完整的面部',
                  message: '移开额头、双颊和下巴的遮挡，关闭美颜与滤镜。',
                  icon: Icons.face_outlined),
              const SizedBox(height: 12),
              const MessageCard(
                  title: '03  每次尽量一致',
                  message: '固定距离和姿势。三帧模式会依次打开 3 次系统相机，最后统一确认。',
                  icon: Icons.filter_3_outlined),
              const SizedBox(height: 24),
              FilledButton.icon(
                  onPressed: _picking
                      ? null
                      : () => _pick(ImageSource.camera, count: 3),
                  icon: const Icon(Icons.burst_mode_outlined),
                  label: const Text('拍摄 3 帧')),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                  onPressed: _picking ? null : () => _pick(ImageSource.camera),
                  icon: const Icon(Icons.camera_alt_outlined),
                  label: const Text('单张拍照')),
              const SizedBox(height: 8),
              TextButton.icon(
                  onPressed: _picking ? null : () => _pick(ImageSource.gallery),
                  icon: const Icon(Icons.photo_library_outlined),
                  label: const Text('从相册选择')),
              const QuietLabel('三帧会取指标中位数以减小波动；它仍不能消除拍摄条件带来的误差。'),
            ],
            if (_captureHint.isNotEmpty && _files.isEmpty)
              Padding(
                  padding: const EdgeInsets.only(top: 16),
                  child: QuietLabel(_captureHint)),
            if (_error != null)
              Padding(
                  padding: const EdgeInsets.only(top: 20),
                  child: MessageCard(
                      title: '本次操作未完成',
                      message: _error!,
                      icon: Icons.info_outline)),
          ]));
}
